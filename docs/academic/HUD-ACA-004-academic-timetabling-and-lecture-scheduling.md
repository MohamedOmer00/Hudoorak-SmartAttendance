# HUD-ACA-004 — Academic Timetabling and Lecture Scheduling

| Field | Value |
|---|---|
| Project | Hudoorak SmartAttendance |
| Work item | HUD-ACA-004 |
| Version | 1.0 |
| Status | APPROVED — functional decisions accepted; implementation contract |
| Baseline | HUD-03.9, HUD-03.19, HUD-03.8, HUD-03.18, HUD-03.20, HUD-ACA-003 |
| Decision approval | 2026-12-19 |
| Implementation branch | feature/hud-aca-004-scheduling-foundation |

## 1. Purpose

Define the authoritative domain and operational rules for academic timetable planning, approval, publication, recurring weekly schedules, actual lecture sessions, conflict prevention, room capacity, rescheduling, audit history, and notifications.

This document supersedes conflicting draft statements in the earlier HUD-ACA-004 review. It does not claim that the functionality is already implemented.

## 2. Approved owner decisions

| ID | Decision | Binding rule |
|---|---|---|
| ACA4-D01 | Weekly recurring schedule | A timetable is defined as a weekly recurring pattern for a bounded academic term, with separately managed exceptions and replacement sessions. |
| ACA4-D02 | Conflict policy | Real doctor, student-group, and room conflicts are hard blockers. No administrative override is permitted. |
| ACA4-D03 | Room capacity | A booking is rejected when the effective scheduled student count exceeds the approved room capacity. No capacity override is permitted. |
| ACA4-D04 | Preparation and approval | An explicitly delegated academic employee prepares the timetable; an authorized manager reviews, approves, and publishes it. The preparer cannot approve their own plan. |
| ACA4-D05 | Postponed lecture | The original occurrence is retained and marked cancelled/postponed with a reason. A new replacement occurrence is created and linked to the original. |

## 3. Scope

### In scope
- Institution-, branch-, academic-year-, and term-scoped timetable plans.
- Weekly recurrence patterns bounded by the term calendar.
- Course, doctor, student-group, and room assignments.
- One actual shared lecture occurrence linked to multiple course/group contexts where applicable.
- Server-authoritative conflict and room-capacity validation.
- Draft, review, approval, publication, supersession, cancellation, and replacement workflows.
- Actual lecture occurrence generation and attendance linkage.
- Auditable changes and reliable notification delivery state.
- Doctor and student read-only schedule views within their authorized membership scope.

### Out of scope for this work item
- Per-lecture checkout.
- Automatically changing student attendance when a timetable changes.
- Administrative override of hard scheduling conflicts or room capacity.
- Arbitrary multi-doctor or multi-room splitting of one lecture occurrence.
- Automatic WhatsApp/email delivery until the approved provider integration and credentials are configured.
- Cross-institution or cross-branch resource sharing unless separately approved.

## 4. Domain concepts and relationships

The logical model is:

- AcademicTerm belongs to an institution and has an explicit date range and academic calendar.
- SchedulePlan belongs to one institution, branch, and AcademicTerm and has a version and workflow state.
- ScheduleSlot is a weekly recurrence definition inside a SchedulePlan.
- SlotCourse links a ScheduleSlot to one or more term-valid AcademicCourse records.
- SlotGroup links a ScheduleSlot to one or more eligible student groups.
- SlotDoctor assigns exactly one responsible doctor to the slot in this release.
- SlotRoom assigns exactly one room to the slot in this release.
- LectureSession is a dated occurrence generated from a published ScheduleSlot or explicitly created as an exception/replacement.
- LectureSessionCourse and LectureSessionGroup preserve the exact academic contexts of the occurrence.
- LectureAttendance references the actual LectureSession and the student's academic enrollment/membership snapshot applicable at that occurrence.
- ScheduleChange and AuditEvent retain actor, reason, before/after state, timestamp, and correlation references.
- NotificationOutbox records each intended recipient/channel delivery and retry state.

### Relationship constraints
1. A SchedulePlan has one institution, one branch, and one AcademicTerm.
2. A ScheduleSlot belongs to one SchedulePlan.
3. A slot can link to multiple courses and groups to support a shared lecture.
4. One slot has one responsible doctor and one room in this release.
5. A published slot generates dated LectureSession occurrences only within the term and according to the academic calendar.
6. Attendance references LectureSession, never the recurrence template.
7. The shared-lecture behavior from HUD-ACA-003 is preserved: one actual occurrence and one attendance event per student, while course/group reporting retains the correct academic context.
8. The exact enrollment and membership snapshot references must be reconciled with the approved HUD-ACA-003 and identity-domain schema before physical foreign keys are finalized.

## 5. Recurrence and calendar rules

1. The default timetable pattern is weekly recurring.
2. Every recurrence is bounded by the selected AcademicTerm start and end dates.
3. The institution academic calendar determines teaching days, official closures, and exceptions.
4. A closure suppresses occurrence generation for the affected date; it does not delete the recurrence template.
5. An exception can add, cancel, or replace one dated occurrence without silently rewriting the recurring pattern.
6. Generated occurrences must be deterministic and idempotent: rerunning generation must not create duplicates.
7. The institution timezone must be explicitly configured and validated before production occurrence generation. Do not infer it from the server or browser timezone.
8. Persist actual occurrence instants consistently (UTC) while retaining the institution timezone and local scheduled wall-clock values needed to reproduce the timetable.
9. A change to a published recurrence affects only future eligible occurrences after explicit review and publication; completed and historical occurrences remain unchanged.

## 6. Conflict and capacity policy

The following are hard blockers, with no override:

- The same doctor is assigned to overlapping occurrences.
- The same student group is assigned to distinct overlapping occurrences.
- The same room is reserved for overlapping occurrences.
- A student enrolled in distinct groups/courses is assigned to overlapping occurrences.
- The room is inactive, unavailable, under maintenance, or belongs to a different branch.
- The effective scheduled enrollment count exceeds the room's approved capacity.
- The course, doctor, group, room, branch, or term is inactive or outside the plan's authorized academic scope.
- The proposed occurrence is outside the term or on a closed academic date without an explicitly authorized replacement/exception workflow.

Two intervals conflict when startA < endB AND startB < endA. Exact adjacency (for example 08:00–10:00 and 10:00–12:00) is not a conflict.

A shared lecture's own linked groups are participants in the same occurrence, not conflicts with one another. A second distinct occurrence overlapping any one of those groups is a conflict.

Capacity is evaluated against the authoritative set of students expected to attend the occurrence, deduplicated by student identity. A shared student appearing through multiple linked course contexts is counted once for physical room capacity.

The conflict check must run server-side during draft validation and again atomically at approval/publication. Database constraints, locking, or an equivalent concurrency-safe mechanism must prevent two concurrent publishers from both reserving the same doctor, group, or room.

## 7. Workflow and separation of duties

SchedulePlan states:
- Draft — editable by its authorized preparer.
- InReview — submitted for manager review; content is frozen or changes require withdrawal to Draft.
- Approved — manager has approved the exact reviewed version.
- Published — the approved version is active and visible to affected users.
- Superseded — replaced by a newer published version; retained for history.

Rules:
1. Only a delegated academic employee with the relevant schedule-preparation permission can create/edit and submit a plan.
2. Only a manager with the explicit approval/publication permission can approve and publish.
3. The preparer cannot approve or publish their own plan.
4. Approval is bound to the exact plan version/hash reviewed. Any content change invalidates approval and returns the plan to review.
5. Publication re-runs all conflict, capacity, scope, and calendar checks atomically.
6. A doctor can view assigned lectures but cannot edit the institution timetable unless separately granted an explicit administrative permission.
7. A student can view only their own effective timetable derived from valid enrollment/group membership.

The precise permission identifiers must be mapped to the approved authorization catalogue; do not infer authority from job titles or UI roles.

## 8. Occurrence lifecycle and changes

LectureSession states:
- Scheduled
- Cancelled
- Completed

A postponed occurrence is represented by:
1. Retaining the original LectureSession.
2. Changing its state to Cancelled and recording a structured cancellation/postponement reason and actor.
3. Creating a new LectureSession with its new date/time/room/doctor as applicable.
4. Linking the replacement to the original through a replacement relationship.
5. Revalidating all conflicts, capacity, term/calendar scope, and authorization before publication.
6. Notifying affected doctors and students after the transaction commits.

Completed occurrences cannot be changed by ordinary timetable editing. Corrections require a separately authorized, audited correction workflow and must preserve the original values.

Cancellation or rescheduling never fabricates, deletes, or transfers attendance events. Any attendance correction is a separate controlled workflow.

## 9. Notifications

On first publication and on any future change that affects an occurrence:
- Notify the assigned doctor.
- Notify students whose effective timetable is affected.
- Include institution/branch, course context, old and new date/time/room where relevant, and the action/reason approved for disclosure.
- Record recipient, channel, template/version, delivery state, attempt count, and provider reference in a durable outbox.
- Retry transient failures without duplicating the logical notification.
- Do not mark a notification delivered merely because it was queued.
- Email and WhatsApp are target channels, subject to provider setup, verified recipient contact data, consent/preferences, and operational configuration.
- Notification failure does not roll back an already published timetable; it creates a visible retryable delivery failure.

## 10. Audit and tenant security

Every create, edit, submit, review, approve, publish, cancel, replace, and permission-denied operation must be attributable and scoped.

Audit data includes actor account/membership, organization, branch, resource ID, action, reason where required, timestamp, request/correlation ID, and safe before/after values.

Backend services must derive organization/branch scope from the authenticated membership and re-check it for every read and mutation. Client-supplied IDs are untrusted. A doctor cannot enumerate another doctor's schedule; a student cannot enumerate another student's timetable. Frontend visibility is not authorization.

## 11. Acceptance and test matrix

| Test ID | Scenario | Expected result |
|---|---|---|
| ACA4-T01 | Create a term-scoped weekly plan | Valid Draft is created in the caller's authorized scope |
| ACA4-T02 | Generate weekly occurrences | Correct dates within term/calendar; repeat generation creates no duplicates |
| ACA4-T03 | Shared slot links multiple courses/groups | One occurrence; linked academic contexts preserved |
| ACA4-T04 | Same doctor overlaps another occurrence | Reject |
| ACA4-T05 | Same group overlaps another distinct occurrence | Reject |
| ACA4-T06 | Same room overlaps another occurrence | Reject |
| ACA4-T07 | Exact adjacent time intervals | Allow |
| ACA4-T08 | Room inactive, maintenance, or wrong branch | Reject |
| ACA4-T09 | Enrolled headcount exceeds room capacity | Reject |
| ACA4-T10 | Shared student appears in multiple linked courses | Count once for room capacity and attendance identity |
| ACA4-T11 | Attempt to override conflict/capacity | Reject; no override path exists |
| ACA4-T12 | Preparer attempts self-approval | Deny |
| ACA4-T13 | Manager approves a stale/changed plan version | Reject; require fresh review |
| ACA4-T14 | Two publishers concurrently reserve same room/doctor/group | At most one publication succeeds |
| ACA4-T15 | Official closure intersects recurrence | No ordinary occurrence generated for closure date |
| ACA4-T16 | Postpone a scheduled occurrence | Original retained/cancelled; linked replacement created |
| ACA4-T17 | Edit a published future schedule | New version; historical/completed sessions unchanged |
| ACA4-T18 | Edit a completed occurrence through ordinary workflow | Reject |
| ACA4-T19 | Student/doctor requests out-of-scope schedule | Deny |
| ACA4-T20 | Notification provider temporarily fails | Outbox retains retryable failure; no duplicate logical notification |
| ACA4-T21 | Unauthorized branch ID supplied by client | Deny; no cross-tenant data access |
| ACA4-T22 | Attendance is recorded for an actual lecture | Attendance points to LectureSession, not ScheduleSlot |

All tests require automated unit/integration coverage, with concurrency tests against the production database engine before release. SQLite-only tests are not sufficient evidence for concurrency guarantees.

## 12. Traceability

- ACA4-D01 → ACA4-T01, T02, T15
- ACA4-D02 → ACA4-T04, T05, T06, T07, T11, T14
- ACA4-D03 → ACA4-T08, T09, T10, T11
- ACA4-D04 → ACA4-T12, T13
- ACA4-D05 → ACA4-T16, T17, T18
- Shared lecture model → ACA4-T03, T10, T22
- Tenant and role security → ACA4-T19, T21
- Notifications → ACA4-T20

## 13. Implementation gates and known dependencies

The current main-branch database baseline contains Organization, Branch, Student, biometric consent, and face-embedding models. It does not yet contain the complete academic term, group, course, doctor/membership, room, timetable, or lecture-session domain.

Implementation must therefore proceed in dependency order and must not invent duplicate identity or academic entities:
1. Reconcile and adopt the approved identity/membership and academic enrollment/group contracts.
2. Confirm the academic-term/calendar and institution-timezone contracts.
3. Confirm the room model and its branch/capacity/status constraints.
4. Implement timetable plan/slot and relationship models.
5. Implement occurrence generation, idempotency, and conflict/capacity validation.
6. Implement separation-of-duties approval and publication.
7. Implement cancellation/replacement and immutable history.
8. Implement attendance linkage to actual occurrences.
9. Implement notification outbox and provider adapters.
10. Complete unit, integration, concurrency, security, and migration tests.

No production migration may be generated until the prerequisite contracts and target database engine are confirmed. No automatic merge to main is authorized by this document.

## 14. Approval boundary

The five functional decisions in Section 2 are approved by the product owner. This document is the accepted functional design baseline. Physical schema details, exact permission keys, institution timezone, academic calendar source, and notification provider configuration remain explicit engineering prerequisites; they must not be guessed.

All implementation work is isolated to the named feature branch and must be reviewed through a pull request. Main remains unchanged.
