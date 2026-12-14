from datetime import date
from io import BytesIO
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.dependencies import get_db_session, get_storage
from app.models.documents import CompanyDocument, TenderDocument
from app.models.organization import OrganizationMember
from app.models.user import UserProfile


class MemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}

    def upload(self, key: str, content: bytes, content_type: str) -> str:
        self.files[key] = (content, content_type)
        return key

    def download(self, key: str) -> bytes:
        return self.files[key][0]

    def delete(self, key: str) -> None:
        self.files.pop(key, None)


def create_organization(test_client: TestClient) -> None:
    response = test_client.post(
        "/api/v1/organizations",
        json={
            "name": "Document Test Company",
            "legal_identifier": "DOC-1",
            "industry": "Construction",
            "address": "Test address",
            "contact_email": "docs@example.test",
            "phone_number": "000",
        },
    )
    assert response.status_code == 201


def _docx_content() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    return buffer.getvalue()


def test_company_document_upload_expiry_download_and_delete(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    upload = test_client.post(
        "/api/v1/documents/upload",
        data={
            "scope": "company",
            "category": "tax_certificate",
            "description": "Tax evidence",
            "issue_date": "2025-01-01",
            "expiration_date": "2025-01-31",
        },
        files={"file": ("certificate.pdf", b"%PDF-1.7 safe sample", "application/pdf")},
    )

    assert upload.status_code == 201, upload.text
    document = upload.json()
    assert document["name"] == "certificate.pdf"
    assert document["category"] == "tax_certificate"
    assert document["expired"] is True
    assert "storage_key" not in document
    assert test_client.get("/api/v1/documents?scope=company").json()[0]["id"] == document["id"]

    downloaded = test_client.get(f"/api/v1/documents/{document['id']}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-1.7 safe sample"
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert "storage_key" not in downloaded.headers["content-disposition"]

    with db_session_factory() as session:
        row = session.get(CompanyDocument, UUID(document["id"]))
        assert row is not None
        organization_id = session.scalar(select(OrganizationMember.organization_id))
        assert row.organization_id == organization_id
        assert row.storage_key.startswith(f"{organization_id}/company/")
        assert row.issued_on == date(2025, 1, 1)
        assert row.expires_on == date(2025, 1, 31)
        storage_key = row.storage_key

    assert test_client.delete(f"/api/v1/documents/{document['id']}").status_code == 204
    assert storage_key not in storage.files
    with db_session_factory() as session:
        assert session.get(CompanyDocument, UUID(document["id"])) is None


def test_tender_document_upload_and_tender_delete_removes_content(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    tender_response = test_client.post("/api/v1/tenders", json={"title": "Private tender"})
    assert tender_response.status_code == 201
    tender_id = tender_response.json()["id"]
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    upload = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "tender", "tender_id": tender_id},
        files={
            "file": (
                "requirements.docx",
                _docx_content(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["id"]
    assert upload.json()["scope"] == "tender"
    assert upload.json()["tender_id"] == tender_id
    assert test_client.get(f"/api/v1/documents?scope=tender&tender_id={tender_id}").json()

    with db_session_factory() as session:
        row = session.get(TenderDocument, UUID(document_id))
        assert row is not None
        organization_id = session.scalar(select(OrganizationMember.organization_id))
        assert row.organization_id == organization_id
        assert row.tender_id == UUID(tender_id)
        assert row.storage_key.startswith(f"{organization_id}/tender/")
        storage_key = row.storage_key

    assert test_client.delete(f"/api/v1/tenders/{tender_id}").status_code == 204
    assert storage_key not in storage.files
    with db_session_factory() as session:
        assert session.get(TenderDocument, UUID(document_id)) is None


def test_upload_rejects_empty_invalid_or_unsafe_files(test_client: TestClient) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage

    empty = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    invalid_signature = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("spoof.pdf", b"not a pdf", "application/pdf")},
    )
    unsafe_name = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("../unsafe.pdf", b"%PDF-1.7", "application/pdf")},
    )
    mime_mismatch = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("file.pdf", b"%PDF-1.7", "text/plain")},
    )
    oversized = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={
            "file": (
                "oversized.pdf",
                b"%PDF-" + b"0" * (20 * 1024 * 1024 + 1 - len(b"%PDF-")),
                "application/pdf",
            )
        },
    )
    assert empty.status_code == 422
    assert invalid_signature.status_code == 422
    assert unsafe_name.status_code == 422
    assert mime_mismatch.status_code == 415
    assert oversized.status_code == 413
    assert storage.files == {}


def test_document_access_and_upload_are_organization_scoped(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("private.pdf", b"%PDF-1.7", "application/pdf")},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]

    viewer_id = uuid4()
    with db_session_factory() as session:
        organization_id = session.scalar(select(OrganizationMember.organization_id))
        session.add(UserProfile(id=viewer_id, email="viewer@example.test"))
        session.add(
            OrganizationMember(
                organization_id=organization_id,
                user_id=viewer_id,
                role="viewer",
            )
        )
        session.commit()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=viewer_id,
        email="viewer@example.test",
    )

    assert test_client.get("/api/v1/documents").status_code == 200
    assert test_client.get(f"/api/v1/documents/{document_id}").status_code == 200
    assert test_client.get(
        f"/api/v1/documents/{document_id}/download"
    ).content == b"%PDF-1.7"
    denied_upload = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("viewer.pdf", b"%PDF-1.7", "application/pdf")},
    )
    denied_delete = test_client.delete(f"/api/v1/documents/{document_id}")
    assert denied_upload.status_code == 403
    assert denied_delete.status_code == 403

    intruder_id = uuid4()
    test_client.app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=intruder_id,
        email="intruder@example.test",
    )
    assert test_client.get(f"/api/v1/documents/{document_id}").status_code == 404
    assert test_client.get(f"/api/v1/documents/{document_id}/download").status_code == 404
    denied_upload = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("intruder.pdf", b"%PDF-1.7", "application/pdf")},
    )
    assert denied_upload.status_code == 404
    assert test_client.delete(f"/api/v1/documents/{document_id}").status_code == 404


def test_upload_commit_failure_removes_unassociated_storage_object(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage

    def failed_commit_session():
        with db_session_factory() as session:
            def fail_commit() -> None:
                raise SQLAlchemyError("synthetic commit failure")

            session.commit = fail_commit
            yield session

    test_client.app.dependency_overrides[get_db_session] = failed_commit_session
    response = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("uncommitted.pdf", b"%PDF-1.7", "application/pdf")},
    )

    assert response.status_code == 500
    assert storage.files == {}
    with db_session_factory() as session:
        assert session.scalar(select(CompanyDocument.id)) is None


def test_delete_commit_failure_restores_storage_and_retains_record(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("retained.pdf", b"%PDF-1.7 original", "application/pdf")},
    )
    assert uploaded.status_code == 201
    document_id = UUID(uploaded.json()["id"])
    with db_session_factory() as session:
        record = session.get(CompanyDocument, document_id)
        assert record is not None
        storage_key = record.storage_key

    def failed_commit_session():
        with db_session_factory() as session:
            def fail_commit() -> None:
                raise SQLAlchemyError("synthetic commit failure")

            session.commit = fail_commit
            yield session

    test_client.app.dependency_overrides[get_db_session] = failed_commit_session
    response = test_client.delete(f"/api/v1/documents/{document_id}")

    assert response.status_code == 500
    assert storage.files[storage_key][0] == b"%PDF-1.7 original"
    with db_session_factory() as session:
        assert session.get(CompanyDocument, document_id) is not None


def test_storage_delete_failure_retains_database_record_and_content(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    storage = MemoryStorage()
    test_client.app.dependency_overrides[get_storage] = lambda: storage
    uploaded = test_client.post(
        "/api/v1/documents/upload",
        data={"scope": "company", "category": "other"},
        files={"file": ("delete-failure.pdf", b"%PDF-1.7 original", "application/pdf")},
    )
    assert uploaded.status_code == 201
    document_id = UUID(uploaded.json()["id"])
    with db_session_factory() as session:
        record = session.get(CompanyDocument, document_id)
        assert record is not None
        storage_key = record.storage_key

    def fail_delete(key: str) -> None:
        raise RuntimeError("synthetic storage failure")

    storage.delete = fail_delete
    response = test_client.delete(f"/api/v1/documents/{document_id}")

    assert response.status_code == 503
    assert storage.files[storage_key][0] == b"%PDF-1.7 original"
    with db_session_factory() as session:
        assert session.get(CompanyDocument, document_id) is not None


def test_legacy_company_document_category_remains_listable(
    test_client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    create_organization(test_client)
    with db_session_factory() as session:
        organization_id = session.scalar(select(OrganizationMember.organization_id))
        session.add(
            CompanyDocument(
                organization_id=organization_id,
                filename="legacy.pdf",
                storage_key=f"{organization_id}/company/legacy.pdf",
                media_type="application/pdf",
                document_type="legacy_category",
                status="active",
            )
        )
        session.commit()

    response = test_client.get("/api/v1/documents?scope=company")

    assert response.status_code == 200
    assert response.json()[0]["category"] == "legacy_category"
