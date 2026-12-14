from supabase import Client, create_client
from storage3.exceptions import StorageApiError

from app.config import get_settings
from app.storage.base import Storage


class SupabaseStorage(Storage):
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for cloud storage."
            )
        self._client: Client = create_client(
            settings.supabase_url,
            settings.supabase_service_role_key,
        )
        self._bucket = settings.supabase_storage_bucket

    def upload(self, key: str, content: bytes, content_type: str) -> str:
        self._client.storage.from_(self._bucket).upload(
            key,
            content,
            file_options={"content-type": content_type, "upsert": "false"},
        )
        return key

    def delete(self, key: str) -> None:
        self._client.storage.from_(self._bucket).remove([key])

    def download(self, key: str) -> bytes:
        try:
            return self._client.storage.from_(self._bucket).download(key)
        except StorageApiError as exc:
            if str(exc.status) == "404":
                raise FileNotFoundError("Stored document was not found.") from exc
            raise
