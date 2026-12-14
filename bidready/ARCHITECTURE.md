# Architecture

## Current foundation

- `frontend/`: React, TypeScript, Vite, Tailwind CSS, and feature-oriented UI structure.
- `backend/`: FastAPI application, Supabase JWT verification, SQLAlchemy models, Alembic migrations, and organization API.
- `docs/`: product, architecture, development, and decision documentation.
- `scripts/`: Windows PowerShell setup, run, and test commands.

The frontend communicates with `/api/v1`; Vite proxies local API requests to FastAPI. Supabase Auth handles browser registration, login, and session persistence. The backend validates bearer tokens through the project's JWKS (or a backend-only secret for legacy HS256). PostgreSQL uses SQLAlchemy, with all schema changes managed by Alembic.

## Intended boundaries

HTTP routes validate and delegate. Business workflows belong in services, data access in repositories, document extraction in processing modules, AI-assisted interpretation in intelligence modules, and explicit compliance checks in deterministic rules. AI output must be validated and traceable to source material; it must not be treated as legal determination.

The Supabase subject UUID is the application profile primary key; credentials remain in Supabase Auth. Organization creation assigns an owner membership from the verified token identity. Reads and updates resolve organization membership from the verified user, and only owners/admins can update organizations or add members. Private documents must use controlled storage and never be exposed through public URLs.

## Current limitations

Authentication and organization APIs, database models, and an initial migration are implemented and covered by SQLite tests. They have not yet been exercised against a configured Supabase project or PostgreSQL instance. Durable jobs, document processing, and AI providers remain unconfigured.
