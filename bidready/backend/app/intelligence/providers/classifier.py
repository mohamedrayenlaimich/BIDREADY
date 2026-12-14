from __future__ import annotations

from dataclasses import replace
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings
from app.intelligence.classification.requirements import RequirementCandidate
from app.schemas.analysis import RequirementCategory


class ClassificationError(Exception):
    error_code = "CLASSIFICATION_FAILED"


class InvalidProviderResponse(ClassificationError):
    error_code = "INVALID_PROVIDER_RESPONSE"


class RequirementClassifier(Protocol):
    @property
    def name(self) -> str: ...

    def classify(
        self,
        candidates: list[RequirementCandidate],
    ) -> list[RequirementCandidate]: ...


class ProviderClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    category: RequirementCategory
    mandatory: bool
    confidence: float = Field(ge=0, le=1)


class ProviderClassificationList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    classifications: list[ProviderClassification]


class RuleBasedClassifier:
    name = "rules"

    def classify(
        self,
        candidates: list[RequirementCandidate],
    ) -> list[RequirementCandidate]:
        return candidates


class OpenAICompatibleClassifier:
    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str | None,
    ) -> None:
        self._endpoint = endpoint
        self._model = model
        self._api_key = api_key

    @property
    def name(self) -> str:
        return "openai-compatible"

    def classify(
        self,
        candidates: list[RequirementCandidate],
    ) -> list[RequirementCandidate]:
        if not candidates:
            return []
        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Classify each supplied tender excerpt. Do not add, remove, "
                        "rewrite, summarize, or infer requirements. Return only JSON "
                        "with a classifications array; each entry must contain index, "
                        "category, mandatory, confidence. Categories: ADMINISTRATIVE, "
                        "TECHNICAL, FINANCIAL, ELIGIBILITY, LEGAL, SUBMISSION, EVALUATION."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"index": index, "evidence_excerpt": candidate.evidence_excerpt}
                        for index, candidate in enumerate(candidates)
                    ],
                },
            ],
            "response_format": {"type": "json_object"},
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        try:
            response = httpx.post(
                self._endpoint,
                json=payload,
                headers=headers,
                timeout=60,
                follow_redirects=False,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            validated = ProviderClassificationList.model_validate_json(content)
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
        ) as exc:
            raise ClassificationError(
                "The configured classification provider returned an unusable response."
            ) from exc

        if len(validated.classifications) != len(candidates):
            raise InvalidProviderResponse(
                "Provider classifications did not match the candidate count."
            )
        by_index = {item.index: item for item in validated.classifications}
        if len(by_index) != len(candidates) or set(by_index) != set(range(len(candidates))):
            raise InvalidProviderResponse(
                "Provider classifications contained duplicate or missing indexes."
            )
        return [
            replace(
                candidate,
                category=by_index[index].category,
                mandatory=by_index[index].mandatory,
                confidence=by_index[index].confidence,
            )
            for index, candidate in enumerate(candidates)
        ]


def build_classifier(settings: Settings) -> RequirementClassifier:
    if not settings.ai_provider_enabled:
        return RuleBasedClassifier()
    if not settings.ai_data_sharing_consent:
        raise ClassificationError(
            "AI provider is enabled without explicit private-document data-sharing consent."
        )
    if not settings.ai_provider_url or not settings.ai_provider_model:
        raise ClassificationError(
            "AI provider URL and model must be configured when provider mode is enabled."
        )
    return OpenAICompatibleClassifier(
        settings.ai_provider_url,
        settings.ai_provider_model,
        settings.ai_provider_api_key,
    )
