from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

DocumentScope = Literal["company", "tender"]
DocumentCategory = Literal[
    "tax_certificate",
    "company_registration",
    "social_security",
    "financial_statement",
    "insurance",
    "technical_certificate",
    "other",
]


class DocumentResponse(BaseModel):
    id: UUID
    scope: DocumentScope
    tender_id: UUID | None
    name: str
    media_type: str
    category: str | None
    description: str | None
    issue_date: date | None
    expiration_date: date | None
    uploaded_at: datetime
    expired: bool
