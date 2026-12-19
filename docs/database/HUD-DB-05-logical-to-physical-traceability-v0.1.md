# HUD-DB-05 — Logical-to-Physical Traceability Matrix

**Version:** 0.1  
**Status:** Proposed mapping for G2 review  
**Source:** HUD-ACA-005 logical ERD v0.2 and decision register v1.1

| Logical domain / entity | Proposed physical table(s) | Integrity rule | Index / uniqueness rule | Notes |
|---|---|---|---|---|
| User account | user, user_contact | Unique normalized verified identifiers; account lifecycle | Partial unique email/phone | No auto-merge by name/contact similarity |
| Student | student | Organization FK; optional same-org Branch FK; optional User FK | organization + student_number | Separate academic record |
| Employee | employee | Organization FK; optional same-org Branch FK; optional User FK | organization + employee_number | Can coexist with Student |
| Membership | membership | Explicit organization/branch scope; same-org branch FK; lifecycle timestamps | User/state and tenant/state lookups | Not academic enrollment |
| Role assignment | role_assignment, role_permission, permission | Membership-scoped role; server allowlist | Membership + role + validity | Deny by default |
| Identity session | identity_session | User ownership; tenant context binds one membership owned by same User | Secret digest unique; user/expiry | No raw secret storage |
| Organization / Branch | organization, branch | Branch composite ownership key | organization + branch code | Preserve public-schema compatibility |
| Academic year/term | academic_year, academic_term | Term belongs to same Organization/Year | organization + year code; year + term code | Date range constraints |
| Specialization / StudyLevel | specialization, study_level | Same organization | organization + code | Academic catalog |
| AcademicGroup | academic_group | Same-org StudyLevel and Specialization FKs | org + level + specialization + cohort + group code | Not term-owned |
| StudentTermEnrollment | student_term_enrollment | Student, term, group share Organization | One active row per student/term; effective period index | Historical group transfers |
| Year freeze / resume | academic_year_freeze, academic_freeze_event | Student and year share Organization | One open freeze per student/year | Exact pre-freeze context preserved |
| Course catalogue | course | Organization ownership | organization + course code | Catalog source |
| Course offering | course_offering | Course, term, level same Organization | term + offering code | Term-specific course |
| Offering group | course_offering_group | Offering and group same Organization | offering + group composite PK | Eligible cohorts/groups |
| Teaching assignment | academic_teaching_assignment | Employee and offering same Organization | offering + effective period | One primary active assignment policy |
| Student course enrollment | student_course_enrollment | Student and offering same Organization | student + offering current unique | Withdrawal independent from freeze |
| Attempts/results | student_course_attempt, course_result | Attempt belongs to enrollment; one result per attempt | enrollment + attempt number | Append-only attempts |
| Progression | student_progression_decision | Student/year/levels same Organization | student + decision time | Separate from eligibility |
| Registration eligibility | course_registration_eligibility | Student/term/level same Organization | student + term + evaluation | Versioned rule result |
| Room | room | Same Organization + Branch | branch + room code | Capacity > 0 |
| Timetable | schedule_plan, schedule_slot | Branch/term/plan ownership | plan + weekday + start | Publish transaction revalidates |
| Slot allocations | slot_course_offering, slot_group, slot_doctor, slot_room | Same Organization FKs | composite PK / one doctor / one room | Shared lecture supported |
| Actual lecture | lecture_session, lecture_session_offering | Branch/slot/offering same Organization; shared offerings same level | organization + start | One session per actual occurrence |
| Lecture attendance | lecture_attendance | Student and session same Organization | unique session + student | No duplicate across linked offerings |
| Room reservations | room_reservation | Room and reservation same Organization/Branch | room + interval | Concurrency-safe overlap protection |
| Schedule history | schedule_change | Session ownership | session + changed_at | Never rewrite attendance |
| Audit | audit_event | Actor and tenant scope verified | tenant + time, actor + time, correlation | Append-only, secret-redacted |
| Notification | notification_outbox, notification_delivery_attempt | Tenant-scoped intent and durable retries | idempotency; pending + next attempt | Provider failure does not roll back domain transaction |

## 1. Cross-cutting physical rules

1. Tenant-owned rows carry `organization_id` where needed to enforce composite FKs and support RLS.
2. Parent tables expose a unique `(organization_id,id)` key where referenced by tenant composite FKs.
3. Branch-scoped child rows reference `branch(organization_id,id)`, not only branch ID.
4. User identity is global/account-level; Student and Employee are tenant domain records.
5. Academic and attendance history is retained; ordinary lifecycle transitions do not hard-delete.
6. Session secret digests, not raw bearer values, are stored.
7. RLS is defense in depth and must be tested through the real least-privilege app role and connection pool.
8. Derived projections never replace authoritative attempt/enrollment history.

## 2. G2 completeness notes

- This mapping is a proposed physical design and has not been reconciled against a fresh authorized production/staging catalog.
- Existing device, biometric, attendance, and notification tables must be inspected before selecting FK targets or proposing migrations.
- Existing UUID/int key types and current constraint names must be inventoried before implementation.
- No migration, table creation, index creation, RLS policy, role/grant change, or data backfill is included in G2 design.
