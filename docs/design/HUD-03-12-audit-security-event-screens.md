# HUD-03.12 — Audit, Security Events and Change Detail Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.12 |
| Version | 1.0 |
| Status | ACCEPTED — audit and security-event screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.1 |
| Related requirements | HUD-01 — Audit, Security Events, Least Privilege, Tenant Isolation, Biometric Privacy |
| Related architecture | HUD-02.3 — Data Flow and Component Interaction; HUD-02.5 — Runtime and Deployment Architecture |
| Related reporting | HUD-03.11 — Attendance Reporting and Export Screens |

## 1. Purpose and scope

This work item defines the user-facing screens for reviewing institution audit records, inspecting one selected audit event, and monitoring platform-level security events.

It distinguishes two related but different records:
- **Audit events** document important actions and changes performed by a user or system process.
- **Security events** document authentication, authorization, suspicious behavior, policy enforcement, and other security-relevant outcomes.

The screens expose only the minimum information needed to investigate an event. They must not become a secondary store for passwords, session tokens, biometric material, or other secrets.

The designs use the existing role-aware Hudoorak application shell and are static Figma assets. They do not read the real audit store, detect threats, or execute incident-response actions.

## 2. Screen inventory and routes

| Screen ID | Screen | Route/workspace | Role | Figma frame |
|---|---|---|---|---|
| AUD-01 | Institution Audit Log | `/institution/audit` | Institution administrator | `44:597` |
| AUD-02 | Audit Event Detail | Selected event within `/institution/audit` | Institution administrator | `44:718` |
| SEC-01 | Platform Security Events Center | `/platform/audit` | Platform administrator | `44:796` |

The event detail is a selected-record view within the audit workspace; this design does not create a separate authorization boundary or a new role.

## 3. AUD-01 — Institution Audit Log

### 3.1 Purpose

Allow institution administrators to review sensitive activities inside their authorized institution and branch scope.

### 3.2 Filters and summary

The screen provides:
- Date range.
- Actor/user search by name or identifier.
- Event category filter.

Summary cards display illustrative counts for:
- Events recorded.
- Sensitive changes.
- Events requiring review.

The event list presents the timestamp, actor, action, affected target, and result/review state.

### 3.3 Event examples

The Figma design includes representative event types:
- A user permission change within a branch membership.
- A manually recorded attendance event.
- Approval of an attendance camera/device.
- Creation of a monthly attendance export.
- Withdrawal of biometric face-recognition consent.

These are visual examples only. The identifiers, actors, counts, and timestamps are not records fetched from the institution.

### 3.4 Category summary arithmetic

The category summary contains five illustrative groups whose counts reconcile to the sample total shown in the KPI card:

| Category | Sample count |
|---|---:|
| Accounts and permissions | 318 |
| Attendance and corrections | 524 |
| Devices and cameras | 156 |
| Face recognition and consent | 72 |
| Reports and exports | 178 |
| **Total** | **1,248** |

The category total is exactly 1,248. The separate 38 sensitive-change count and 6 review-required count are subsets/indicators, not additional categories to add to the total.

### 3.5 Scope control

The institution audit list must show only records within the active institution and authorized branches. A branch administrator must not gain institution-wide audit access through a direct URL or modified filter. Platform-wide investigation belongs to the separate platform security workspace and its explicit permissions.

## 4. AUD-02 — Audit Event Detail

### 4.1 Purpose

Show the context and review information for one selected event, including the actor, affected membership/resource, timestamp, source metadata, reason, and relevant before/after change.

### 4.2 Event metadata

The sample selected event includes:
- Event ID.
- Actor and role.
- Institution/branch membership.
- Affected resource.
- Event category/action.
- Timestamp.
- Source/session context at a safe descriptive level.
- Request/correlation reference.
- Reason associated with the change.
- Review state.

The screen deliberately shows contextual identifiers instead of credentials or raw request payloads.

### 4.3 Change comparison

The comparison panel displays an example of a changed access scope:
- Previous value: access limited to the current branch.
- New value: access to authorized rooms within the branch.

Only the relevant, non-secret field is shown. The interface must not reveal unrelated fields or raw database records simply because an administrator is reviewing one event.

### 4.4 Redaction rules

The design prominently states that the event detail view must redact or omit:
- Passwords and password hashes.
- MFA codes and one-time verification tokens.
- Session cookies, refresh tokens, API keys, and device secrets.
- Raw biometric images, face embeddings, and capture payloads.
- Other confidential values that are not necessary to understand the action.

Redaction is a backend data-contract responsibility. Hiding a field only in the frontend is not sufficient.

## 5. SEC-01 — Platform Security Events Center

### 5.1 Purpose

Give authorized platform administrators a cross-institution view of security-relevant activity without allowing unrestricted access to the underlying institution data.

### 5.2 Filters and summary

The screen provides:
- Time range.
- Institution selector limited to the platform administrator's granted scope.
- Event severity/priority filter.

Summary cards show illustrative:
- Security-event total.
- High-priority events.
- Denied-access attempts.

### 5.3 Representative security events

The event list illustrates:
- Repeated failed sign-in attempts.
- A denied request attempting to cross an institution boundary.
- A sensitive role/permission modification.
- A broad report-export request.
- Revocation of an attendance-device approval.

These events are samples for the interface only; they do not represent real incidents.

### 5.4 Response guidance

The right-hand guidance panel separates:
- High-priority events that require identity and resource-scope review.
- Denied access that should be investigated without exposing the protected institution's data.
- Permission changes that require review of authorization and approval evidence.

The platform administrator may investigate security metadata according to platform permissions, but the role must not automatically expose full attendance records, biometric material, or unrelated institution data.

## 6. Audit and security-event data requirements

The eventual backend audit/security contract must preserve enough context for reliable investigation:
- Event identifier.
- Event category and action.
- Actor identity and active membership context.
- Organization and branch scope.
- Affected resource type and safe resource reference.
- Occurrence and server-received timestamps where relevant.
- Outcome and review status.
- Reason or approval reference for sensitive manual actions.
- Request/correlation identifier.
- Safe source metadata needed for security analysis.
- Before/after values only for explicitly approved, non-secret fields.

Audit event creation for a sensitive operation should be atomic with the relevant business change or use a reliable transactional outbox approach. A failed notification must not erase an audit event, and the audit subsystem must not expose secrets in its own operational logs.

## 7. Security and privacy invariants

1. Institution audit queries are tenant- and branch-scoped server-side.
2. Platform-wide security views require explicit platform permissions.
3. A direct URL or changed event ID does not authorize access to another institution's event.
4. Before/after values are field allow-listed and redacted before reaching the UI.
5. Passwords, tokens, session secrets, device credentials, and biometric data are never rendered in ordinary audit screens.
6. Biometric consent actions may be recorded, but the audit record must not contain the deleted face embedding or original capture.
7. Manual attendance and corrections remain attributable to an authorized actor, reason, and timestamp.
8. Device approval and revocation remain attributable to the responsible actor and device scope.
9. Export creation/download actions remain traceable without logging signed download links or credentials.
10. Audit records must not be silently editable by the users whose actions they record.
11. Retention, archival, and lawful deletion must follow the approved data-retention policy.
12. A security-event investigation must avoid disclosing protected institution data to an unauthorized platform or support role.

## 8. Reusable component integration

The three screens reuse existing Hudoorak design-system components:
- Card for event and priority indicators.
- Input for date, actor, institution, and severity filters.
- Badge for recorded, complete, denied, and review states.
- Alert for response guidance and privacy warnings.
- NavigationItem for the institution and platform workspaces.
- Primary/Secondary buttons for permitted navigation actions.

Arabic RTL and English LTR text styles follow HUD-03.4. No flattened screenshots or rasterized UI were used.

## 9. Visual and structural validation

All three screens were rendered and visually reviewed.

| Check | Institution Audit Log | Audit Event Detail | Security Events Center |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 118 | 77 | 102 |
| Frames | 28 | 21 | 22 |
| Component instances | 24 | 11 | 20 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

Corrections made during visual review:
- The bottom audit-event row was initially clipped in the institution list and platform security list. The row and detail-container heights were adjusted; all five rows are now visible.
- The audit category privacy alert extended below its panel. It was replaced by a short redaction note; all five category counts remain visible.
- The audit-detail metadata columns initially exceeded their width and did not fit the final field row. The grid and columns were resized, and each field/text width was reduced to fit. The final screenshot shows all six metadata fields without overlap.
- Category counts were reconciled to the illustrative event total of 1,248.

The final structural audit confirmed all three frames have the shared header, main workspace, and role-appropriate sidebar, contain no image-filled nodes, and have zero direct-child overflow findings in the checked tree.

## 10. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-AUD-01 | Institution audit log supports date, actor, and category filtering | AUD-01 |
| HUD-AUD-02 | Audit list distinguishes action, actor, target, time, and result | AUD-01 |
| HUD-AUD-03 | Audit categories reconcile to the sample event total | 1,248 arithmetic check |
| HUD-AUD-04 | Sensitive event detail identifies actor, membership, resource, time, and reason | AUD-02 |
| HUD-AUD-05 | Before/after comparison is restricted to safe fields | AUD-02 |
| HUD-AUD-06 | Secrets and biometric material are redacted | AUD-02 |
| HUD-SEC-01 | Platform security center supports time, institution, and severity filtering | SEC-01 |
| HUD-SEC-02 | Denied cross-tenant access is represented as a security event | SEC-01 |
| HUD-SEC-03 | High-priority, denied, and permission-change guidance is distinct | SEC-01 |
| HUD-SEC-04 | Platform security views do not grant unrestricted institution data access | This specification |
| HUD-SEC-05 | All three frames pass structural bounds checks | Figma audit |
| HUD-SEC-06 | All three final screens are visually reviewed | Figma screenshots |
| HUD-SEC-07 | No flattened screenshots are present | Figma image-node audit |

These criteria define future implementation behavior. They are not evidence that the running backend already persists, queries, redacts, or investigates these event types.

## 11. Completion status and boundaries

HUD-03.12 — Audit, Security Events and Change Detail Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 screens and 55 reusable component instances. The checked frames contain no flattened images or direct-child overflow findings. The five sample category counts reconcile to 1,248 events.

The designs do not implement audit storage, immutable audit protection, event querying, alert correlation, incident-response workflows, redaction APIs, retention enforcement, or security monitoring. These remain engineering work for the backend foundation, authorization, auditing, security, reporting, and operational monitoring phases.
