from datetime import date
import logging
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.documents import CompanyDocument, TenderDocument
from app.models.organization import OrganizationMember
from app.models.tender import Tender
from app.schemas.document import DocumentCategory, DocumentResponse, DocumentScope
from app.services.organization_service import get_current_organization, require_admin
from app.storage.base import Storage

logger = logging.getLogger(__name__)


def _serialize_company_document(document: CompanyDocument) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        scope="company",
        tender_id=None,
        name=document.filename,
        media_type=document.media_type,
        category=document.document_type,
        description=document.description,
        issue_date=document.issued_on,
        expiration_date=document.expires_on,
        uploaded_at=document.created_at,
        expired=document.status == "expired"
        or (document.expires_on is not None and document.expires_on < date.today()),
    )


def _serialize_tender_document(document: TenderDocument) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        scope="tender",
        tender_id=document.tender_id,
        name=document.filename,
        media_type=document.media_type,
        category=None,
        description=document.description,
        issue_date=None,
        expiration_date=None,
        uploaded_at=document.created_at,
        expired=False,
    )


def list_documents(
    session: Session,
    identity: AuthenticatedUser,
    *,
    scope: DocumentScope | None,
    tender_id: UUID | None,
) -> list[DocumentResponse]:
    organization, _ = get_current_organization(session, identity.id)
    if tender_id:
        _get_tender(session, organization.id, tender_id)
        if scope == "company":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Company documents are not attached to tenders.",
            )
    documents: list[DocumentResponse] = []
    if scope in (None, "company") and tender_id is None:
        company_rows = session.scalars(
            select(CompanyDocument)
            .where(CompanyDocument.organization_id == organization.id)
            .order_by(CompanyDocument.created_at.desc(), CompanyDocument.id.asc())
        )
        documents.extend(_serialize_company_document(row) for row in company_rows)
    if scope in (None, "tender"):
        statement = select(TenderDocument).where(
            TenderDocument.organization_id == organization.id
        )
        if tender_id is not None:
            statement = statement.where(TenderDocument.tender_id == tender_id)
        rows = session.scalars(
            statement.order_by(TenderDocument.created_at.desc(), TenderDocument.id.asc())
        )
        documents.extend(_serialize_tender_document(row) for row in rows)
    return sorted(documents, key=lambda document: document.uploaded_at, reverse=True)


def save_uploaded_document(
    session: Session,
    identity: AuthenticatedUser,
    storage: Storage,
    *,
    filename: str,
    media_type: str,
    content: bytes,
    scope: DocumentScope,
    tender_id: UUID | None,
    category: DocumentCategory | None,
    description: str | None,
    issue_date: date | None,
    expiration_date: date | None,
) -> DocumentResponse:
    organization, membership = get_current_organization(session, identity.id)
    if membership.role == "viewer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Viewer permissions cannot upload documents.",
        )
    if scope == "company":
        if tender_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Company documents cannot be attached to a tender.",
            )
        if category is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A category is required for company documents.",
            )
        if issue_date and expiration_date and expiration_date < issue_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Expiration date cannot be earlier than issue date.",
            )
    else:
        if tender_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A tender ID is required for tender documents.",
            )
        if category is not None or issue_date is not None or expiration_date is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Company evidence metadata is only valid for company documents.",
            )
        _get_tender(session, organization.id, tender_id)

    storage_key = (
        f"{organization.id}/{scope}/{uuid4().hex}{_filename_extension(filename)}"
    )
    stored_key = storage.upload(storage_key, content, media_type)
    if scope == "company":
        document = CompanyDocument(
            organization_id=organization.id,
            filename=filename,
            storage_key=stored_key,
            media_type=media_type,
            document_type=category,
            description=description,
            issued_on=issue_date,
            expires_on=expiration_date,
            status="expired" if expiration_date and expiration_date < date.today() else "active",
        )
    else:
        document = TenderDocument(
            organization_id=organization.id,
            tender_id=tender_id,
            filename=filename,
            storage_key=stored_key,
            media_type=media_type,
            description=description,
            status="uploaded",
        )
    session.add(document)
    try:
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        try:
            storage.delete(stored_key)
        except Exception as cleanup_error:
            logger.error(
                "Document upload rollback could not remove stored content "
                "error_type=%s",
                type(cleanup_error).__name__,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Document metadata could not be saved and uploaded content cleanup failed.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document metadata could not be saved; uploaded content was removed.",
        ) from exc
    session.refresh(document)
    if isinstance(document, CompanyDocument):
        return _serialize_company_document(document)
    return _serialize_tender_document(document)


def get_document(
    session: Session,
    identity: AuthenticatedUser,
    document_id: UUID,
) -> tuple[CompanyDocument | TenderDocument, DocumentResponse]:
    organization, _ = get_current_organization(session, identity.id)
    company = session.scalar(
        select(CompanyDocument).where(
            CompanyDocument.id == document_id,
            CompanyDocument.organization_id == organization.id,
        )
    )
    if company is not None:
        return company, _serialize_company_document(company)
    tender_document = session.scalar(
        select(TenderDocument).where(
            TenderDocument.id == document_id,
            TenderDocument.organization_id == organization.id,
        )
    )
    if tender_document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return tender_document, _serialize_tender_document(tender_document)


def delete_document(
    session: Session,
    identity: AuthenticatedUser,
    document_id: UUID,
    storage: Storage,
) -> None:
    document, _ = get_document(session, identity, document_id)
    membership = session.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == document.organization_id,
            OrganizationMember.user_id == identity.id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    require_admin(membership)
    try:
        content = storage.download(document.storage_key)
    except FileNotFoundError:
        content = None
    try:
        storage.delete(document.storage_key)
    except Exception as exc:
        logger.warning(
            "Document storage deletion failed document_id=%s error_type=%s",
            document.id,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document content could not be deleted; its database record was retained.",
        ) from exc
    session.delete(document)
    try:
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        if content is not None:
            try:
                storage.upload(document.storage_key, content, document.media_type)
            except Exception as restore_error:
                logger.error(
                    "Document delete rollback could not restore stored content "
                    "document_id=%s error_type=%s",
                    document.id,
                    type(restore_error).__name__,
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Document deletion failed and content restoration requires administrator attention.",
                ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document deletion failed; the database record and stored content were retained.",
        ) from exc


def _get_tender(session: Session, organization_id: UUID, tender_id: UUID) -> Tender:
    tender = session.scalar(
        select(Tender).where(
            Tender.id == tender_id,
            Tender.organization_id == organization_id,
        )
    )
    if tender is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found.")
    return tender


def _filename_extension(filename: str) -> str:
    return filename[filename.rfind(".") :].lower()
