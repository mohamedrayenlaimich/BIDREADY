# API specification

The API is versioned under `/api/v1`. Implemented endpoints are:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health` | Process liveness and application identity |
| GET | `/api/v1/health/ready` | Database connectivity readiness |
| GET | `/api/v1/auth/me` | Verified caller's application profile |
| POST | `/api/v1/organizations` | Create a company workspace and owner membership |
| GET | `/api/v1/organizations/current` | Get a caller's first organization membership |
| PATCH | `/api/v1/organizations/current` | Update the current organization (owner/admin) |
| GET | `/api/v1/organizations/current/members` | List current organization members |
| POST | `/api/v1/organizations/current/members` | Add an existing profile with an assignable role |
| GET | `/api/v1/organizations/{organization_id}` | Get organization details for a member |

Planned resource groups include authentication, organizations, tenders, documents, requirements, evidence matches, compliance, and reports. Resource endpoints must validate input, enforce organization authorization, return consistent errors, and paginate list responses.

All routes except health checks require a Supabase bearer token. Registration and login are performed by the Supabase browser client; the API does not accept a submitted user UUID as identity. Current organization membership is resolved from the token subject. Member assignment accepts only an existing profile; admins cannot grant admin permissions. Liveness does not assert database readiness.

Organization creation requires `name`, `legal_identifier`, `industry`, `address`, `contact_email`, and `phone_number`. Existing organizations may keep these newly introduced values null until updated. Detail-by-ID requests return 404 for organizations the verified caller does not belong to.
