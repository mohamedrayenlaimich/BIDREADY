# System design

## Components

- React/Vite frontend with feature-owned UI and a typed API client.
- FastAPI backend exposing `/api/v1`.
- PostgreSQL through SQLAlchemy and Alembic when database configuration is supplied.
- Private local or Supabase-backed storage adapters.
- Separate document processing, AI-assisted interpretation, and deterministic rule boundaries.

## Request boundaries

Frontend → versioned API router → service workflow → repository → database.

Document workflows should dispatch processing outside request handlers. Processing stages preserve source page references; extracted or AI-produced data is schema-validated before persistence. Deterministic rules decide explicit checks such as document presence and expiry; AI results are suggestions requiring review.

## Current implementation

The frontend includes Supabase Auth session persistence, protected routes, bearer-token API requests, and organization onboarding. The API verifies token signature, expiry, issuer, and authenticated audience; it maps the verified subject to a profile and scopes organization APIs through memberships. SQLAlchemy models and an initial Alembic revision cover the initial domain entities. No external Supabase project, PostgreSQL database, durable queue, tender API, or AI provider is configured in this workspace.
