from collections.abc import Callable

Extractor = Callable[[bytes], str]


class UnsupportedDocumentType(ValueError):
    """Raised when no registered extractor supports a document type."""


class DocumentDispatcher:
    def __init__(self) -> None:
        self._extractors: dict[str, Extractor] = {}

    def register(self, media_type: str, extractor: Extractor) -> None:
        self._extractors[media_type.lower()] = extractor

    def extract(self, media_type: str, content: bytes) -> str:
        extractor = self._extractors.get(media_type.lower())
        if extractor is None:
            raise UnsupportedDocumentType(f"No extractor registered for {media_type}.")
        return extractor(content)
