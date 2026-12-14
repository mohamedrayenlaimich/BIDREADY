from pathlib import Path

from app.config import get_settings
from app.storage.base import Storage


class LocalStorage(Storage):
    def __init__(self, root: Path | None = None) -> None:
        configured_root = root or Path(get_settings().local_storage_path)
        self.root = configured_root.resolve()

    def _resolve(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if target != self.root and self.root not in target.parents:
            raise ValueError("Storage keys must stay within the configured storage directory.")
        return target

    def upload(self, key: str, content: bytes, content_type: str) -> str:
        del content_type
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return key

    def download(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists():
            target.unlink()
