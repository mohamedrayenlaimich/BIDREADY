from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.user import UserProfile


def get_or_create_profile(
    session: Session,
    identity: AuthenticatedUser,
) -> UserProfile:
    profile = session.get(UserProfile, identity.id)
    if profile is not None:
        changed = False
        if identity.email is not None:
            if profile.email != identity.email:
                profile.email = identity.email
                changed = True
        if identity.full_name and profile.full_name != identity.full_name:
            profile.full_name = identity.full_name
            changed = True
        if changed:
            session.commit()
            session.refresh(profile)
        return profile

    profile = UserProfile(
        id=identity.id,
        email=identity.email,
        full_name=identity.full_name,
    )
    session.add(profile)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        profile = session.scalar(
            select(UserProfile).where(UserProfile.id == identity.id)
        )
        if profile is None:
            raise
        return profile
    session.refresh(profile)
    return profile
