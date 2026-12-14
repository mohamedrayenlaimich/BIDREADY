# ADR-001: Initial application architecture

- Status: Accepted for the initial foundation
- Date: 2026-12-05

## Context

BidReady needs a maintainable frontend and backend boundary for a multi-organization procurement workflow with private documents and AI-assisted analysis.

## Decision

Use React, TypeScript, Vite, and feature-oriented frontend modules. Use FastAPI and Pydantic for the API, SQLAlchemy/Alembic for PostgreSQL, and adapters for file storage. Keep extraction, AI interpretation, and deterministic compliance logic in separate backend modules.

## Consequences

The initial scaffold can be developed and verified independently of a configured database. The selected stack adds separate frontend and backend dependency management. Authentication, durable jobs, storage policies, and production deployment require additional decisions and implementation.
