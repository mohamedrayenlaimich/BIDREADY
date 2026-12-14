from uuid import UUID

from fastapi import HTTPException, status


def require_organization_access(
    requested_organization_id: UUID,
    member_organization_ids: set[UUID],
) -> None:
    if requested_organization_id not in member_organization_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organization.",
        )
