# HUD-03.20 — Institution and Branch Settings Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.20 |
| Version | 0.2 |
| Status | ACCEPTED — design baseline; policy values remain subject to approved requirements |
| Date | 2026-12-12 |
| Related work | HUD-03.17 Organization/Branch/Membership Administration; HUD-03.18 Roles and Permissions; HUD-03.19 Rooms and Facilities |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |

## 1. Purpose and scope

Define the institution-level settings overview, attendance/privacy policy review, and branch settings experience. These screens expose configuration only to authorized users and preserve the existing organization/branch tenant boundary.

This is a design specification. It does not implement settings APIs, persistence, policy evaluation, or frontend route guards.

## 2. Figma screens

All frames are on the `Components & Screens` page, are 1440×960, and use Arabic RTL layout.

| Screen | Frame ID | Route |
|---|---|---|
| Institution Settings — Institution Admin / RTL | `69:1404` | `/institution/settings` |
| Attendance and Privacy Policies — Institution Admin / RTL | `69:1463` | `/institution/settings/policies` |
| Branch Settings — Branch Admin / RTL | `69:1514` | `/branch/settings` |

The institution settings overview links conceptually to profile, localization, attendance policies, privacy/data governance, branch settings, security/audit, and integrations/notifications. These are settings categories, not claims that every category has a separate completed screen.

## 3. Configuration hierarchy

The existing approved precedence is:

**Platform → Institution → Branch → Lecture**, subject to higher-level policy constraints.

- A lower scope may override only settings explicitly permitted by the higher scope.
- A branch administrator cannot change institution-wide policy.
- A lecture-level setting cannot weaken institution or platform constraints.
- The active institution and branch must be visible whenever the setting is scoped.
- The backend remains authoritative for authorization, tenant isolation, validation, and effective configuration.

The UI must distinguish:
- inherited values;
- locally configurable values;
- locked values controlled by a higher scope;
- pending/unapproved policy decisions.

## 4. Attendance policy display

The policy screen displays the already accepted rules:

1. The default lecture grace period is 30 minutes from lecture start.
2. Arrival within that grace period is Present; arrival after it is Late.
3. Absence is not finalized before the lecture ends/is closed and pending synchronization is checked.
4. There is no student checkout for an individual lecture. Entry/exit checkout belongs to the institution gate workflow.
5. Attendance corrections and manual verification remain permission-controlled and audited.

The screen is a policy review surface. Any future edit control must validate permission, policy hierarchy, conflicting schedules/events, and audit requirements. It must not silently rewrite historical attendance.

## 5. Biometric and privacy policy display

- Face enrollment is optional and requires explicit consent.
- An approved manual identity-verification path remains available for users who decline or cannot complete face enrollment.
- Withdrawing consent requires immediate deletion of the stored face biometric template; the consent audit record may remain.
- Face images, embeddings, and biometric secrets must never be rendered in this settings interface or copied into audit details.
- The institution can review privacy and retention policy status but cannot configure an unapproved retention interval.

### Retention decision remains open

The accepted requirement is to warn before automatic deletion and to suspend deletion where an approved legal/operational hold applies. **The exact retention durations and category-specific schedules are not yet approved.** The screen therefore displays “غير معتمدة بعد” and does not invent a number, default, or activation toggle.

## 6. Branch settings

The branch settings screen is scoped to the active institution and branch. It groups:
- branch profile/location details;
- entry/exit points and approved attendance devices;
- cameras and device-to-branch associations;
- operational schedule references;
- inherited institution settings and permitted local overrides.

No new opening hours, timezone, grace period, retention duration, or device policy is invented here. Where the source decision is not approved, the UI must show that it is inherited, unset, or awaiting approval rather than displaying a false active value.

Branch deactivation must not delete historical schedules, attendance, or audit records. A branch administrator cannot associate a user, device, or attendance record with a branch outside the authorized institution.

## 7. Access and audit requirements

- Institution settings require an explicit permission within the active institution.
- Branch settings require an explicit permission within the active branch.
- Read-only access and change access are separate capabilities.
- Sensitive policy changes require a reason and an audit event with actor, scope, before/after values, timestamp, and outcome.
- Do not log passwords, tokens, face images, embeddings, or other secrets.
- Frontend visibility is not authorization; every API request is independently authorized by the backend.

## 8. Navigation updates

- `/institution/settings` — institution settings overview.
- `/institution/settings/policies` — attendance, biometric consent, privacy, and retention policy review.
- `/branch/settings` — branch-local settings and inherited configuration.

The route catalogue does not imply that these endpoints or screens have been implemented in the application.

## 9. Visual and structural verification

- Three frames created on the existing Figma page.
- Frame dimensions: 1440×960 each.
- Arabic RTL content with Noto Sans Arabic; shared product shell and consistent semantic colors.
- No image-filled nodes.
- No descendants outside frame bounds in the structural audit.
- Branch settings role labels were corrected to “مدير الفرع”.
- All text and shape content remains editable in Figma.
- The Figma version was saved as “HUD-03.20 Institution and Branch Settings”.

The screens use editable native Figma nodes and were subsequently refactored to reuse the file's local NavigationItem, Card, and Alert component instances. The resulting counts are 13 instances in Institution Settings, 12 in Attendance and Privacy Policies, and 12 in Branch Settings. Semantic variables are bound for canvas, header surface, and sidebar brand backgrounds. No shared component-set definitions were modified; appearance differences are scoped to the relevant instances.

## 10. Open decisions and non-goals

The following remain explicitly unresolved and must not be inferred from mock values:
- exact retention duration by data category;
- final timezone and operating-hours policy for the pilot;
- which branch-level settings are permitted overrides versus institution-locked;
- exact notification/email/SMS provider configuration;
- detailed per-setting permission keys.

This work does not implement React screens, FastAPI endpoints, database persistence, policy enforcement, or production configuration.

## 11. Acceptance criteria

| ID | Criterion |
|---|---|
| HUD-SET-01 | Institution settings overview clearly shows the active institution scope |
| HUD-SET-02 | Configuration hierarchy is visible and lower scopes cannot imply unrestricted overrides |
| HUD-SET-03 | Attendance policy display matches the approved 30-minute and closure rules |
| HUD-SET-04 | Lecture checkout is not introduced |
| HUD-SET-05 | Optional face consent and immediate template deletion on withdrawal are represented |
| HUD-SET-06 | Unapproved retention duration is visibly marked as pending and not invented |
| HUD-SET-07 | Branch settings remain isolated to the active branch and institution |
| HUD-SET-08 | Read/change permission distinction and audit requirements are documented |
| HUD-SET-09 | Three frames are editable, 1440×960, and have no structural overflow |
| HUD-SET-10 | Navigation routes are added to HUD-03.2 |

## 12. Completion boundary

HUD-03.20 is complete as a design and documentation baseline when the frames and route catalogue are verified. This does not mean the settings pages, APIs, policy engine, or database configuration have been implemented.
