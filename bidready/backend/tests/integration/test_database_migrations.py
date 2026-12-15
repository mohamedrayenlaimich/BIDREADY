from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, inspect, text

from app.config import get_settings
from app.database.session import check_database_connection, dispose_database_engine

EXPECTED_TABLES = {
    "user_profiles",
    "organizations",
    "organization_members",
    "tenders",
    "tender_documents",
    "requirements",
    "company_documents",
    "evidence_matches",
    "compliance_items",
    "processing_jobs",
    "tender_analyses",
    "extraction_jobs",
    "document_extractions",
    "requirement_evidence",
    "compliance_assessments",
    "compliance_reviews",
    "compliance_reports",
    "bid_responses",
    "response_evidence",
    "bid_response_reviews",
    "proposal_sections",
    "audit_logs",
}


def test_database_connection_and_initial_migration(monkeypatch) -> None:
    backend_root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="bidready-db-") as directory:
        database_path = Path(directory) / "migration-test.sqlite"
        database_url = f"sqlite:///{database_path.as_posix()}"
        monkeypatch.setenv("DATABASE_URL", database_url)
        get_settings.cache_clear()
        dispose_database_engine()
        try:
            check_database_connection()

            alembic_config = Config(str(backend_root / "alembic.ini"))
            alembic_config.set_main_option(
                "script_location",
                str(backend_root / "migrations"),
            )
            alembic_config.set_main_option("sqlalchemy.url", database_url)
            command.upgrade(alembic_config, "19173aabc1bf")

            engine = create_engine(database_url)
            existing_user_id = uuid4()
            existing_organization_id = uuid4()
            existing_tender_id = uuid4()
            existing_requirement_id = uuid4()
            existing_document_id = uuid4()
            existing_evidence_match_id = uuid4()
            existing_compliance_item_id = uuid4()
            try:
                with engine.begin() as connection:
                    connection.execute(
                        text(
                            "INSERT INTO user_profiles (id, email, full_name) "
                            "VALUES (:id, :email, :full_name)"
                        ),
                        {
                            "id": existing_user_id.hex,
                            "email": "existing@example.test",
                            "full_name": "Existing User",
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO organizations (id, name, created_by_user_id) "
                            "VALUES (:id, :name, :creator_id)"
                        ),
                        {
                            "id": existing_organization_id.hex,
                            "name": "Existing Organization",
                            "creator_id": existing_user_id.hex,
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO tenders (id, organization_id, title, status) "
                            "VALUES (:id, :organization_id, :title, :status)"
                        ),
                        {
                            "id": existing_tender_id.hex,
                            "organization_id": existing_organization_id.hex,
                            "title": "Existing tender",
                            "status": "active",
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO requirements "
                            "(id, organization_id, tender_id, description, category, mandatory, status) "
                            "VALUES (:id, :organization_id, :tender_id, :description, "
                            ":category, :mandatory, :status)"
                        ),
                        {
                            "id": existing_requirement_id.hex,
                            "organization_id": existing_organization_id.hex,
                            "tender_id": existing_tender_id.hex,
                            "description": "Existing technical requirement",
                            "category": "technical",
                            "mandatory": True,
                            "status": "unreviewed",
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO company_documents "
                            "(id, organization_id, filename, storage_key, media_type, "
                            "document_type, status) "
                            "VALUES (:id, :organization_id, :filename, :storage_key, "
                            ":media_type, :document_type, :status)"
                        ),
                        {
                            "id": existing_document_id.hex,
                            "organization_id": existing_organization_id.hex,
                            "filename": "existing.pdf",
                            "storage_key": f"{existing_organization_id}/company/existing.pdf",
                            "media_type": "application/pdf",
                            "document_type": "tax_certificate",
                            "status": "active",
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO evidence_matches "
                            "(id, requirement_id, company_document_id, status, confidence, rationale) "
                            "VALUES (:id, :requirement_id, :document_id, :status, :confidence, :rationale)"
                        ),
                        {
                            "id": existing_evidence_match_id.hex,
                            "requirement_id": existing_requirement_id.hex,
                            "document_id": existing_document_id.hex,
                            "status": "accepted",
                            "confidence": 0.75,
                            "rationale": "Existing reviewed match",
                        },
                    )
                    connection.execute(
                        text(
                            "INSERT INTO compliance_items "
                            "(id, organization_id, tender_id, requirement_id, status, notes) "
                            "VALUES (:id, :organization_id, :tender_id, :requirement_id, :status, :notes)"
                        ),
                        {
                            "id": existing_compliance_item_id.hex,
                            "organization_id": existing_organization_id.hex,
                            "tender_id": existing_tender_id.hex,
                            "requirement_id": existing_requirement_id.hex,
                            "status": "compliant",
                            "notes": "Existing compliance decision",
                        },
                    )
            finally:
                engine.dispose()

            command.upgrade(alembic_config, "head")
            command.check(alembic_config)

            engine = create_engine(database_url)
            try:
                tables = set(inspect(engine).get_table_names())
                assert EXPECTED_TABLES <= tables
                assert "alembic_version" in tables
                assert {
                    "legal_identifier",
                    "industry",
                    "address",
                    "contact_email",
                    "phone_number",
                } <= {
                    column["name"]
                    for column in inspect(engine).get_columns("organizations")
                }
                assert {
                    "published_on",
                    "estimated_budget",
                    "currency",
                    "source_url",
                } <= {
                    column["name"]
                    for column in inspect(engine).get_columns("tenders")
                }
                assert {"description", "issued_on"} <= {
                    column["name"]
                    for column in inspect(engine).get_columns("company_documents")
                }
                assert {"assessment_id"} <= {
                    column["name"]
                    for column in inspect(engine).get_columns("compliance_items")
                }
                assert {
                    "organization_id",
                    "assessment_id",
                    "source_excerpt",
                    "source_page",
                    "expires_on",
                } <= {
                    column["name"]
                    for column in inspect(engine).get_columns("evidence_matches")
                }
                assert {
                    foreign_key["referred_table"]
                    for foreign_key in inspect(engine).get_foreign_keys("organization_members")
                } == {"organizations", "user_profiles"}
                with engine.begin() as connection:
                    existing_organization = connection.execute(
                        text(
                            "SELECT name, legal_identifier, industry "
                            "FROM organizations WHERE id = :id"
                        ),
                        {"id": existing_organization_id.hex},
                    ).one()
                    assert existing_organization == (
                        "Existing Organization",
                        None,
                        None,
                    )
                    existing_tender = connection.execute(
                        text("SELECT title, status, currency FROM tenders WHERE id = :id"),
                        {"id": existing_tender_id.hex},
                    ).one()
                    assert existing_tender == ("Existing tender", "active", "TND")
                    existing_requirement = connection.execute(
                        text(
                            "SELECT description, category, review_status "
                            "FROM requirements WHERE id = :id"
                        ),
                        {"id": existing_requirement_id.hex},
                    ).one()
                    assert existing_requirement == (
                        "Existing technical requirement",
                        "technical",
                        "NEEDS_REVIEW",
                    )
                    existing_match = connection.execute(
                        text(
                            "SELECT organization_id, status, rationale "
                            "FROM evidence_matches WHERE id = :id"
                        ),
                        {"id": existing_evidence_match_id.hex},
                    ).one()
                    assert existing_match == (
                        existing_organization_id.hex,
                        "accepted",
                        "Existing reviewed match",
                    )
                    existing_compliance = connection.execute(
                        text(
                            "SELECT status, notes FROM compliance_items WHERE id = :id"
                        ),
                        {"id": existing_compliance_item_id.hex},
                    ).one()
                    assert existing_compliance == (
                        "compliant",
                        "Existing compliance decision",
                    )
                    new_tender_id = uuid4().hex
                    connection.execute(
                        text(
                            "INSERT INTO tenders (id, organization_id, title, status) "
                            "VALUES (:id, :organization_id, :title, :status)"
                        ),
                        {
                            "id": new_tender_id,
                            "organization_id": existing_organization_id.hex,
                            "title": "New workflow status",
                            "status": "ready",
                        },
                    )
                    new_requirement_id = uuid4().hex
                    connection.execute(
                        text(
                            "INSERT INTO requirements "
                            "(id, organization_id, tender_id, description, category, mandatory, status) "
                            "VALUES (:id, :organization_id, :tender_id, :description, "
                            ":category, :mandatory, :status)"
                        ),
                        {
                            "id": new_requirement_id,
                            "organization_id": existing_organization_id.hex,
                            "tender_id": existing_tender_id.hex,
                            "description": "New legal requirement",
                            "category": "LEGAL",
                            "mandatory": True,
                            "status": "unreviewed",
                        },
                    )
                phase5_assessment_id = uuid4().hex
                with engine.begin() as connection:
                    connection.execute(
                        text(
                            "INSERT INTO compliance_assessments "
                            "(id, organization_id, tender_id, status, warnings, assessed_by) "
                            "VALUES (:id, :organization_id, :tender_id, :status, :warnings, :assessed_by)"
                        ),
                        {
                            "id": phase5_assessment_id,
                            "organization_id": existing_organization_id.hex,
                            "tender_id": existing_tender_id.hex,
                            "status": "COMPLETED",
                            "warnings": "[]",
                            "assessed_by": existing_user_id.hex,
                        },
                    )
                with pytest.raises(RuntimeError, match="Phase 5 compliance data exists"):
                    command.downgrade(alembic_config, "f4a91d2c7b10")
                with engine.begin() as connection:
                    assert connection.execute(
                        text(
                            "SELECT COUNT(*) FROM compliance_assessments WHERE id = :id"
                        ),
                        {"id": phase5_assessment_id},
                    ).scalar_one() == 1
                    connection.execute(
                        text("DELETE FROM compliance_assessments WHERE id = :id"),
                        {"id": phase5_assessment_id},
                    )
                with pytest.raises(RuntimeError, match="Phase 4 categories"):
                    command.downgrade(alembic_config, "e1230a6b93c4")
                with pytest.raises(RuntimeError, match="Cannot downgrade"):
                    command.downgrade(alembic_config, "8c4f6b2a1d93")
            finally:
                engine.dispose()
        finally:
            dispose_database_engine()
            get_settings.cache_clear()
