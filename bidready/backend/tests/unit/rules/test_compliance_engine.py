from app.rules.compliance_engine import (
    ComplianceStatus,
    resolve_compliance_status,
)


def test_missing_mandatory_evidence_is_not_compliant() -> None:
    status = resolve_compliance_status(
        mandatory=True,
        evidence_present=False,
        verified=False,
    )

    assert status is ComplianceStatus.MISSING


def test_present_unverified_evidence_needs_review() -> None:
    status = resolve_compliance_status(
        mandatory=True,
        evidence_present=True,
        verified=False,
    )

    assert status is ComplianceStatus.NEEDS_REVIEW
