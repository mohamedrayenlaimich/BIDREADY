from collections.abc import Generator
from functools import lru_cache

from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.storage.base import Storage
from app.storage.supabase_storage import SupabaseStorage


def get_db_session() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@lru_cache
def get_storage() -> Storage:
    return SupabaseStorage()
