# Database schema plan

Use PostgreSQL and UUID primary keys for users, organizations, organization members, tenders, tender documents, requirements, company documents, evidence matches, compliance items, processing jobs, and audit logs.

Organization-scoped records must carry an organization ownership relationship. Enforce foreign keys, unique constraints, indexes, created/updated timestamps, and deliberate deletion behavior. A requirement can have multiple evidence matches; a company document may be reused across tenders through those matches.

Use Supabase Auth as the identity provider if selected; store the external user UUID as the application profile identity rather than duplicating credentials. Apply every schema change through Alembic.

The SQLAlchemy models include organization ownership and member roles, tender/document/requirement relationships, evidence matches, compliance items, processing jobs, and audit records. Organization company details include a legal identifier, industry, address, contact email, and phone number.

Revision `8c4f6b2a1d93` adds the organization company-detail columns as nullable fields. It is an additive migration that preserves existing organization rows. Its downgrade removes those newly added columns and any values subsequently stored in them. Migration tests upgrade an existing organization row and verify it remains intact.

Apply migrations to configured PostgreSQL using `python -m alembic upgrade head` from `backend`. The migration has not been applied to the configured remote database in this run because PostgreSQL rejected the configured password; no database DDL was executed.
