# HUD-03.19 — Room and Facility Management Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.19 |
| Version | 1.0 |
| Status | ACCEPTED — room-management design baseline |
| Date | 2026-12-11 |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.8 |
| Related architecture | ADR-HUD-002-001; ADR-HUD-002-002 |

## 1. Purpose

Adds three institution-administration screens for teaching-room management: directory, create/edit, and details/availability. They reuse the existing Hudoorak institution-admin shell and do not create a new role or application.

## 2. Screen inventory

| ID | Screen | Route | Figma frame |
|---|---|---|---|
| ROOM-01 | Room Directory | `/institution/rooms` | `65:1392` |
| ROOM-02 | Room Create and Edit | `/institution/rooms/new`, `/institution/rooms/:roomId/edit` | `65:1488` |
| ROOM-03 | Room Details and Availability | `/institution/rooms/:roomId` | `65:1584` |

Each frame is 1440 × 960, contains 95 descendants, and has no image-filled nodes. These are editable Figma layers, not flattened screenshots.

## 3. ROOM-01 — Directory

Provides search by room name/code, filters by status and building/floor, a room list with capacity and status, selected-room summary, and details/edit entry points. All counts and sample room rows are illustrative, not live college records.

## 4. ROOM-02 — Create and Edit

Represents room code, name, owning institution/branch, building/floor, approved capacity, facilities/equipment, and operational status. Backend validation must enforce required fields, positive capacity, code uniqueness within the owning branch, and branch ownership by the active institution. The UI must not report success until persistence is confirmed.

Changing room status or details must not silently rewrite historical schedules, lectures, or attendance. Changes affecting active/future timetable assignments must be checked against the approved scheduling-conflict policy.

## 5. ROOM-03 — Details and Availability

Presents room identity, owning branch, location, capacity, facilities, status, and schedule associations. Availability is derived from timetable reservations and operational status; it is not an independently editable boolean. The screen does not authorize attendance-record edits.

## 6. Domain and authorization invariants

1. Every room belongs to exactly one institution and one branch.
2. The branch must belong to the same institution as the room.
3. Browser-supplied organization/branch identifiers are untrusted; the backend resolves and validates scope from the authenticated membership.
4. Room codes are unique within the owning branch in this baseline.
5. Capacity is a positive integer; assigned class size must be checked against it.
6. Overlapping timetable sessions cannot reserve the same room where scheduling policy prohibits conflict.
7. Unavailable/maintenance status must be respected by schedule validation.
8. Room edits and status changes are attributable and audited.
9. Deactivation must not cascade-delete historical schedules, lectures, or attendance.
10. Every read and mutation is tenant- and branch-scoped; route visibility does not grant authorization.

## 7. Decisions still open

- Branch-wide versus institution-wide room-code uniqueness (baseline: branch-wide).
- Exact status lifecycle and maintenance approval authority.
- Controlled equipment catalogue versus free-form attributes.
- Whether capacity exceptions are allowed and who approves them.
- Cross-department room sharing within one branch.
- Synchronous versus cached availability projection.

The sample values do not resolve these policy decisions.

## 8. Validation

- Three frames created in Components & Screens.
- All frames 1440 × 960.
- 95 descendants per frame.
- Zero image-filled nodes.
- Existing institution-admin shell and component instances reused.
- Visual screenshots rendered after cleanup.
- Room-specific labels, room codes, capacity, location, status and scope reminders represented.

## 9. Acceptance boundary

HUD-03.19 is a design and navigation baseline only. It does not claim that room CRUD, database tables, schedule-conflict detection, availability calculation, or backend permission enforcement exist in the running application.
