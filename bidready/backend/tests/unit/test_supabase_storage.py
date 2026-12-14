import pytest
from storage3.exceptions import StorageApiError

from app.config import Settings
from app.storage import supabase_storage


def test_missing_supabase_object_is_reported_as_file_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MissingBucket:
        def download(self, key: str) -> bytes:
            del key
            raise StorageApiError("missing object", "not_found", 404)

    class StorageClient:
        def from_(self, bucket: str) -> MissingBucket:
            assert bucket == "private-documents"
            return MissingBucket()

    class SupabaseClient:
        storage = StorageClient()

    monkeypatch.setattr(
        supabase_storage,
        "get_settings",
        lambda: Settings(
            supabase_url="https://project.example",
            supabase_service_role_key="test-only",
            supabase_storage_bucket="private-documents",
        ),
    )
    monkeypatch.setattr(
        supabase_storage,
        "create_client",
        lambda url, key: SupabaseClient(),
    )

    with pytest.raises(FileNotFoundError):
        supabase_storage.SupabaseStorage().download("org/company/test.pdf")
