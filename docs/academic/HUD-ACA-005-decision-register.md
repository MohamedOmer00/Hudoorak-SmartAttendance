# HUD-ACA-005 — Decision Register

**Version:** 1.0  
**Status:** Approved functional decisions + tracked technical decisions  
**Contract:** [HUD-ACA-005 Unified Integration Contract](./HUD-ACA-005-unified-identity-membership-academic-integration.md)

| ID | Decision | Source | Status / boundary |
|---|---|---|---|
| D-001 | User is separate from Student and Employee | HUD-BE-04.47, HUD-BE-04.51 | Approved identity principle |
| D-002 | Membership represents a User's institutional/branch relationship | HUD-BE-04.41, HUD-BE-04.51 | Approved prototype contract; Gate B open |
| D-003 | Membership scope is organization or branch | HUD-BE-04.51 | Approved prototype contract |
| D-004 | Membership states are pending, active, suspended, ended | HUD-BE-04.51 | Approved prototype contract |
| D-005 | Only active Membership is eligible to authorize tenant access | HUD-BE-04.46, HUD-BE-04.51 | Functional rule; production security approval open |
| D-006 | Tenant session selects one Membership in tenant_membership context | HUD-BE-04.51 | Approved prototype contract |
| D-007 | Membership is not academic enrollment | HUD-03.9, HUD-03.9.1, HUD-BE-04.47 | Approved |
| D-008 | StudentTermEnrollment records term and group enrollment | HUD-03.9.1 | Approved logical basis |
| D-009 | CourseOffering represents a course offered in a specific term | HUD-03.9.1 | Approved logical basis |
| D-010 | One LectureSession can link to multiple CourseOfferings | HUD-03.9.1, HUD-ACA-004 | Approved |
| D-011 | Shared actual lecture produces one attendance event per student/session | HUD-ACA-004 | Approved |
| D-012 | Room belongs to one Organization and Branch | HUD-03.19 | Approved design baseline |
| D-013 | Room capacity is a positive integer | HUD-03.19 | Approved design baseline |
| D-014 | Room capacity cannot be exceeded; no override | HUD-ACA-004 | Approved |
| D-015 | Doctor, group, student, and room overlaps are hard blockers | HUD-ACA-004 | Approved |
| D-016 | Preparer cannot approve/publish own timetable plan | HUD-ACA-004 | Approved |
| D-017 | Postponed lecture is retained as cancelled and linked to a replacement | HUD-ACA-004 | Approved |
| D-018 | Historical attendance is not rewritten by timetable changes | HUD-ACA-004 | Approved |
| D-019 | NotificationOutbox records notification delivery and retry state | HUD-ACA-004 | Approved |
| D-020 | Keep current Organization/Branch compatibility baseline; no move to tenant schema yet | Repository review | Compatibility safeguard; production schema decision open |
| D-021 | One person may be Student and Employee with one User and separate records | Project owner | Approved |
| D-022 | Primary teaching assignment is on CourseOffering; individual lecture allocation is supported | Project owner | Approved |
| D-023 | StudentTermEnrollment is authoritative for term/group; transfers preserve prior periods | Project owner | Approved |
| D-024 | Student may initiate course withdrawal, academic-year freeze, group transfer, and resumption | Project owner | Approved |
| D-025 | Student-requested operations execute automatically on submission without employee approval | Project owner | Approved functional rule |
| D-026 | Freeze applies to the full academic year and all its applicable course/term enrollments | Project owner | Approved |
| D-027 | Student may resume at any time; resumption is automatic on submission | Project owner | Approved |
| D-028 | Resumption restores the same pre-freeze course/group context; unavailable context requires explicit resolution, never silent reassignment | Project owner | Approved |

## Technical decisions still open

| ID | Open item | Why it remains open | Required treatment |
|---|---|---|---|
| T-001 | Student-to-Organization/Branch physical ownership | Existing schema and academic policy need reconciliation | Show in logical ERD; defer physical FK |
| T-002 | AcademicGroup ownership/validity | Cross-level/specialization/term rules need physical constraints | Model logical relations and list constraints |
| T-003 | Course withdrawal state vocabulary | Must distinguish course withdrawal from year freeze | Use separate lifecycle concepts; finalize physical enum later |
| T-004 | Academic calendar and timezone source | Required for deterministic schedule generation | No production recurrence generation until configured |
| T-005 | Room schema and branch composite FK | Current Branch schema lacks all required composite constraints | Defer migrations |
| T-006 | public versus tenant schema | Current app and identity prototype differ | Preserve current schema; no move |
| T-007 | Permission identifiers | Exact authorization catalogue remains open | Deny by default; do not infer permissions |
| T-008 | Multi-doctor shared lecture policy | Current HUD-ACA-004 release supports one responsible doctor per slot | Keep current rule unless separately approved |
| T-009 | Email/WhatsApp provider | Provider not selected/configured | Keep outbox abstraction; no delivery claims |
| T-010 | Identity Gate B and production RBAC | Formal security/database approvals remain open | No production auth/schema sign-off |

## Implementation boundary

The initial programming increment may implement pure domain rules and tests that do not depend on unresolved physical schema, production authorization, or institution-specific calendar configuration. ORM models and migrations remain blocked until the physical ERD and relevant approvals are complete.
