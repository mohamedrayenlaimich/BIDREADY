from abc import ABC, abstractmethod


class Storage(ABC):
    @abstractmethod
    def upload(self, key: str, content: bytes, content_type: str) -> str:
        """Store private content and return its opaque storage key."""

    @abstractmethod
    def download(self, key: str) -> bytes:
        """Read private content by opaque storage key."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete content by opaque storage key."""
