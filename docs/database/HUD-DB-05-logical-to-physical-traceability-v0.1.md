# HUD-DB-05 — Logical-to-Physical Traceability Matrix

**Version:** 0.2 — schema-reconciled candidate  
**Status:** Proposed G2 mapping; NOT approved for DDL  
**Sources:** HUD-ACA-005 logical ERD v0.2, decision register v1.1, HUD-DB-03 v0.2, HUD-DB-04 v0.2  
**Source compatibility baseline:** branch `feature/hud-aca-005-integration-and-enrollment-domain` at `3bb848a0c509c535acb5d0be52bc732719583b20`

## 1. Existing physical objects

| Existing source object | Logical concept | Physical target | Compatibility / integrity rule |
|---|---|---|---|
| organizations | Organization | `organizations` (existing) | Preserve integer PK and plural name; add nullable timezone then verified backfill |
| branches | Branch | `branches` (existing) | Preserve integer PK/name; add UNIQUE(organization_id,id) |
| students | Student | `students` (existing) | Preserve integer PK/name; add UNIQUE(organization_id,id), nullable user_id, composite same-org Branch FK |
| biometric_consents | BiometricConsent | `biometric_consents` (existing) | Preserve integer PK/history; add UNIQUE(student_id,id) |
| face_embeddings | FaceEmbedding | `face_embeddings` (existing) | Preserve integer PK; composite FK (student_id,consent_id) ensures consent owner equals template owner |
| root attendance.py SQLite table | Prototype attendance record only | No direct canonical mapping | Legacy table has student_name/date/time and one-per-name/day uniqueness; do not use as production schema or auto-import by name |
| Device/camera/lecture attendance models | None found in inspected ORM/Alembic source | New tables below | New domain; not represented as pre-existing schema |

## 2. Identity and tenant integration

| Logical entity | Physical table(s) | Keys / integrity | Notes |
|---|---|---|---|
| User account | users | integer PK; account state and password hash only | Global account; no automatic identity merge |
| User contact | user_contacts | user FK; normalized email/phone; partial unique active contact by type/value; verified_at | Logical UserContact; verified contacts are login identifiers |
| User session | identity_sessions | user FK; unique secret_digest; optional membership FK with same-user composite ownership | Account-only context has no tenant access |
| Student | students | Existing integer PK; organization FK; optional same-org branch FK; optional user FK | One active Student record per User/Organization; preloaded unclaimed student allowed |
| Employee | employees | integer PK; organization + optional branch + optional User FKs | One active Employee record per User/Organization; can coexist with Student |
| Membership | memberships | integer PK; user/org FKs; optional same-org branch FK; explicit scope CHECK | Access relationship only; not academic enrollment |
| Role assignment | role_assignments | Membership + organization composite FK; controlled role code | Deny by default |
| Permission catalogue | permissions, role_permissions | Controlled PK/composite PK | Runtime role read-only |

## 3. Academic structure and enrollment

| Logical entity | Physical table(s) | Keys / integrity | Notes |
|---|---|---|---|
| AcademicYear | academic_years | org FK; UNIQUE(org,code) | Organization-owned |
| AcademicTerm | academic_terms | composite FK to AcademicYear in same org; UNIQUE(year,code) | Term dates within parent year |
| Branch calendar override | branch_calendar_overrides | same-org Branch FK; non-overlapping effective date range | Only applies under explicit Organization policy |
| Specialization | specializations | org FK; UNIQUE(org,code) | Organization-owned |
| StudyLevel | study_levels | org FK; UNIQUE(org,code) | Organization-owned |
| AcademicGroup | academic_groups | same-org FKs to StudyLevel and Specialization; composite unique context key | No term FK |
| StudentTermEnrollment | student_term_enrollments | same-org FKs to Student, Term, Group; non-overlapping effective daterange | Authoritative term/group placement |
| AcademicYearFreeze | academic_year_freezes, academic_freeze_events | same-org student/year; one open freeze per student/year | Full-year freeze; append-only events |
| Course | courses | org FK; UNIQUE(org,code) | Catalog |
| CourseOffering | course_offerings | same-org Course/Term/StudyLevel FKs; UNIQUE(term,offering_code) | Term-specific offering |
| Offering group | course_offering_groups | composite PK; same-org offering/group FKs | Eligible groups |
| Teaching assignment | academic_teaching_assignments | same-org offering/employee FKs; effective period | One primary active assignment |
| Student course enrollment | student_course_enrollments | same-org student/offering FKs | Withdrawal independent from freeze |
| Attempts and results | student_course_attempts, course_results, course_result_amendments | unique attempt number per enrollment; one immutable initial result per attempt; append-only amendments | Corrections preserve original result and prior amendments |
| Progression | student_progression_decisions | same-org student/year/level FKs | Separate from registration eligibility |
| Registration eligibility | course_registration_eligibilities | same-org student/term/target-level FKs | Versioned evaluation; outstanding courses are derived first |

## 4. Facilities, timetable, and lecture attendance

| Logical entity | Physical table(s) | Keys / integrity | Notes |
|---|---|---|---|
| Room | rooms | same-org Branch FK; UNIQUE(branch,room_code); capacity > 0 | Branch-owned |
| SchedulePlan | schedule_plans | same-org Branch/Term FKs; preparer/approver distinct | Approval workflow |
| ScheduleSlot | schedule_slots | plan FK; weekday/time/date checks | Recurrence template |
| Slot offering/group/doctor/room | slot_course_offerings, slot_groups, slot_doctors, slot_rooms | composite PK or one-to-one slot PK; same-org FKs | One doctor and room per slot in MVP |
| Actual LectureSession | lecture_sessions | same-org Branch/slot/doctor/room FKs; ends_at > starts_at | One real occurrence snapshots exactly one responsible doctor and one room |
| Shared lecture offerings | lecture_session_offerings | composite PK; same-org offering FK | Multiple offerings only at same StudyLevel |
| Lecture session groups | lecture_session_groups | composite PK; same-org session/group FKs | Preserves the exact eligible groups for the actual occurrence |
| Lecture attendance | lecture_attendances | UNIQUE(lecture_session_id,student_id); same-branch session/device FKs and same-student effective StudentTermEnrollment FK | One record per student/session; enrollment must be effective at occurrence and group linked to session; no lecture checkout |
| Room/doctor/group conflict | room_reservations, doctor_reservations, group_reservations | active half-open range exclusion or serialized lock | Transaction-safe overlap protection |
| Schedule change | schedule_changes | same-org session FK; actor and time | Append-only; does not rewrite attendance |

## 5. Institution entry/exit, device, biometric, audit, and notifications

| Logical entity | Physical table(s) | Keys / integrity | Notes |
|---|---|---|---|
| Approved device/camera | attendance_devices | same-org Branch FK; UNIQUE(org,device_code); approval/revocation lifecycle | Camera is a device kind; no duplicate camera table |
| Institution entry/exit | attendance_events | same-org Student/Branch/Device FKs; gate point type; non-null idempotency key unique by organization/source | Immutable event stream; multiple entry/exit cycles/day |
| Daily attendance log | daily_attendance | UNIQUE(org,student,local_date) | Rebuildable projection from events; never source of truth |
| Manual exception/review | attendance_event_reviews | same-org event FK; reviewer/reason/time | Append-only; original event preserved |
| Biometric consent | biometric_consents | Existing table; same-student composite parent key | Consent history retained; unregistered duplicate class in backend/biometric_consent.py must not be imported into metadata |
| Face template | face_embeddings | Existing table; composite same-student consent FK | Restricted service access; immediate deletion on withdrawal |
| Audit | audit_events | tenant scope + actor + correlation + timestamp | Append-only; redacted metadata |
| Notification intent | notification_outbox | tenant scope + unique idempotency key | Same transaction as domain event |
| Delivery attempt | notification_delivery_attempts | outbox FK; append-only result | Provider failures do not roll back domain action |

## 6. Tenant integrity and security traceability

1. Every tenant-owned child carries organization_id when needed for composite FK and RLS clarity.
2. Every referenced tenant parent exposes UNIQUE(organization_id,id).
3. Branch-scoped references use composite (organization_id,branch_id), never branch_id alone.
4. Student.user_id and Employee.user_id are optional links; no name/contact similarity merge.
5. Membership is authorization scope; StudentTermEnrollment is academic registration.
6. Account-only sessions cannot read tenant tables.
7. RLS uses trusted transaction-local context resolved by the server after credential and Membership validation.
8. Branch NULL is not wildcard access; branch-scoped users cannot infer access to unassigned students.
9. Biometric template tables are isolated from ordinary academic, attendance, reporting, and notification roles.
10. Audit and attendance event history are append-only to runtime application roles.

## 7. Migration and data compatibility traceability

| Risk / legacy condition | Required preflight | Required disposition |
|---|---|---|
| Student.branch_id points to another Organization's Branch | Read-only join mismatch count and exact row listing | Zero mismatches required; block if any; no auto reassignment |
| Existing IDs and names | PK/FK/constraint inventory | Preserve integer PKs and plural names |
| Existing biometric template linked to another student's consent | Join face_embeddings to biometric_consents on consent_id and compare student_id | Quarantine/block inconsistent rows; no silent repair |
| Duplicate/invalid student codes | Group by organization_id,student_code | Resolve before enforcing any changed uniqueness |
| Legacy attendance rows by name | Inspect count/date/name collisions; no identity assumption | Quarantine unless independently verified mapping exists |
| Existing timezone missing | Inventory organization rows and approved timezone source | Backfill only verified IANA zone; block time-sensitive activation while null |
| Alembic version table | Read-only current DB head inspection in authorized environment | Do not infer from source graph; do not run migrations in G2 |
| Existing indexes/FKs | pg_catalog/SQLite catalog inventory as appropriate | Reconcile names and definitions before add/drop |

## 8. Status

This matrix is a complete logical-to-physical candidate mapping for the MVP domains. It does not prove the live database matches the source files, does not authorize data movement, and does not close production Gate B. G2 remains pending independent review and owner approval.
