# HUD-DB-06 — G2 Physical Design Review Report

**Version:** 0.2 — source reconciliation review  
**Reviewed design branch:** `feature/hud-db-g2-physical-erd`  
**Baseline source branch:** `feature/hud-aca-005-integration-and-enrollment-domain`  
**Baseline source commit:** `3bb848a0c509c535acb5d0be52bc732719583b20`  
**Decision:** DESIGN CANDIDATE — INTERNAL DOCUMENT AUDIT PASS; NOT APPROVED  
**Scope:** Repository source inspection and design-document review only. No live database connection.

## 1. Executive result

The first G2 draft had material mismatches with the current source schema. The correction package now aligns existing table names and integer keys, explicitly separates the legacy SQLite attendance script from the canonical MVP attendance model, includes the existing biometric tables, maps the logical UserContact entity, adds effective-dated branch calendar overrides and append-only course-result amendments, and records the source Alembic revision chain.

This removes the original source-compatibility blockers at the **design-document level**. It does not mean G2 is approved: the revised candidate passed an internal static cross-document audit, but still requires independent database/security review and project-owner approval. No current-head CI status checks are reported for this documentation-only PR; the inherited HUD-ACA workflow is scoped to backend/test paths and a different PR base, so no CI pass is claimed. No DDL, ORM model, Alembic revision, data, role, grant, RLS policy, or production configuration was changed.

## 2. Source evidence verified

Files inspected at the baseline source commit:

- `backend/database.py`: SQLAlchemy engine defaults to SQLite `attendance.db`; DATABASE_URL can override; one shared declarative Base and SessionLocal.
- `backend/models/organization.py`: `organizations`, integer PK, unique code, status and timestamps; no timezone column.
- `backend/models/branch.py`: `branches`, integer PK, organization_id FK, unique (organization_id,code).
- `backend/models/student.py`: `students`, integer PK, organization_id and nullable branch_id; current branch FK targets branches.id only; unique (organization_id,student_code).
- `backend/models/biometric_consent.py`: `biometric_consents`, integer PK, student FK, purpose/action/policy/source/recorded_at.
- `docs/academic/HUD-ACA-005-unified-academic-logical-erd.md`: logical identity includes UserContact; the physical candidate maps it to `user_contacts` rather than duplicating contact fields on `users`.
- `backend/biometric_consent.py`: an additional, unregistered BiometricConsent class with differing field lengths/index naming; it is not imported by `backend/models/__init__.py` and is not part of the Alembic metadata.
- `backend/models/face_embedding.py`: `face_embeddings`, integer PK, student and consent FKs, binary embedding, model metadata, active/normalization flags.
- `backend/models/__init__.py`: registers the five ORM models with shared metadata.
- `attendance.py`: creates a SQLite `attendance` table directly with student_name/date/time and UNIQUE(student_name,attendance_date); it is not an ORM model and is not in Alembic revisions.
- `migrations/env.py`: imports backend.models and uses shared Base metadata.
- `migrations/versions/195917a1974c_create_organization_branch_student_.py`: initial organization/branch/student revision.
- `migrations/versions/e24deb8c7079_add_biometric_consent_and_face_.py`: second revision, down_revision 195917a1974c.

The source Alembic graph is a single linear chain with declared source head `e24deb8c7079`. This is not a live database head check. No database catalog or alembic_version table was queried.

The inspected source tree contains no authoritative ORM/Alembic model for approved devices, cameras, institution entry/exit events, daily attendance, or lecture attendance. These are new MVP physical domains in HUD-DB-03 v0.2, not existing tables.

## 3. Findings and correction status

| ID | Original finding | Correction in v0.2 | Status |
|---|---|---|---|
| G2-R01 | UUID proposal conflicted with integer PKs | Existing PKs retained; new tables use integer identity PKs | RESOLVED IN DESIGN |
| G2-R02 | Singular names conflicted with plural source tables | Existing names preserved; all new names plural snake_case | RESOLVED IN DESIGN |
| G2-R03 | Student.branch_id did not enforce same Organization | Composite Branch key/FK plus zero-mismatch preflight and staged replacement specified | RESOLVED IN DESIGN; DATA PREFLIGHT PENDING |
| G2-R04 | Biometric tables missing from catalogue | Existing consent/template tables mapped; same-student composite FK and withdrawal lifecycle specified | RESOLVED IN DESIGN; DATA VALIDATION PENDING |
| G2-R05 | Attendance/device/camera domain ambiguous | Legacy script table classified as noncanonical; new approved-device, event, daily projection and lecture attendance tables specified | RESOLVED IN DESIGN; OWNER/DB REVIEW PENDING |
| G2-R06 | New identity domains had no additive plan | users/employees/memberships/roles/sessions introduced additively; Student.user_id nullable | RESOLVED IN DESIGN |
| G2-R07 | Data dictionary/constraints incomplete | Table catalogues, key rules, indexes, delete/nullability and composite ownership rules expanded | INTERNAL CONSISTENCY CHECK PENDING |
| G2-R08 | Effective periods and schedule concurrency under-specified | Exclusion constraints with btree_gist or proven serialized locks specified | DESIGN SPECIFIED; IMPLEMENTATION TESTS PENDING |
| G2-R09 | RLS too high-level | Table-class policy matrix, trusted transaction-local context, branch semantics and negative tests specified | DESIGN SPECIFIED; GATE B TESTS PENDING |
| G2-R10 | Alembic graph not inspected | Both source revisions and linear dependency chain verified | RESOLVED FOR SOURCE; LIVE DB HEAD PENDING |

## 4. Additional design safeguards identified

1. `face_embeddings(student_id,consent_id)` must not be allowed to pair a student's template with another student's consent. A composite FK to `biometric_consents(student_id,id)` is included.
2. Legacy `attendance` stores names and enforces one row per name/day. It cannot safely become the canonical event ledger or be auto-imported by name.
3. A daily attendance row is a rebuildable projection; immutable attendance_events are the source of truth for multiple entry/exit cycles.
4. Device revocation blocks new automated events but does not erase historical events.
5. Missing Organization timezone is not silently filled with a guessed value; time-sensitive operations remain blocked until a verified IANA zone is configured.
6. Branch NULL is not a wildcard and is not interpreted as access to all branches.
7. G2 design does not claim RLS is deployed, that live production data has been inventoried, or that Gate B is closed.

## 5. Required verification before G2 approval

| Check | Required evidence | Current status |
|---|---|---|
| Document cross-consistency | Same table names, PK types, FKs, indexes, RLS classes and decisions across HUD-DB-03/04/05, including UserContact, calendar overrides, result amendments, lecture session groups and lifecycle constraints | PASS — internal static audit |
| Source compatibility | All existing table/column/constraint facts trace to inspected source files | PASS BY SOURCE REVIEW; recheck on current PR base |
| Branch ownership | Composite unique/FK plan and zero-mismatch preflight query design | DESIGN SPECIFIED; data not inspected |
| Biometric ownership | Same-student consent/template composite FK and withdrawal transaction | DESIGN SPECIFIED; data not inspected |
| Attendance semantics | Multiple entry/exit, immutable events, daily projection, no invented checkout, lecture attendance distinct | DESIGN SPECIFIED |
| Constraint coverage | PK/FK/UNIQUE/CHECK/nullability/delete/index matrix for every table | PASS AT DESIGN-DOCUMENT LEVEL; runtime DDL/tests pending |
| Concurrency | Effective period and reservation conflict mechanisms, including btree_gist dependency/fallback | DESIGN SPECIFIED; tests pending implementation phase |
| RLS | Table classes, branch/organization scope, account-only denial, least privilege | PASS AT DESIGN-DOCUMENT LEVEL; real-role tests remain Gate B |
| Alembic source graph | Two revisions and one source head identified | PASS |
| Live database state | Read-only catalog + alembic_version inventory on authorized target | NOT PERFORMED; not part of this source-only review |
| CI | Current PR head workflow completion and result | NO STATUS CHECKS REPORTED; inherited workflow does not match this docs-only PR path/base |
| Independent review | Database and security review | PENDING |
| Owner approval | Explicit G2 design approval | PENDING |

## 6. Gate separation

| Gate | Status |
|---|---|
| Product/logical decisions (G1/G2 inputs) | BASELINE |
| G2 source schema reconciliation | DESIGN REVISED |
| G2 physical design completeness | PENDING INTERNAL REVIEW |
| G2 independent DB/security review | PENDING |
| G2 project-owner approval | PENDING |
| ORM/Alembic implementation | NOT AUTHORIZED |
| Database migration execution | NOT AUTHORIZED |
| Production Gate B | OPEN / BLOCKED — separate gate |

## 7. Safety and scope record

- No ORM model or Alembic file was created or modified.
- No database connection or live catalog inspection was performed.
- No DDL, extension, role, grant, RLS, schema, or data mutation occurred.
- No legacy attendance row was imported or changed.
- No rebase or merge to `main` occurred.
- PR #46 remains a draft review vehicle; this report does not constitute a PR approval or merge request.

## 8. Review conclusion

The initial incompatibilities have been addressed in the design candidate. G2 is **not yet approved**. The next work is independent Database/Security review and explicit project-owner approval. No database implementation may start before those G2 approvals. Only after actual G2 approval may the database implementation phase begin; production Gate B remains separately blocked until its own evidence and sign-offs are complete.
