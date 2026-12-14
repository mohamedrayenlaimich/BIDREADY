from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MemberRole = Literal["owner", "admin", "member", "viewer"]
AssignableMemberRole = Literal["admin", "member", "viewer"]


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    legal_identifier: str = Field(min_length=1, max_length=100)
    industry: str = Field(min_length=1, max_length=150)
    address: str = Field(min_length=1, max_length=1000)
    contact_email: str = Field(
        min_length=3,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    phone_number: str = Field(min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Organization name cannot be blank.")
        return normalized

    @field_validator(
        "legal_identifier",
        "industry",
        "address",
        "contact_email",
        "phone_number",
    )
    @classmethod
    def normalize_required_fields(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Company information cannot be blank.")
        return normalized


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_identifier: str | None = Field(default=None, min_length=1, max_length=100)
    industry: str | None = Field(default=None, min_length=1, max_length=150)
    address: str | None = Field(default=None, min_length=1, max_length=1000)
    contact_email: str | None = Field(
        default=None,
        min_length=3,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    phone_number: str | None = Field(default=None, min_length=1, max_length=50)

    @field_validator(
        "name",
        "legal_identifier",
        "industry",
        "address",
        "contact_email",
        "phone_number",
    )
    @classmethod
    def normalize_optional_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Company information cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def require_update_fields(self) -> "OrganizationUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one organization field must be provided.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Organization name cannot be null.")
        return self


class OrganizationMemberCreate(BaseModel):
    user_id: UUID
    role: AssignableMemberRole = "member"


class OrganizationMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    email: str | None
    full_name: str | None
    role: MemberRole


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    legal_identifier: str | None
    industry: str | None
    address: str | None
    contact_email: str | None
    phone_number: str | None
    created_by_user_id: UUID
    created_at: datetime
    updated_at: datetime


class CurrentOrganizationResponse(OrganizationResponse):
    role: MemberRole
    members: list[OrganizationMemberResponse]
