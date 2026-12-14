from datetime import date
from io import BytesIO
from pathlib import PurePath
import zipfile
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session, get_storage
from app.schemas.document import DocumentCategory, DocumentResponse, DocumentScope
from app.services.document_service import (
    delete_document,
    get_document,
    list_documents,
    save_uploaded_document,
)
from app.storage.base import Storage

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


@router.get("", response_model=list[DocumentResponse])
def list_documents_endpoint(
    scope: DocumentScope | None = None,
    tender_id: UUID | None = None,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[DocumentResponse]:
    return list_documents(
        session,
        identity,
        scope=scope,
        tender_id=tender_id,
    )


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document_endpoint(
    file: UploadFile = File(...),
    scope: DocumentScope = Form(...),
    tender_id: UUID | None = Form(default=None),
    category: DocumentCategory | None = Form(default=None),
    description: str | None = Form(default=None, max_length=2000),
    issue_date: date | None = Form(default=None),
    expiration_date: date | None = Form(default=None),
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> DocumentResponse:
    filename = _validate_filename(file.filename)
    extension = PurePath(filename).suffix.lower()
    expected_media_type = ALLOWED_MEDIA_TYPES.get(extension)
    if expected_media_type is None or file.content_type != expected_media_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF, DOCX, and XLSX files with a matching MIME type are supported.",
        )

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded files cannot be empty.",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Files must not exceed 20 MB.",
        )
    _validate_file_signature(extension, content)
    normalized_description = description.strip() if description else None
    if normalized_description == "":
        normalized_description = None

    return save_uploaded_document(
        session,
        identity,
        storage,
        filename=filename,
        media_type=expected_media_type,
        content=content,
        scope=scope,
        tender_id=tender_id,
        category=category,
        description=normalized_description,
        issue_date=issue_date,
        expiration_date=expiration_date,
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_endpoint(
    document_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> DocumentResponse:
    _, document = get_document(session, identity, document_id)
    return document


@router.get("/{document_id}/download")
def download_document_endpoint(
    document_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    record, _ = get_document(session, identity, document_id)
    filename = quote(record.filename, safe="")
    try:
        content = storage.download(record.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document content is unavailable.",
        ) from exc
    return Response(
        content=content,
        media_type=record.media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document_endpoint(
    document_id: UUID,
    identity: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(get_db_session),
    storage: Storage = Depends(get_storage),
) -> Response:
    delete_document(session, identity, document_id, storage)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _validate_filename(filename: str | None) -> str:
    if not filename or len(filename) > 255 or filename != filename.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A safe filename is required.",
        )
    if (
        "/" in filename
        or "\\" in filename
        or any(character in filename for character in '<>:"|?*')
        or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        or filename.endswith((".", " "))
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The filename contains unsupported characters.",
        )
    stem = PurePath(filename).stem
    if not stem or stem in {".", ".."} or stem.upper() in WINDOWS_RESERVED_NAMES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The filename is not allowed.",
        )
    return filename


def _validate_file_signature(extension: str, content: bytes) -> None:
    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The uploaded content is not a valid PDF file.",
            )
        return

    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            member_names = {member.filename for member in members}
            total_uncompressed_size = sum(member.file_size for member in members)
            if len(members) > 2000 or total_uncompressed_size > 100 * 1024 * 1024:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="The office document exceeds safe processing limits.",
                )
    except zipfile.BadZipFile as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The uploaded office document is invalid.",
        ) from exc

    required_member = (
        "word/document.xml" if extension == ".docx" else "xl/workbook.xml"
    )
    if "[Content_Types].xml" not in member_names or required_member not in member_names:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The office document content does not match its file extension.",
        )
