# HUD-BE-04.45 ADR-001 — Persist Session Authentication Assurance Context

| Field | Value |
|---|---|
| Decision | ADR-HUD-IDN-045-001 |
| Status | ACCEPTED — IMPLEMENTED ON ISOLATED MIGRATION CANDIDATE |
| Date | 2026-12-17 |
| Scope | Global identity persistence |
| Related contract | HUD-BE-04.42 Identity Persistence Contract v1.0 |
| Related work | HUD-BE-04.43 ORM; HUD-BE-04.44 migration candidate; HUD-BE-04.45 repositories |
| Database mutation | Disposable PostgreSQL CI only |

## 1. Context

The existing domain/service contract already carried assurance_context in SessionDescriptor and SessionStorePort.create(), and UserPrincipal also carried the resulting authentication assurance context. The accepted identity_sessions schema did not persist it. That was a real contract mismatch: a descriptor reconstructed from a server-side Session row could not faithfully return the value used when the Session was issued.

The accepted schema also allowed last_seen_at to be NULL, while the domain SessionSummary incorrectly required a non-null timestamp.

## 2. Decision A — Persist assurance context per Session

Add assurance_context VARCHAR(64) NOT NULL to identity_sessions.

Rules:

1. It is a server-assigned, opaque, bounded label identifying the authentication assurance achieved when that Session was established.
2. The authentication application service derives it only from completed server-verified authentication steps. Client input cannot choose or elevate it.
3. The value is stable for the Session lifetime unless a separately approved step-up/re-authentication policy explicitly replaces it.
4. The controlled vocabulary and step-up policy remain owned by the authentication policy layer. This ADR does not invent the full vocabulary or numeric assurance levels.
5. A CHECK constraint rejects empty/whitespace-only values; the VARCHAR bound enforces the 64-character maximum.
6. The value must not contain passwords, raw OTPs, verification proofs, provider access tokens, session secrets, contact values, or personal data.
7. The repository returns the stored label as part of IdentitySessionRecord; the session application adapter maps it to SessionDescriptor and the trusted UserPrincipal context.

Illustrative labels such as password and password+mfa are examples only, not a final closed enumeration.

### Rationale

Authentication assurance is a property of the issued Session, not a UI-only display value. Persisting the server-derived label makes session reconstruction deterministic and supports policy checks for sensitive operations without trusting client claims or inferring the method from an unauthenticated request.

### Consequences

- Add the column and a named CHECK constraint to the identity ORM and isolated candidate migration revision 20261217_idn01.
- Include the field in immutable Session domain records and repository projections.
- Require it when constructing NewIdentitySession and SessionDescriptor; do not apply a silent default.
- Add PostgreSQL migration tests for required/non-empty behavior and repository round-trip tests.
- No deployed database requires a forward migration because this candidate has not been merged or applied to any persistent environment. If that status changes, do not rewrite an applied migration; create a new forward revision instead.

## 3. Decision B — Keep last_seen_at nullable

The SQL column remains nullable and the domain SessionSummary.last_seen_at becomes datetime | None.

Rationale: a newly created Session may not yet have a later accepted activity event. Storing a synthetic timestamp would misrepresent activity. A NULL value means no last-seen event has been recorded.

Consequences:
- Repository records preserve NULL as None.
- Session listing code must render an explicit “not yet recorded” state rather than inventing a timestamp.
- Updates to last_seen_at occur through the Session repository and remain transactionally scoped.

## 4. Alternatives rejected

### Remove assurance_context from SessionDescriptor and SessionStorePort

Rejected because it would discard an already-used service contract field and make it impossible to reconstruct the actual assurance associated with a Session after a process restart.

### Keep assurance_context only in memory

Rejected because in-memory context is lost between requests and application instances, and cannot be the authoritative source for risk-based session decisions.

### Store raw authentication methods or proof material

Rejected because raw proof, OTPs, provider responses, and secrets must never be persisted in this field.

### Make last_seen_at non-null with a creation-time default

Rejected because creation time is not the same thing as last accepted activity.

## 5. Verification gates

The decision is verified on disposable PostgreSQL. The following gates passed on candidate-head commit `18ae7393c5fa56059e9d6776794742827b517371` (Backend Attendance run #189 and Identity Contract run #237):

- ORM metadata contains the required bounded assurance field and named CHECK.
- Alembic SQL renders the column and constraint in the identity_sessions table creation.
- Missing/default-less assurance input is rejected by PostgreSQL.
- Empty/whitespace-only assurance is rejected.
- A valid assurance label round-trips through the Session repository.
- New Session with last_seen_at NULL maps to a domain record with last_seen_at is None.
- Full repository tests and metadata drift checks pass.

**Decision status:** ACCEPTED, IMPLEMENTED, AND VERIFIED on the isolated candidate branch. The assurance-context column, constraints, repository round-trip, and nullable last_seen_at behavior passed candidate-head CI. No persistent database has been modified.
