# HUD-G1 — Gate B Production Evidence Register

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | G1 / Identity Gate B |
| Version | 0.1 |
| Date | 2026-12-19 |
| Status | OPEN / BLOCKED — evidence register prepared; production evidence and accountable approvals not yet supplied |
| Identity implementation branch | `feature/hudoorak-ptb09-11-20-21-23-runtime-integration-v2` |
| Runtime code-evidence commit | `03dda104109758fb21cba819500601209470b06b` |
| Latest feature documentation/CI head | `577f4c538f65eacf97757249da66b31126008fcb` |
| Latest exact-head CI run | [50484257864](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50484257864) — SUCCESS |
| Related PR | #41 (Draft, unmerged) |

## 1. Purpose and decision rule

This register defines the evidence required to close Identity Gate B before any identity release, production migration, or branch-stack integration is accepted.

It separates three different forms of proof:

1. **Synthetic engineering evidence:** tests against disposable PostgreSQL/PgBouncer fixtures. This proves the tested implementation slice and is recorded as `PASS_SYNTHETIC`.
2. **Target-environment evidence:** read-only inventory, staged migration/rollback rehearsal, production-like RLS and operations checks against an approved target environment. These results must name the exact environment, PostgreSQL version, branch/commit, operator, time, and immutable report artifact.
3. **Accountable approval:** written acceptance from the Security, Database, and Operations owners. A passing CI job or an AI-generated checklist cannot substitute for those approvals.

A row may be marked `PASS` only when its stated acceptance evidence is attached or referenced and independently reviewable. Do not convert missing/hidden catalog visibility into a pass. Do not connect to a production database, execute DDL, change grants/RLS, or run migrations as part of this document-only preparation.

## 2. Evidence currently established

The code-evidence revision is `03dda104109758fb21cba819500601209470b06b`; subsequent commits up to documentation/CI head `577f4c538f65eacf97757249da66b31126008fcb` updated only the evidence/readiness documentation and workflow path filters. The exact latest head passed [CI run 50484257864](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50484257864): 8 FastAPI, 31 Argon2id, 11 Attendance session-binding and 88 PostgreSQL/RLS/PgBouncer tests.

| ID | Area | Evidence available | Current disposition |
|---|---|---|---|
| GB-E01 | Login and password verification | CI run [50483263184](https://github.com/MohamedOmer00/Hudoorak-SmartAttendance/actions/runs/50483263184) on the exact current feature head: 8 FastAPI, 31 Argon2id, 11 Attendance session-binding, and 88 PostgreSQL/RLS/PgBouncer tests passed. | `PASS_SYNTHETIC` |
| GB-E02 | Tenant/account-only context | The same disposable PostgreSQL integration suite exercises Organization scope, account-only context, and denial of tenant rows from account-only context. | `PASS_SYNTHETIC` |
| GB-E03 | Session security | Synthetic verified login issues a database-backed session; the database stores SHA-256 digests rather than raw session credentials; rotation/revocation, CSRF and stale-token denial tests pass. | `PASS_SYNTHETIC` |
| GB-E04 | Lifecycle and concurrency | Synthetic PostgreSQL tests cover User, Organization, Branch and Membership lifecycle commands, audit events and serialization against in-flight Bootstrap. | `PASS_SYNTHETIC` |
| GB-E05 | CI chain health | PR #39, #41, #42 and #43 each have successful current-head CI evidence. The stacked branches are still behind their current bases and have not been rebased/merged. | `PASS_BRANCH_CI_ONLY` |
| GB-E06 | Production database ACL/RLS baseline | `HUD-DB-02` records a prior read-only inventory against a disposable PostgreSQL 18.7 database. It reported only two RLS policies in that inspected database (audit events and retention holds), both using BRANCH-scope predicates; it also noted other tenant-bearing tables had object grants but no tenant RLS policy in that inventory. The Student table had zero rows in the earlier integrity preflight, so those counts did not prove representative row-level integrity. | `BLOCKED` — historical disposable evidence only; not a current production inventory |
| GB-E07 | Production migration evidence | Current identity implementation branch has no approved production Alembic migration or migration rehearsal evidence for the canonical `identity.*` / `tenant.*` identity fixture contract. | `BLOCKED` |
| GB-E08 | Production secret/observability evidence | Synthetic log-redaction tests exist for selected paths. No complete production secret-store, PostgreSQL log, external APM/tracing, or all-engine redaction report is attached. | `BLOCKED` |
| GB-E09 | Production abuse/resource controls | Database-backed per-identifier login throttling is synthetically tested. No production Argon2 capacity/load report or distributed edge/IP throttling evidence is attached. | `BLOCKED` |
| GB-E10 | Operational readiness | A prior disposable cleanup fixture design records 82/82 synthetic CI tests and a synthetic backlog benchmark at 100, 1,000 and 3,000 rows in `HUD-BE-04.54`. That evidence explicitly does not approve a production TTL, batch ceiling, scheduler identity, schedule, alert threshold, backup/restore, legal-hold policy or recovery process. No approved production runbooks/rehearsals are attached. | `BLOCKED` — synthetic cleanup behavior only; production policy and rehearsals absent |
| GB-E11 | Formal reviews | No signed Security, Database, or Operations Gate B approval artifact is present in the reviewed branch evidence. | `BLOCKED` |

## 3. Mandatory closure work

### GB-01 — Approved environment and target inventory

**Responsible:** Database owner + Operations owner  
**Required evidence:**
- Written authorization naming the exact target (disposable, staging, or production-read-only), database, endpoint class, permitted actions, operator and time window.
- PostgreSQL major/minor version, extensions, topology, pooler mode and deployment generation.
- Evidence that the inspected target is the intended Hudoorak environment; redact endpoints and secrets in the report.

**Acceptance:** the environment and permitted scope are explicit; no write-capable credential is used for a read-only inventory. Missing catalog visibility is recorded as an evidence gap.

**Current status:** `BLOCKED — no approved target inventory is attached.`

### GB-02 — Full database ownership, grants and RLS inventory

**Responsible:** Database owner, reviewed by Security  
**Existing tool:** `scripts/preflight/pg18_security_acl_rls_preflight.sql` (read-only; PostgreSQL 18.x guard; REPEATABLE READ READ ONLY; ROLLBACK).

**Required evidence:**
- Preserve the raw preflight output and its SHA-256 checksum.
- Inventory every table, partition, view, materialized view, sequence and function that contains or exposes tenant-bearing, identity, student, attendance, audit, retention, biometric or credential data.
- For each relevant object record owner, grants, PUBLIC ACLs, FORCE/ENABLE RLS state, all policies, function security-definer settings, safe `search_path`, default privileges and role membership.
- Reconcile inherited `public` tables with the canonical `identity` / `tenant` fixture model. Do not assume fixture coverage means legacy production tables are protected.
- Run positive and negative row probes as the actual non-owner application principal using at least two Organizations and multiple Branches, including missing context, account-only context, sibling Branch, foreign Organization, cross-user, suspended/ended Membership, INSERT/UPDATE tenant-switch attempts, pool reuse and rollback cases.

**Acceptance:**
- An explicit table-by-table RLS/grant matrix has no unexplained tenant-bearing table without an approved row boundary or an explicitly documented non-tenant exception.
- Negative cases fail closed; positive cases return only authorized rows.
- The app role is not SUPERUSER, BYPASSRLS, table owner, CREATEDB, CREATEROLE or REPLICATION; it cannot CREATE in protected schemas; privileges are allowlisted and no unintended PUBLIC EXECUTE exists.
- The real runtime principal, not postgres/table owner/SET ROLE simulation, is used for application assertions.

**Current status:** `BLOCKED — the existing SQL is a tool, not a current production result; historical DB-02 evidence exposed incomplete RLS coverage in its inspected disposable target.`

### GB-03 — Authoritative session schema and production migration plan

**Responsible:** Database owner + Identity engineering owner; Security approval required  
**Required evidence:**
- Reconcile the canonical session and identity schema used by the application with the existing production schema. Explicitly map User, Membership, Organization, Branch, Session, credential version, selected context, expiry, revocation and rotation fields.
- Produce an additive migration plan with preconditions, data classification, backups, consistency checks, expected locks/downtime, expand/contract ordering, forward recovery, rollback constraints and post-migration verification.
- Produce migration SQL/Alembic revision review, schema-diff output, data preflight, duplicate/orphan checks and a tested downgrade/forward-recovery decision.
- Rehearse against a production-like restored copy with synthetic/anonymized data. Prove both pre-migration and post-migration application behavior.

**Acceptance:** Database owner and Security approve the exact migration hash and rehearsal report; no irreversible downgrade silently deletes sessions, memberships, audit evidence or legal holds.

**Current status:** `BLOCKED — no production identity migration is approved or executed.`

### GB-04 — Secret management and complete logging/APM redaction

**Responsible:** Security owner + Operations owner  
**Required evidence:**
- Identify the approved secret store, ownership, rotation process, access controls and emergency revocation procedure for database credentials, session-signing/verification material and provider secrets.
- Exercise login success/failure, session issue/rotate/revoke, password reset, database errors, transaction errors and dependency failures.
- Inspect PostgreSQL server logs, application logs, reverse-proxy logs, APM/traces, exception reporting, metrics labels and every independently configured SQLAlchemy Engine/pool.
- Prove raw passwords, session cookies, CSRF tokens, secret digests, connection strings and reset tokens never appear in logs/traces. Redact or hash identifiers according to an approved data-minimization policy.

**Acceptance:** attach a redaction test report and actual target log samples with sensitive values removed; Security signs the review.

**Current status:** `BLOCKED — only selected synthetic path tests exist.`

### GB-05 — Authentication abuse and resource limits

**Responsible:** Security owner + Operations owner  
**Required evidence:**
- Production Argon2id cost profile chosen from repeatable load tests on production-equivalent hardware and memory limits.
- Concurrency/memory budget, queue/wait behavior, overload handling and capacity alarms.
- Distributed edge/IP throttling and credential-stuffing controls in addition to per-identifier database throttling.
- Enumeration-resistance and retry policy tests across multiple application instances.
- Retention/cleanup strategy for login throttle records and operational monitoring.

**Acceptance:** measured latency, throughput, memory and saturation thresholds are approved; abuse tests demonstrate controls across more than one app instance.

**Current status:** `BLOCKED — current CI profile is synthetic and is not a production capacity benchmark.`

### GB-06 — Operational retention, backup, restore and incident response

**Responsible:** Operations owner + Security/Privacy authority + Database owner  
**Required evidence:**
- Approved retention durations for identity, sessions, audit, attendance and security events; lawful basis and legal-hold precedence.
- Approved cleanup scheduler identity, minimal grants, job cadence, batch bounds, retry behavior, dry-run/approval model, metrics and alert thresholds.
- Backup encryption, key custody, retention, replica/PITR coverage and proof that legal holds/retention requirements are understood for backups.
- Restore rehearsal with measured RPO/RTO and validation of tenant isolation after restore.
- Runbooks for credential compromise, database compromise, tenant isolation incident, leaked session, failed migration, restore and rollback.
- Incident ownership, escalation, evidence preservation and communications process.

**Acceptance:** signed operational runbooks, successful restore rehearsal and explicitly approved RPO/RTO and retention/legal-hold policy.

**Current status:** `BLOCKED — design proposals exist; approved operational values and rehearsals are absent.`

### GB-07 — Formal review and controlled rollout

**Responsible:** named Security, Database and Operations approvers  
**Required evidence:**
- Security review covering threat model, session lifecycle, CSRF, RLS, privilege escalation, SQL injection boundary, secrets, logs and abuse controls.
- Database review covering schema compatibility, roles, grants, RLS, migrations, rollback/forward recovery, backup and restore.
- Operations review covering secrets, deployment controls, monitoring, alerting, capacity, runbooks, incident response and recovery.
- Each review identifies approver, role, decision (approve/reject/approve-with-conditions), scope, commit/migration hashes, date and residual risks.
- A staged rollout and rollback plan, with tenant isolation verification and explicit go/no-go criteria.

**Acceptance:** all three approvals are recorded against the same release candidate and artifact hashes; no unresolved critical/high finding remains without a formally accepted mitigation.

**Current status:** `BLOCKED — no formal signed approval artifacts are present.`

## 4. Existing preflight script usage

The existing SQL script is deliberately read-only. It must only be run against an explicitly authorized target and with the approved read-only audit role.

Example command for an operator working from the repository root:

```powershell
$env:PGSERVICE = "hudoorak-gateb-approved-readonly"
psql -X -v ON_ERROR_STOP=1 "service=$env:PGSERVICE" -f "scripts/preflight/pg18_security_acl_rls_preflight.sql" 2>&1 | Tee-Object -FilePath ".\gateb-acl-rls-preflight.txt"
Get-FileHash ".\gateb-acl-rls-preflight.txt" -Algorithm SHA256
```

The service name must refer to the explicitly approved target and role. Do not put a password in a command, file, ticket or report. Do not run this command against a live institution database until the written authorization exists. A successful exit code proves that the read-only inventory script ran; it does not itself prove that the returned ACL/RLS configuration is acceptable.

## 5. Approval record

The following fields are intentionally blank until completed by the accountable owners. Do not prefill, simulate, or infer approval.

| Review | Approver identity / role | Decision | Reviewed artifact hashes | Date | Conditions / residual risks |
|---|---|---|---|---|---|
| Security | — | PENDING | — | — | — |
| Database | — | PENDING | — | — | — |
| Operations | — | PENDING | — | — | — |
| Privacy / Legal (retention and legal holds) | — | PENDING | — | — | — |

## 6. Gate B closure decision

Gate B may close only when:

1. GB-01 through GB-06 are supported by complete, current, target-appropriate evidence;
2. GB-07 contains written approvals from the accountable Security, Database and Operations owners;
3. every evidence artifact is tied to a concrete branch/commit/migration/configuration hash and target environment;
4. no unresolved critical/high security issue remains without a formally accepted mitigation;
5. the approved release candidate is retested after any change made during branch synchronization.

Until then:

**Identity Gate B = OPEN / BLOCKED. G1 cannot be closed. Physical ERD, ORM migrations, production deployment, and branch-stack synchronization remain gated by the project roadmap and the required owner approvals.**

## 7. Related source documents

- [HUD-REM-001 implementation readiness](./HUD-REM-001-IMPLEMENTATION-READINESS.md)
- [HUD-REM-001 PTB runtime implementation evidence](./HUD-REM-001-PTB-09-11-20-21-23-IMPLEMENTATION-STATUS.md)
- [HUD-DB-01 input and identity data contract](../database/HUD-DB-01-postgresql-18-input-data-contract-v0.1.md)
- [HUD-DB-02 roles, RLS and runtime boundaries](../database/HUD-DB-02-postgresql-18-roles-rls-and-runtime-boundaries-v0.1.md)
- [PostgreSQL 18 read-only ACL/RLS preflight](../../scripts/preflight/pg18_security_acl_rls_preflight.sql)
- [HUD-BE-04.54 capability cleanup retention design](../backend/identity/HUD-BE-04.54-capability-cleanup-retention-design-v0.1.md)
- [HUD-BE-04.12 audit retention and legal-hold proposal](../backend/identity/HUD-BE-04.12-rg04-global-audit-retention-and-legal-hold-proposal-v0.1.md)
