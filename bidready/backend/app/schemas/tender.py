from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TenderStatus = Literal[
    "draft",
    "under_review",
    "in_progress",
    "ready",
    "submitted",
    "archived",
    "active",
    "awarded",
    "lost",
]


class TenderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    reference_number: str | None = Field(default=None, max_length=120)
    issuing_authority: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=20_000)
    published_on: date | None = None
    submission_deadline: datetime | None = None
    estimated_budget: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    currency: str = Field(default="TND", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    source_url: str | None = Field(default=None, max_length=2048)
    status: TenderStatus = "draft"

    @field_validator("title", "reference_number", "issuing_authority", "description")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized and value == "":
            return None
        if not normalized:
            raise ValueError("Text fields cannot contain only whitespace.")
        return normalized

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Source URL must be an HTTP(S) URL.")
        return value


class TenderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    reference_number: str | None = Field(default=None, max_length=120)
    issuing_authority: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=20_000)
    published_on: date | None = None
    submission_deadline: datetime | None = None
    estimated_budget: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    source_url: str | None = Field(default=None, max_length=2048)
    status: TenderStatus | None = None

    @field_validator("title", "reference_number", "issuing_authority", "description")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text fields cannot contain only whitespace.")
        return normalized

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Source URL must be an HTTP(S) URL.")
        return value

    @model_validator(mode="after")
    def require_updates(self) -> "TenderUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one tender field must be provided.")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Tender title cannot be null.")
        if "currency" in self.model_fields_set and self.currency is None:
            raise ValueError("Currency cannot be null.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("Status cannot be null.")
        return self


class TenderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    reference_number: str | None
    issuing_authority: str | None
    description: str | None
    published_on: date | None
    submission_deadline: datetime | None
    estimated_budget: Decimal | None
    currency: str
    source_url: str | None
    status: TenderStatus
    created_at: datetime
    updated_at: datetime
