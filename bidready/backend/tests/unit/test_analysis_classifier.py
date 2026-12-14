from uuid import uuid4

import pytest

from app.config import Settings
from app.intelligence.classification.requirements import RequirementCandidate
from app.intelligence.providers import classifier
from app.intelligence.providers.classifier import (
    ClassificationError,
    InvalidProviderResponse,
    OpenAICompatibleClassifier,
    build_classifier,
)


def _candidate() -> RequirementCandidate:
    return RequirementCandidate(
        source_document_id=uuid4(),
        page_number=1,
        section_heading="Administrative",
        evidence_excerpt="The bidder must submit a valid tax certificate.",
        title="The bidder must submit a valid tax certificate.",
        category="ADMINISTRATIVE",
        mandatory=True,
        confidence=0.88,
    )


def test_external_provider_is_disabled_by_default_and_requires_disclosure() -> None:
    assert build_classifier(Settings()).name == "rules"
    with pytest.raises(ClassificationError):
        build_classifier(
            Settings(
                ai_provider_enabled=True,
                ai_data_sharing_consent=False,
                ai_provider_url="https://provider.example/v1/chat/completions",
                ai_provider_model="test-model",
            )
        )


def test_malformed_provider_response_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"classifications":[{"index":1,"category":"LEGAL",'
                                '"mandatory":true,"confidence":0.9}]}'
                            )
                        }
                    }
                ]
            }

    monkeypatch.setattr(classifier.httpx, "post", lambda *args, **kwargs: FakeResponse())
    provider = OpenAICompatibleClassifier(
        "https://provider.example/v1/chat/completions",
        "test-model",
        None,
    )

    with pytest.raises(InvalidProviderResponse, match="indexes"):
        provider.classify([_candidate()])
