from enum import StrEnum


class ComplianceStatus(StrEnum):
    COMPLIANT = "compliant"
    NEEDS_REVIEW = "needs_review"
    MISSING = "missing"


def resolve_compliance_status(
    *,
    mandatory: bool,
    evidence_present: bool,
    verified: bool,
) -> ComplianceStatus:
    if not evidence_present:
        return ComplianceStatus.MISSING if mandatory else ComplianceStatus.NEEDS_REVIEW
    if not verified:
        return ComplianceStatus.NEEDS_REVIEW
    return ComplianceStatus.COMPLIANT
