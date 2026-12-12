# HUD-BE-01 — Phase Scheduling & Reminder Register

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-01 Backend specification |
| Version | 0.1 |
| Status | REVIEWED SCHEDULING BASELINE — not a phase closure |
| Baseline | HUD-SRS-001 v1.0 / HUD-01 requirements v1.00 |
| Pilot | Human Development College, Omdurman Islamic University, Al-Arda campus |

## 1. Purpose and governing rule

The owner reviewed the proposed requirement crosswalk and authorized deferring work that is not needed for the current pilot, provided that every deferred item is preserved with a reminder trigger.

This is a delivery-sequencing decision only. It does **not** delete, renumber, downgrade or revoke an approved canonical `HUD-FR-*` requirement. Deferred requirements remain in the baseline and must be recalled when their trigger is reached. Security, privacy, tenant-isolation and data-integrity constraints are not waived merely because a related feature is postponed.

The downloadable workbook `Hudoorak_HUD-BE-01_Requirement_and_Interface_Traceability_v0.3.xlsx` contains two row-level sheets: **Crosswalk Review 73** (precise proposed REQ/IF/Port/Gap targets) and **Decisions & Reminders** (phase disposition and reminder trigger). The REQ/IF references were checked against the existing ID catalogues; the proposed associations remain subject to final owner acceptance.

## 2. Reviewed outcome

| Disposition | Count | Treatment |
|---|---:|---|
| Current design/core constraints | 35 | Must shape current domain rules, data model, API contracts or invariant hooks. |
| Pre-pilot / pre-production / release / migration gates | 23 | Implementation/evidence is recalled before the named operational milestone. |
| Deferred / not applicable to the first pilot | 15 | Implementation is postponed or excluded from the on-premises pilot with a named reminder trigger. |
| **Total** | **73** | All earlier `PROPOSED-ADDITION / REVIEW` rows have a phase disposition. |

The scheduling disposition does not automatically validate every suggested `REQ-*` / `IF-*` link. Exact action-level traceability must still be checked; where no interface is appropriate, record a clear reason such as cross-cutting infrastructure, operational control, deferred feature or no-screen requirement.

## 3. Must remain in the current design

- Global User identity remains separate from Membership and Student/Employee records. Similar phone numbers alone never merge accounts.
- Tenant and branch isolation must be server-side, including future file storage. Uploads may be postponed; isolation design cannot.
- Gate attendance and lecture attendance are separate. Closing a lecture never creates a lecture checkout.
- The 30-minute grace boundary is inclusive for Present; later arrivals are Late. Absence is not finalized while relevant offline events remain unresolved.
- Manual attendance is restricted to authorized staff and requires identity evidence, reason, actor, timestamp and audit.
- Biometric consent is explicit and precedes capture/processing. Face is optional; the manual alternative remains. The experimental prototype threshold is not a production threshold.
- Secrets stay outside source code and Git immediately. Sensitive biometric payloads and authentication secrets must not enter ordinary logs.
- A failed transaction/database write must not be presented as successful attendance. Retry/reconciliation must be idempotent.
- Data/history is not destructively overwritten just to simplify the first release.

## 4. Deferred items and reminder triggers

| Item group | Deferred work | Reminder trigger |
|---|---|---|
| `HUD-FR-ORG-004` | Branch-manager assignment UX; retain branch-scoped membership and authorization concepts now. | Before adding a second branch or delegating branch administration. |
| `HUD-FR-ACA-007` | Advanced suspension/reactivation/graduation workflow; preserve a status/history-capable model. | Before the first relevant student lifecycle event or academic expansion. |
| `HUD-FR-ACA-010` | Room-capacity warning UX only; server-side capacity validation remains required. | During schedule/room screen implementation and before timetable operation. |
| `HUD-FR-NOT-003` | Mobile push notifications. | When the Android/push phase starts. |
| `HUD-FR-NOT-004..008, HUD-FR-NOT-010` | Rich notifications, preferences and delivery telemetry. | After attendance/synchronization state is stable and the notification service is implemented. |
| `HUD-FR-SUP-002` | Support-ticket attachments; begin with text-only tickets. | Before adding attachments; first approve file type/size, malware scanning, private storage, tenant isolation and expiry. |
| `HUD-FR-LIFE-004..006` | Retention warnings and automated deletion/request workflows. | After legal/privacy approval of retention periods per data category and legal-hold behavior. |
| `HUD-FR-BCP-003` | Local server for cloud failure. | Not applicable to the accepted on-premises pilot; revisit only if cloud/hybrid deployment is approved. |

## 5. Mandatory operational gates

- **Before real institutional data:** TLS, encryption-at-rest/backup design, key controls, approved retention, privacy/legal process and incident-response responsibilities.
- **Before biometric pilot activation:** FAR/FRR validation, actual site lighting/camera testing, anti-spoofing evidence and an approved production threshold.
- **Before pilot go-live:** tested backups and restore, evidence for RPO ≤15 minutes / RTO ≤4 hours, camera/manual fallback, incident response and security review.
- **Before first production deployment:** staging acceptance, TLS, encryption, rollback procedure and changelog.
- **Before every significant migration/update:** verified backup, migration plan, restore path and rollback.
- **Before file attachments:** private tenant-safe storage, validation, malware scanning and expiry.
- **Before retention automation:** approved retention periods and legal holds.
- **Before adding another branch:** branch-manager delegation workflow.
- **Before cloud/hybrid adoption:** revisit `HUD-FR-BCP-003`.

## 6. Impact on the five Backend tasks

1. **Traceability:** retain all 259 canonical IDs; apply the dispositions; complete exact REQ/IF validation and explicit no-interface classifications.
2. **OpenAPI 3.1:** keep the 81-operation document as provisional. Do not detail deferred feature endpoints now; retain only the hooks needed for current safe contracts.
3. **Acceptance/tests:** keep planned test IDs. Expand feature-specific scenarios when implementing each feature. The 51 baseline tests remain unexecuted.
4. **Ports/Fakes/Tests-first:** focus the next implementation work only on the core attendance pilot; defer push, attachments, advanced retention and cloud failover adapters until their triggers. Preserve tenant, authorization, idempotency and audit hooks.
5. **Security register:** keep all deferred decisions unresolved until approved and verified. A reminder is not a security approval. Original `DEC-011..014` text remains unrecovered and must not be guessed.

## 7. Review rule for every future phase

At the start of each phase and before each release gate, inspect this register and the workbook sheet **Decisions & Reminders**. Each deferred item must be completed, formally superseded by a recorded decision, or explicitly kept deferred with a revised trigger. Never silently drop it.

**This register does not close HUD-BE-01.**