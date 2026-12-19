# HUD-DB-03 — Physical Database Design (Physical ERD)

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Version | 0.2 — schema-reconciled design candidate |
| Target | PostgreSQL 18.7 |
| Schema | Existing `public` schema |
| Status | DESIGN CANDIDATE — NOT APPROVED; no DDL/migration authorization |
| Parent | HUD-ACA-005 v1.1, logical ERD v0.2, HUD-DB-04 v0.2, HUD-DB-05 v0.2 |
| Baseline source ref | `feature/hud-aca-005-integration-and-enrollment-domain` @ `3bb848a0c509c535acb5d0be52bc732719583b20` |

> This is a design document only. It does not create or alter tables, ORM models, migrations, database objects, data, roles, grants, RLS policies, or production configuration.

## 1. Design principles and scope

1. Preserve existing `public` schema, existing table names, and existing integer identifiers.
2. Use additive, expand-and-validate changes; no blanket UUID conversion, table renaming, or shadow copies.
3. Keep account identity, student record, employee record, tenant membership, academic enrollment, and attendance as separate concepts.
4. Organization is the tenant boundary; Branch is subordinate to one Organization.
5. Enforce tenant ownership with composite foreign keys in addition to server-side authorization and RLS.
6. Preserve academic, consent, attendance, and audit history. No normal workflow hard-deletes academic results or attendance events.
7. Keep biometric templates in restricted tables separate from academic and attendance records.
8. Use one canonical immutable event stream for institution entry/exit and a separate unique attendance record for each actual lecture session.
9. Design database integrity independently from production Gate B approval. Gate B remains a separate production-readiness gate.
10. No DDL or Alembic revision may be authored until this design is explicitly approved.

## 2. Verified source baseline

The review used repository source at the baseline ref above. It is not a live PostgreSQL catalog inspection.

### 2.1 Existing SQLAlchemy tables

| Existing table | PK | Current columns / constraints | Current disposition |
|---|---|---|---|
| `organizations` | `id integer` | `name varchar(200)`, `code varchar(50)` unique, `status`, `created_at`, `updated_at`; status CHECK | Preserve table, PK, code and status. Add explicit timezone through a staged nullable/backfill/validate sequence. |
| `branches` | `id integer` | `organization_id integer FK -> organizations.id`, name, code, status, timestamps; unique (organization_id, code); status CHECK | Preserve. Add unique (organization_id,id) for composite ownership references. |
| `students` | `id integer` | organization_id FK; nullable branch_id FK -> branches.id; student_code; full_name; status; timestamps; unique (organization_id,student_code); status CHECK; index (organization_id,status) | Preserve. Replace the branch-only FK with an organization-aware composite FK after mismatch preflight. Add nullable user_id later. |
| `biometric_consents` | `id integer` | student_id FK -> students.id; purpose, action, policy_version, source, recorded_at; action CHECK; index (student_id,purpose,recorded_at) | Preserve append-only consent history. Add unique (student_id,id) to support a composite child FK. |
| `face_embeddings` | `id integer` | student_id FK -> students.id; consent_id FK -> biometric_consents.id; model metadata, embedding_data bytes, dimension, dtype, is_normalized, is_active, created_at; dimension CHECK; index (student_id,is_active) | Preserve table and integer IDs. Add a composite FK so the referenced consent must belong to the same student. Restrict access. |

All five existing ORM models use integer primary keys and plural table names. `backend/models/__init__.py` registers these models with the shared SQLAlchemy Base. `backend/database.py` defaults to SQLite `attendance.db`, with `DATABASE_URL` override.

### 2.2 Legacy attendance script — not a managed ORM schema

Root `attendance.py` creates a SQLite table at runtime using `CREATE TABLE IF NOT EXISTS attendance`:

| Column | Type / rule |
|---|---|
| id | INTEGER PRIMARY KEY AUTOINCREMENT |
| student_name | TEXT NOT NULL |
| attendance_date | TEXT NOT NULL |
| attendance_time | TEXT NOT NULL |
| uniqueness | UNIQUE(student_name, attendance_date) |

This table is not represented by a SQLAlchemy model or by either current Alembic revision. It stores a name rather than a stable student FK, and its one-row-per-name-per-day uniqueness cannot represent multiple entry/exit cycles, lecture attendance, device provenance, or the MVP daily log. It is therefore **legacy prototype data, not the canonical target attendance schema**.

No automatic name-based import is permitted. If legacy rows are ever migrated, they must be staged, matched only through an independently verified student identity, and leave ambiguous/unmatched rows quarantined for explicit review. That data migration is outside G2 design and requires its own approved preflight.

### 2.3 Device and camera inventory

The inspected source tree contains no authoritative SQLAlchemy device, camera, gate, or lecture-attendance model and no corresponding Alembic revision. The design below therefore introduces a new approved-device domain. It does not claim those tables already exist. A camera is represented as a device kind/location configuration; a second parallel camera table is not introduced in MVP. The repository has camera test scripts, but these are not persistence models.

### 2.4 Duplicate biometric model source

The tree also contains `backend/biometric_consent.py`, a second `BiometricConsent` class definition. It is not imported by `backend/models/__init__.py` and therefore is not part of the registered Alembic metadata. Its field lengths and index name differ from the registered `backend/models/biometric_consent.py` model. The latter is the authoritative current ORM model for this design baseline. Before ORM implementation, remove or clearly deprecate the unregistered duplicate in a separately reviewed code change; do not register both classes or let them drift.

### 2.4 Alembic graph observed in source

The repository contains two revision files forming one linear chain:

| Revision | Down revision | Scope |
|---|---|---|
| `195917a1974c` | none | organizations, branches, students |
| `e24deb8c7079` | `195917a1974c` | biometric_consents, face_embeddings |

The source graph has one declared head: `e24deb8c7079`. This is a source-file graph observation, not proof of the revision recorded in any current database. No live DB version table was queried. `migrations/env.py` imports `backend.models`, uses the shared Base metadata, and supports SQLite batch mode. PostgreSQL 18.7 is the target runtime; SQLite is for isolated tests only.

## 3. Physical conventions

| Concern | MVP design |
|---|---|
| Primary keys | `integer GENERATED BY DEFAULT AS IDENTITY` for new tables; preserve existing integer PKs. No UUID migration. |
| Existing table names | Preserve plural names exactly. All new table names are plural snake_case. |
| Schema | `public`; no tenant-schema move. |
| Time instants | `timestamptz`; academic/calendar dates use `date`; local recurring wall-clock time uses `time` plus an explicit Organization timezone. |
| Timezone | Add `organizations.timezone` as nullable during expansion; time-sensitive operations are blocked until configured. Backfill only from a verified institutional setting; do not silently guess for unknown organizations. |
| Status | `text` plus named CHECK constraints for MVP lifecycle values; avoid PostgreSQL ENUM during early lifecycle changes. |
| Tenant FKs | Composite `(organization_id,parent_id)` references to parent `UNIQUE(organization_id,id)` keys. |
| Branch scope | A nullable branch means “no home/work branch” only where explicitly allowed. It never means “all branches.” |
| Deletes | RESTRICT for historical/tenant parent records; lifecycle deactivation instead of hard deletion. Join-row cascades are permitted only where the join row has no independent history. |
| Audit | UTC instants, verified actor, correlation ID, minimal redacted metadata. |
| JSONB | Only bounded, versioned snapshots or minimal outbox payloads; normalized columns remain authoritative. |
| Credentials | Hashes/digests only. Never store raw passwords, bearer secrets, OTPs, or provider credentials. |

## 4. Target physical model

### 4.1 Existing tables — additive changes only

| Table | Required additions / constraints |
|---|---|
| `organizations` | Add nullable `timezone varchar(80)`; require a valid IANA identifier at application boundary. After every existing row is verified/backfilled, a later validation step may make it NOT NULL. Add `UNIQUE(id)` is already implied by PK; composite key is not required for Organization itself. |
| `branches` | Add `UNIQUE(organization_id,id)` named `uq_branches_org_id_id`. Preserve `UNIQUE(organization_id,code)`. |
| `students` | Add `UNIQUE(organization_id,id)`; add nullable `user_id integer FK -> users.id ON DELETE RESTRICT` after users exists; replace the old branch-only FK with `(organization_id,branch_id) -> branches(organization_id,id)` after data preflight. Branch mismatch must be zero before validation. |
| `biometric_consents` | Add `UNIQUE(student_id,id)` named `uq_biometric_consents_student_id_id`. Existing action history remains append-only. |
| `face_embeddings` | Add composite FK `(student_id,consent_id) -> biometric_consents(student_id,id)` with RESTRICT; retain the existing direct student FK if required for efficient ownership checks. No cross-student consent/template pairing is allowed. |

**Student/Branch mismatch rule:** before adding the composite FK, preflight every non-null students.branch_id by joining branches and comparing organization_id. Any mismatch blocks the migration; no automatic reassignment is permitted. The existing FK's SET NULL behavior must be reconciled in the approved migration script. The target uses RESTRICT plus explicit audited reassignment/deactivation, so a referenced branch cannot silently disappear.

### 4.2 Identity and access tables — new

All PKs below are integer identity columns. Tenant-owned tables carry organization_id and use same-organization composite FKs.

| Table | Required columns and integrity |
|---|---|
| `users` | id PK; password_hash NULL only for explicitly supported federated/account states; account_state NOT NULL; created_at/updated_at. No email or phone values are duplicated on this row; contacts are stored in user_contacts. Application requires at least one verified active login contact before password login. |
| `user_contacts` | id PK; user_id FK -> users.id; contact_type (email/phone); value_normalized; verified_at NULL; is_primary; contact_state; created_at. Partial UNIQUE(contact_type,value_normalized) for active contacts; partial UNIQUE(user_id,contact_type) where is_primary and active; lookup index (user_id,contact_type,contact_state). No plaintext OTP. |
| `employees` | id PK; organization_id FK; nullable branch_id; nullable user_id; employee_number; employment_state; hired_at NULL; timestamps. UNIQUE(organization_id,employee_number), UNIQUE(organization_id,id), composite branch FK, FK user_id -> users.id RESTRICT. A person may have both a Student and Employee record. |
| `memberships` | id PK; user_id; organization_id; nullable branch_id; scope_type; membership_state; started_at; ended_at NULL; created_at. CHECK organization scope iff branch_id IS NULL and branch scope iff branch_id IS NOT NULL; CHECK ended_at > started_at when ended. Composite branch ownership FK. Reactivation creates a new membership row; ended rows are retained. |
| `role_assignments` | id PK; organization_id; membership_id; role_code; assigned_by_user_id NULL; valid_from; valid_until NULL; revoked_at NULL. Composite FK to membership in same organization; time-window CHECK; role allowlist is controlled by application/reference data. |
| `permissions` | code PK (text); description; controlled catalogue, read-only to runtime app role. |
| `role_permissions` | role_code + permission_code composite PK; permission_code FK; controlled deployment catalogue. |
| `identity_sessions` | id PK; user_id; membership_id NULL; context_type; secret_digest unique; csrf_digest NULL; created_at; expires_at; rotated_at NULL; revoked_at NULL; revocation_reason NULL. CHECK account_only => membership_id NULL; tenant_membership => membership_id NOT NULL. Composite FK ensures membership belongs to same user. Store only digests; session issuance requires verified credentials. |

**Cardinality:** at most one active Student record and one active Employee record per (organization_id,user_id); Student and Employee are independent, so one User can hold both. Partial unique indexes apply only where user_id IS NOT NULL and the respective record is active. No automatic linkage by name or contact similarity. Student.user_id is nullable for preloaded/unclaimed student records.

### 4.3 Academic structure and enrollment tables — new

| Table | Required columns and integrity |
|---|---|
| `academic_years` | id; organization_id; code; starts_on; ends_on; state; timestamps. UNIQUE(organization_id,code); starts_on < ends_on; UNIQUE(organization_id,id). |
| `academic_terms` | id; organization_id; academic_year_id; code; starts_on; ends_on; state. Composite FK to academic_years; UNIQUE(academic_year_id,code); dates contained within parent year (transactional service validation plus tests). |
| `branch_calendar_overrides` | id; organization_id; branch_id; timezone_override NULL; calendar_policy_override JSONB NULL (versioned); effective_from; effective_until NULL; created_at. Composite same-organization Branch FK; at least one override value required; effective_until > effective_from; no overlapping effective periods per branch. Organization policy controls whether overrides are permitted. |
| `specializations` | id; organization_id; code; name; state. UNIQUE(organization_id,code), UNIQUE(organization_id,id). |
| `study_levels` | id; organization_id; code; name; sort_order >= 0; state. UNIQUE(organization_id,code), UNIQUE(organization_id,id). |
| `academic_groups` | id; organization_id; study_level_id; specialization_id; cohort_code; group_code; state. Composite FKs to same-organization level and specialization; unique (organization_id,study_level_id,specialization_id,cohort_code,group_code). No academic_term_id. |
| `student_term_enrollments` | id; organization_id; student_id; academic_term_id; academic_group_id; effective_from; effective_until NULL; enrollment_state; recorded_at. Composite FKs enforce same organization; CHECK effective_until > effective_from; no overlapping effective periods per student/term; retain prior group placements; UNIQUE(organization_id,id) and UNIQUE(organization_id,student_id,id). |
| `academic_year_freezes` | id; organization_id; student_id; academic_year_id; requested_at; effective_at; resumed_at NULL; state; prior_context_snapshot JSONB versioned. Freeze applies to full academic year; one open freeze per student/year; UNIQUE(organization_id,id). |
| `academic_freeze_events` | id; organization_id; freeze_id; event_type; actor_user_id FK -> users.id; occurred_at; context JSONB bounded/versioned. Composite same-organization FK to academic_year_freezes and actor FK; append-only. |

Enrollment non-overlap is enforced with a PostgreSQL exclusion constraint using `btree_gist` over student_id, academic_term_id and a half-open daterange. The migration preflight must verify extension availability and permissions. If extension installation is not authorized/available, use a documented serialized transaction locking strategy and prove it with concurrent tests; do not silently downgrade to a race-prone SELECT check.

### 4.4 Course, result, and progression tables — new

| Table | Required columns and integrity |
|---|---|
| `courses` | id; organization_id; code; name; credit_units NULL; state. UNIQUE(organization_id,code), UNIQUE(organization_id,id). |
| `course_offerings` | id; organization_id; course_id; academic_term_id; study_level_id; offering_code; state. Composite FKs enforce same organization; UNIQUE(academic_term_id,offering_code), UNIQUE(organization_id,id). |
| `course_offering_groups` | organization_id; course_offering_id; academic_group_id; composite PK; same-organization composite FKs. |
| `academic_teaching_assignments` | id; organization_id; course_offering_id; employee_id; valid_from; valid_until NULL; assignment_type. Composite FKs; at most one current primary assignment per offering. |
| `student_course_enrollments` | id; organization_id; student_id; course_offering_id; enrollment_state; enrolled_at; withdrawn_at NULL; withdrawal_reason NULL. Same-organization FKs; withdrawal is not academic-year freeze; one current enrollment per student/offering; UNIQUE(organization_id,id). |
| `student_course_attempts` | id; organization_id; student_course_enrollment_id; attempt_number > 0; attempted_at; attempt_state. UNIQUE(student_course_enrollment_id,attempt_number), UNIQUE(organization_id,id); append-only. |
| `course_results` | id; organization_id; attempt_id UNIQUE; score NULL; grade_code NULL; result_state; approved_by_employee_id NULL; approved_at NULL. One immutable initial result per attempt; UNIQUE(organization_id,id). |
| `course_result_amendments` | id; organization_id; course_result_id; previous_score NULL; new_score NULL; previous_grade_code NULL; new_grade_code NULL; reason; changed_by_user_id; changed_at; approval reference. Same-organization result FK; append-only; correction never overwrites the original result or prior amendment. |
| `student_progression_decisions` | id; organization_id; student_id; academic_year_id; from_level_id NULL; to_level_id NULL; decision_code; decided_by_user_id; decided_at; reason NULL. Append-only. |
| `course_registration_eligibilities` | id; organization_id; student_id; academic_term_id; target_level_id; eligibility_state; evaluated_at; rule_version. Versioned evaluation; outstanding-course list is initially a view/query projection, not a duplicate authoritative table. |

### 4.5 Rooms, timetable, lecture sessions, and lecture attendance — new

| Table | Required columns and integrity |
|---|---|
| `rooms` | id; organization_id; branch_id; room_code; name; capacity > 0; room_state. Composite branch FK; UNIQUE(branch_id,room_code); UNIQUE(organization_id,id) and UNIQUE(organization_id,branch_id,id) for same-branch child references. |
| `schedule_plans` | id; organization_id; branch_id; academic_term_id; plan_state; prepared_by_user_id; approved_by_user_id NULL; timestamps. Composite ownership FKs; UNIQUE(organization_id,id) and UNIQUE(organization_id,branch_id,id); preparer and approver must differ for approval. |
| `schedule_slots` | id; organization_id; branch_id; schedule_plan_id; weekday 1..7; starts_at; ends_at; valid_from; valid_until; slot_state. Composite FK (organization_id,branch_id,schedule_plan_id) to schedule_plans; UNIQUE(organization_id,id) and UNIQUE(organization_id,branch_id,id); CHECK starts_at < ends_at and valid_until >= valid_from. Template only; actual conflict checks occur against dated sessions/reservations. |
| `slot_course_offerings` | organization_id; schedule_slot_id; course_offering_id; composite PK; same-organization FKs. |
| `slot_groups` | organization_id; schedule_slot_id; academic_group_id; composite PK; same-organization FKs. |
| `slot_doctors` | schedule_slot_id PK; organization_id; branch_id; employee_id; one responsible doctor per scheduled slot in MVP; composite same-branch FK to schedule_slots and same-organization FK to employees. |
| `slot_rooms` | schedule_slot_id PK; organization_id; branch_id; room_id; one room per scheduled slot in MVP; composite same-branch FKs to schedule_slots and rooms. |
| `lecture_sessions` | id; organization_id; branch_id; schedule_slot_id NULL; doctor_id; room_id; starts_at; ends_at; session_state; replacement_for_session_id NULL; created_at/updated_at. CHECK ends_at > starts_at; composite FKs to Branch and Employee (same organization), same-branch composite FK to Room, optional same-branch composite FK to ScheduleSlot; UNIQUE(organization_id,id) and UNIQUE(organization_id,branch_id,id). Doctor and room are snapshotted on the actual occurrence so approved substitutions do not rewrite the historical slot. One actual occurrence, not one row per linked course. |
| `lecture_session_offerings` | organization_id; lecture_session_id; course_offering_id; composite PK; same-organization FKs; linked offerings must share StudyLevel, validated transactionally. |
| `lecture_session_groups` | organization_id; lecture_session_id; academic_group_id; composite PK; same-organization FKs. Captures the exact groups eligible for this actual occurrence, independently of the recurring slot. |
| `lecture_attendances` | id; organization_id; branch_id; lecture_session_id; student_id; student_term_enrollment_id; attendance_state; recorded_at; source_device_id NULL; audit_event_id NULL. UNIQUE(lecture_session_id,student_id); composite FK (organization_id,branch_id,lecture_session_id) to the actual session; composite FK (organization_id,student_id,student_term_enrollment_id) to the applicable term enrollment; optional composite FK (organization_id,branch_id,source_device_id) to the approved device. Enrollment must be effective at the session time and its AcademicGroup must be linked through lecture_session_groups, validated transactionally. One attendance row regardless of number of linked offerings. Lecture attendance has no checkout event. |
| `room_reservations` | id; organization_id; branch_id; room_id; lecture_session_id; starts_at; ends_at; reservation_state. Composite same-branch FK (organization_id,branch_id,room_id) to rooms and same-branch session FK; active overlapping reservations prohibited. |
| `doctor_reservations` | id; organization_id; employee_id; lecture_session_id; starts_at; ends_at; reservation_state. Active overlap prohibited. |
| `group_reservations` | id; organization_id; academic_group_id; lecture_session_id; starts_at; ends_at; reservation_state. Active overlap prohibited. |
| `schedule_changes` | id; organization_id; lecture_session_id; change_type; reason; changed_by_user_id; changed_at; replacement_session_id NULL. Append-only; previous attendance remains attached to the original occurrence. |

For dated occurrences, room/doctor/group reservations use half-open `tstzrange` exclusion constraints with `btree_gist` (or a proven serialized resource-row lock strategy). Student overlap is checked against active student/course/group enrollment inside the same publish transaction, locking the affected student/group rows in stable ID order. A preflight SELECT without serialization is not sufficient.

### 4.6 Approved devices and institution entry/exit attendance — new

| Table | Required columns and integrity |
|---|---|
| `attendance_devices` | id; organization_id; branch_id; device_code; device_kind (camera/mobile/tablet/terminal); attendance_point_type (institution_entry/institution_exit/lecture_room); device_state; approved_at NULL; approved_by_user_id NULL; revoked_at NULL; last_seen_at NULL; timestamps. UNIQUE(organization_id,device_code); UNIQUE(organization_id,branch_id,id); composite branch FK. Only active approved devices may originate automated attendance. Camera is a device_kind, not a parallel camera table. |
| `attendance_events` | id; organization_id; branch_id; student_id; device_id NULL for audited manual fallback; attendance_point_type (institution_entry/institution_exit); event_type (entry/exit); occurred_at; received_at; source (approved_device/manual); verification_state; idempotency_key NOT NULL; recorded_by_user_id NULL; reason NULL. Same-organization composite FKs, including (organization_id,branch_id,device_id) to the approved device; UNIQUE(organization_id,source,idempotency_key); UNIQUE(organization_id,id); immutable event record. Device events require an active approved device whose branch and attendance_point_type match the event; this cross-row lifecycle check is performed transactionally with a device-row lock. Manual events require actor and reason. |
| `daily_attendance` | id; organization_id; student_id; attendance_date; first_entry_at NULL; last_exit_at NULL; current_presence_state; event_count; updated_at. UNIQUE(organization_id,student_id,attendance_date). This is a rebuildable transactionally maintained projection of attendance_events, not the source of truth. |
| `attendance_event_reviews` | id; organization_id; attendance_event_id; review_action; reviewer_user_id; reason; reviewed_at. Append-only audit for correction/exception handling; original event is not rewritten. |

Entry/exit policy: allow multiple entry and exit events in one institution day; retain every accepted event. Require a non-null idempotency key for both device and manual sources, unique within organization + source. The daily projection derives current presence from the ordered event stream. If no valid exit exists, state is “entry without recorded exit”; never invent an exit timestamp. A manual fallback must record actor, time, reason, and source. Device revocation prevents new automated events but does not erase history.

### 4.7 Biometric data — existing restricted tables

| Table | Physical rule |
|---|---|
| `biometric_consents` | Existing table and integer PK retained. Every grant/withdrawal/expiry is a separate append-only row. Purpose and policy version are mandatory. Unique (student_id,id) supports same-student composite FK. |
| `face_embeddings` | Existing table and integer PK retained. Every template must reference a consent belonging to the same student. Restrict SELECT/INSERT/UPDATE/DELETE to a narrowly authorized biometric service role. |
 
Withdrawal is one transaction: lock the student/purpose consent scope; insert the withdrawal event; immediately DELETE every face template row associated with that student/purpose (including rows previously marked inactive); commit; preserve only the minimal consent audit. Do not merely set is_active=false. A template may be inserted only after verifying a current grant for the same student and purpose. Consent-to-template lifecycle is enforced by the service transaction and negative tests; RLS and FK integrity do not alone prove a current grant.

### 4.8 Audit and notifications — new

| Table | Required columns and integrity |
|---|---|
| `audit_events` | id; organization_id NULL for platform-only events; branch_id NULL; actor_user_id NULL for system events; action_code; resource_type; resource_id; occurred_at; correlation_id; metadata JSONB minimal/versioned. Append-only; secrets and biometric payloads forbidden. |
| `notification_outbox` | id; organization_id; branch_id NULL; recipient_user_id NULL; channel (email/whatsapp); template_code; payload JSONB minimal; idempotency_key unique; UNIQUE(organization_id,id); delivery_state; attempt_count >= 0; next_attempt_at NULL; provider_message_id NULL; timestamps. Inserted in same transaction as domain action. |
| `notification_delivery_attempts` | id; outbox_id; attempted_at; result_code; provider_message_id NULL; safe_error_code NULL. Append-only; provider secrets and raw sensitive errors forbidden. |

Provider failure never rolls back attendance or academic domain transactions. Provider adapters run asynchronously and use bounded retries, idempotency, redaction, and dead-letter handling.

### 4.9 Explicit lifecycle CHECK rules

The following value sets are part of the MVP physical contract and must be implemented as named CHECK constraints (or a controlled reference table where a future extension is explicitly approved):

| Table / column | Allowed values or condition |
|---|---|
| memberships.membership_state | pending, active, suspended, ended; ended_at is NULL for pending/active/suspended and NOT NULL for ended |
| memberships.scope_type | organization, branch; organization scope iff branch_id IS NULL; branch scope iff branch_id IS NOT NULL |
| users.account_state | pending_verification, active, suspended, disabled |
| user_contacts.contact_type | email, phone |
| user_contacts.contact_state | active, retired |
| identity_sessions.context_type | account_only, tenant_membership; expires_at > created_at |
| biometric_consents.action | granted, withdrawn, expired (existing CHECK retained) |
| attendance_devices.device_kind | camera, mobile, tablet, terminal |
| attendance_devices.attendance_point_type | institution_entry, institution_exit, lecture_room |
| attendance_devices.device_state | pending, approved, suspended, revoked; approved requires approved_at and approved_by_user_id; revoked requires revoked_at |
| attendance_events.event_type | entry, exit |
| attendance_events.source | approved_device, manual; approved_device requires device_id; manual requires device_id NULL, recorded_by_user_id and reason NOT NULL |
| attendance_events.event semantics | entry must pair with institution_entry; exit must pair with institution_exit |
| attendance_events.attendance_point_type | institution_entry, institution_exit; entry/exit event must match the configured gate point semantics |
| attendance_events.verification_state | accepted, rejected, review_required |
| daily_attendance.current_presence_state | no_event, inside, outside, entry_without_exit |
| lecture_attendances.attendance_state | present, late, absent, excused |
| notification_outbox.channel | email, whatsapp |
| notification_outbox.delivery_state | pending, retry, delivered, dead_letter, cancelled |

All enumerated values are case-sensitive. Unknown values are rejected; adding a new state requires a versioned decision and tests. Existing status CHECK values on organizations, branches, and students are preserved unchanged.

## 5. Composite keys and referential integrity matrix

Every tenant-owned parent referenced across tenant scope exposes `UNIQUE(organization_id,id)`. At minimum, the following alternate keys are required in addition to each table's primary key:

| Parent | Required alternate key |
|---|---|
| branches | (organization_id,id) |
| students, employees | (organization_id,id) |
| memberships | (organization_id,id), plus (user_id,id) for session ownership |
| academic_years, academic_terms | (organization_id,id) |
| specializations, study_levels, academic_groups | (organization_id,id) |
| student_term_enrollments | (organization_id,id) and (organization_id,student_id,id) |\n| academic_year_freezes | (organization_id,id) |
| courses, course_offerings | (organization_id,id) |
| student_course_enrollments, student_course_attempts, course_results | (organization_id,id) |
| rooms, lecture_sessions | (organization_id,id) and (organization_id,branch_id,id) |
| schedule_plans, schedule_slots | (organization_id,id) and (organization_id,branch_id,id) |
| attendance_devices | (organization_id,branch_id,id) |
| attendance_events, notification_outbox | (organization_id,id) |
| biometric_consents | (student_id,id) |

Pure association tables use composite primary keys rather than surrogate IDs: `role_permissions(role_code,permission_code)`, `course_offering_groups(organization_id,course_offering_id,academic_group_id)`, `slot_course_offerings(organization_id,schedule_slot_id,course_offering_id)`, `slot_groups(organization_id,schedule_slot_id,academic_group_id)`, `lecture_session_offerings(organization_id,lecture_session_id,course_offering_id)`, and `lecture_session_groups(organization_id,lecture_session_id,academic_group_id)`.

All foreign keys in the MVP target use `ON DELETE RESTRICT`; no business-history table uses cascading delete. This includes actor/reviewer references, membership/session ownership, outbox delivery attempts, and association rows. Parent rows are deactivated/ended rather than deleted. Optional Branch links use a composite FK; branch deletion is not a normal lifecycle operation. Historical academic, attendance, consent, audit, and delivery-attempt rows are not cascaded away.

## 6. Required indexes and uniqueness

| Access / integrity path | Index |
|---|---|
| Organization codes | UNIQUE organizations(code) — existing |
| Branch code within organization | UNIQUE branches(organization_id,code) — existing |
| Composite branch parent | UNIQUE branches(organization_id,id) — additive |
| Student code within organization | UNIQUE students(organization_id,student_code) — existing |
| Student status listing | students(organization_id,status) — existing |
| Student branch ownership | FK index students(organization_id,branch_id) |
| User login | Partial unique user_contacts(contact_type,value_normalized) WHERE contact_state='active'; partial unique primary contact per user/type; verified-contact lookup |
| One active Student/Employee per user/org | Partial unique (organization_id,user_id) WHERE user_id IS NOT NULL AND active |
| Membership scope lookup | (user_id,organization_id,membership_state); partial unique active exact scope |
| Session validation | UNIQUE(secret_digest); (user_id,expires_at); (membership_id,revoked_at) |
| Biometric consent history | (student_id,purpose,recorded_at DESC) — existing equivalent |
| Active face templates | (student_id,is_active) — existing |
| Academic code catalogues | UNIQUE(organization_id,code) on year, level, specialization, course |
| Student term history | (organization_id,student_id,academic_term_id,effective_from DESC); exclusion for overlapping periods |
| Course attempts | UNIQUE(student_course_enrollment_id,attempt_number) |
| Lecture attendance | UNIQUE(lecture_session_id,student_id); (student_id,recorded_at DESC); FK to effective StudentTermEnrollment and session group context |
| Approved device lookup | UNIQUE(organization_id,device_code); UNIQUE(organization_id,branch_id,id); (organization_id,branch_id,device_state) |
| Entry/exit timeline | (organization_id,student_id,occurred_at); unique idempotency key |
| Daily projection | UNIQUE(organization_id,student_id,attendance_date) |
| Reservations | GiST exclusion indexes on resource ID + half-open tstzrange |
| Outbox worker | partial (delivery_state,next_attempt_at) for pending/retry; UNIQUE(idempotency_key) |
| Branch calendar override | (organization_id,branch_id,effective_from DESC); exclusion for overlapping effective periods per branch |
| Result amendments | (organization_id,course_result_id,changed_at DESC) |
| Audit | (organization_id,occurred_at DESC); (actor_user_id,occurred_at DESC); (correlation_id) |

Do not add speculative indexes without query plans and measured write/storage cost.

## 7. Concurrency and transactional invariants

1. Identity session issue/rotate/revoke is atomic; secret rotation invalidates the previous digest.
2. Membership activation/end locks the User row and checks overlapping exact-scope periods before commit. Reactivation creates a new row. Enforce one active organization-scope membership with a partial unique index on (user_id,organization_id) where scope_type='organization' and membership_state='active', and one active branch-scope membership per branch with a partial unique index on (user_id,organization_id,branch_id) where scope_type='branch' and membership_state='active'; separate indexes avoid NULL-distinctness gaps.
3. Student term transfer closes the prior period and opens the next period in one transaction; exclusion constraint is the final overlap boundary.
4. Freeze/resume locks student + academic year; writes state and append-only event atomically.
5. Attempt-number allocation serializes on course enrollment; no duplicate attempt number.
6. Schedule publication revalidates room, doctor, group, and student conflicts inside the transaction; use exclusion constraints or deterministic row locks.
7. A shared lecture has one LectureSession with exactly one responsible doctor and one room on the actual occurrence, and one unique lecture attendance row per student/session.
8. Entry/exit event idempotency is enforced by unique source key; event ordering is by occurred_at plus stable event ID, not arrival order.
9. Daily attendance projection is updated in the same transaction as accepted attendance event or rebuilt from immutable events.
10. Outbox intent is inserted in the same transaction as the originating domain action.

## 8. RLS and role-policy design matrix

RLS is part of the physical design, but this document does not claim it is deployed or production-ready.

### 8.1 Context contract

The API resolves verified credentials, User, exactly one active Membership, and permitted organization/branch scope before setting transaction-local context. Context is set with transaction-local settings only (for example, `SET LOCAL` / `set_config(..., true)`) and cleared automatically at transaction end. Missing, malformed, or account-only tenant context returns no tenant rows. Never trust caller-supplied user_id, organization_id, branch_id, membership_id, or role names.

### 8.2 Table classes and policy matrix

| Table class | Tables | Runtime policy |
|---|---|---|
| Global identity | users, user_contacts, identity_sessions | User may read/update only own permitted account fields, own verified contacts, and own sessions. No tenant-row access from account-only context. Password/session secret fields are never returned by ordinary read paths. |
| Tenant identity | students, employees, memberships, role_assignments | organization_id must equal trusted context. Branch-scoped memberships are restricted to their exact branch; organization-scoped memberships require explicit permission. A Student with NULL branch is not implicitly visible to every branch. |
| Controlled catalogue | permissions, role_permissions | Runtime app role read-only; writes through controlled deployment/admin workflow only. |
| Academic tenant data | academic_years, academic_terms, branch_calendar_overrides, specializations, study_levels, academic_groups, student_term_enrollments, academic_year_freezes, academic_freeze_events, courses, course_offerings, course_offering_groups, academic_teaching_assignments, student_course_enrollments, student_course_attempts, course_results, course_result_amendments, student_progression_decisions, course_registration_eligibilities | Organization policy on every table; branch scope further limited through validated relationship joins and server authorization. |
| Facilities/schedule | rooms, schedule_plans, schedule_slots, slot_course_offerings, slot_groups, slot_doctors, slot_rooms, lecture_sessions, lecture_session_offerings, lecture_session_groups, room_reservations, doctor_reservations, group_reservations, schedule_changes | Organization and branch scope; no cross-branch access unless explicit organization-level permission. |
| Attendance | attendance_devices, attendance_events, daily_attendance, attendance_event_reviews, lecture_attendances | Organization and branch scope; devices readable only to authorized device/attendance operations; biometric service cannot broaden ordinary attendance reads. |
| Biometric restricted | biometric_consents, face_embeddings | Separate least-privilege biometric service role; student/organization ownership enforced; no broad dashboard or reporting access to embedding_data. |
| Audit | audit_events | Tenant-scoped read; append-only insert by authorized service; runtime role cannot UPDATE/DELETE. |
| Notifications | notification_outbox, notification_delivery_attempts | Tenant-scoped intent visibility; worker role can claim/update delivery state only; provider secrets outside these tables. |

### 8.3 Mandatory negative tests

- No verified User context => deny.
- Account-only session => zero tenant rows and no tenant writes.
- User A cannot read/write User B session or membership.
- Organization A cannot read/write Organization B rows.
- Branch A cannot read/write Branch B rows.
- Student branch NULL is not a wildcard.
- Forged request tenant IDs do not alter transaction context.
- Reused pooled connection does not retain previous tenant context.
- Runtime app role is not table owner, superuser, or BYPASSRLS.
- Biometric/face template access is denied to ordinary application roles.
- Runtime role cannot update/delete audit history.

Production Gate B still requires current-head integration CI, actual least-privilege PostgreSQL/PgBouncer tests, production ACL/RLS inventory, deployment/backup/restore evidence, monitoring, and Security/Database/Operations sign-off.

## 9. Migration sequencing — design only

No revision is created in G2. Once this design is approved, implementation must be planned as a separate authorized phase:

1. **Inventory/preflight:** verify actual target engine, Alembic current heads, row counts, constraints, indexes, FK violations, student/branch mismatches, duplicate normalized contacts/codes, biometric consent/template consistency, and legacy attendance rows. Read-only first.
2. **Expand:** add new identity tables and nullable Student.user_id; add organization timezone nullable; add composite unique keys and new indexes without dropping existing constraints.
3. **Backfill:** only from verified source mappings. Never match users/students by name similarity. Quarantine ambiguous data. No legacy attendance import by name alone.
4. **Validate:** verify counts, orphan queries, same-organization FKs, consent/template ownership, timezone completeness, and uniqueness before enforcing constraints.
5. **Constrain:** add/validate composite FKs and CHECK/UNIQUE/exclusion constraints; reconcile old Student.branch_id FK only after zero mismatch evidence.
6. **Switch:** application reads/writes move to the new canonical domains in a controlled release; dual-write only if explicitly designed and tested.
7. **Contract:** remove obsolete compatibility structures only in a later separately approved step after rollback window and restore rehearsal.

Every migration must have explicit upgrade/downgrade behavior, backup/restore rehearsal, SQLite isolated-test compatibility review, PostgreSQL 18.7 staging rehearsal, and data-preservation checks. A downgrade must not silently delete newly written business data; where reversal is lossy, use forward-fix/restore rather than claiming a safe downgrade.

## 10. Explicit non-goals and safety boundaries

- No ORM model changes or Alembic revisions in G2.
- No database connection or live catalog query in this review.
- No DDL, extension installation, role, grant, schema, or RLS mutation.
- No data backfill, import, or destructive operation.
- No merge/rebase to `main`.
- No production Gate B approval.
- No implementation of new identity, academic, attendance, device, or notification tables until G2 design approval.

## 11. G2 design acceptance checklist

- [x] Source table names and integer PKs identified.
- [x] Legacy attendance script separated from canonical attendance design.
- [x] Device/camera source inventory explicitly recorded as absent from current ORM/Alembic baseline.
- [x] Alembic source revision chain identified; live DB head not inferred.
- [x] Existing biometric tables mapped and same-student consent FK gap addressed in target.
- [x] Existing Student/Branch tenant mismatch preflight specified.
- [x] New identity, academic, timetable, attendance, device, audit, and outbox domains mapped.
- [x] New-table PK strategy aligned to existing integer IDs.
- [x] Composite FK, uniqueness, CHECK, delete, and nullability rules specified at design level.
- [x] Effective-period and schedule concurrency enforcement specified.
- [x] RLS table classes, trusted context, and negative tests specified.
- [x] Expand/backfill/validate/constrain/switch/contract sequence documented.
- [ ] Independent database/security review and project-owner approval.
- [ ] Documentation consistency and current-head CI verification.

**G2 status: DESIGN CANDIDATE — NOT APPROVED.** Passing this checklist does not authorize DDL. Production Gate B remains independent.
