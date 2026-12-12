# HUD Design Closure Review — 2026-12-12

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Review scope | HUD-03.17 through HUD-03.22 closure and full Figma structural re-audit |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Screen page | Components & Screens (10:14) |
| Decision | APPROVED AS DESIGN BASELINE — final per-frame visual sign-off remains limited by Figma screenshot quota |
| Date | 2026-12-12 |

## 1. Executive decision

The existing completed design work through HUD-03.20 is accepted as the product's current design baseline. The next priority — the optional biometric consent, enrollment, liveness, manual alternative, withdrawal, and deletion journey — has now been designed and documented as HUD-03.21.

High-value screen gaps identified in the prior review have also been covered by HUD-03.22, including platform subscription/system-health/user views, supervisor gate-event and exception review, support-ticket detail, shared error/maintenance states, language preferences, and mobile layouts for daily student, supervisor, and doctor workflows.

The design can be used as the reference baseline for implementation planning. **This is not a claim that the UI is implemented, that the Figma file is a working prototype, or that every new frame has received an individual visual screenshot approval.** The per-frame visual pass is incomplete because Figma MCP reached its Starter-plan screenshot quota during the review.

## 2. Final Figma inventory and structural results

The current Components & Screens page contains:

| Measure | Result |
|---|---:|
| Top-level screen/component frames | 89 |
| Reusable component sets | 10 |
| Text nodes | 3,187 |
| Component instances | 1,121 |
| Nodes with bound variables | 4,576 |
| Image-filled nodes | 0 |
| Empty/generic placeholder text nodes | 0 |
| Orphan component instances | 0 |
| Remaining nested boundary violations | 0 |

All 89 top-level frames were included in the final structural pass. The check traversed nested frame boundaries, image fills, text nodes, component instances, and variable bindings.

## 3. Biometric journey completed — HUD-03.21

Thirteen frames were added:
- consent disclosure;
- enrollment preparation;
- capture and liveness;
- enrollment success;
- failure/retry;
- manual attendance alternative;
- consent/enrollment status;
- withdrawal confirmation;
- confirmed deletion result;
- desktop consent status;
- camera permission denied;
- withdrawal pending;
- deletion not confirmed/error.

The journey preserves the accepted flow invariants:
1. Face enrollment is optional and separate from account creation/sign-in.
2. Explicit consent is collected before camera permission/capture.
3. Consent is unchecked by default; the primary action is disabled until affirmative selection.
4. Declining or withdrawing consent leaves the manual attendance path available.
5. Camera permission, sample quality, and liveness are distinct states.
6. Failure does not create a biometric template.
7. Temporary capture material is deleted after the embedding operation.
8. Enrollment success and deletion success are shown only after confirmed service results.
9. Withdrawal disables face verification, invalidates the template, initiates deletion, and retains consent/action audit evidence only.
10. An uncertain deletion result does not re-enable face verification.

The UI deliberately does not invent the liveness technique, quality threshold, model threshold, or retention duration.

Full specification: [HUD-03.21 — Biometric Consent, Face Enrollment, Liveness and Withdrawal](HUD-03-21-biometric-consent-face-enrollment-and-withdrawal.md).

## 4. Remaining coverage closed — HUD-03.22

Sixteen frames were added:
- platform subscriptions/plans;
- platform system health;
- platform user directory;
- supervisor gate event history;
- supervisor attendance exceptions;
- support ticket detail;
- language preferences on mobile;
- shared 403, 404, and maintenance states;
- student weekly schedule on mobile;
- student attendance on mobile;
- student notifications on mobile;
- student attendance excuse on mobile;
- supervisor gate monitoring on mobile;
- doctor lecture attendance on mobile.

Data displayed in the platform/operations screens is explicitly illustrative or pending live service integration. The screens do not claim to be real-time systems or production forms.

Full specification: [HUD-03.22 — Remaining Operational Screens and Mobile Journeys](HUD-03-22-remaining-operational-and-mobile-screens.md).

## 5. Defects closed

The final structural audit found and confirmed resolution of four nested-layout findings from the prior review:

| Finding | Repair | Final result |
|---|---|---|
| Student self-registration mobile alert exceeded its form container | Alert moved to x=0 and form content height extended to contain it | Inside parent |
| Doctor lecture attendance panels exceeded workspace bottom by 2px | Panel height reduced to 538px; roster and closure subpanels aligned | Inside parent |
| Two student attendance lecture rows were 660px wide inside a 396px panel | Rows resized to 354px and text content to 276px | Inside parent |
| Timetable planner controls extended below the controls parent | Panel and children expanded to 653px within workspace | Inside parent |

The lecture closure subpanel was also moved from x=740 to x=716, so its right edge equals the 1112px parent width rather than exceeding it.

HUD-03.20 settings screens were refactored:
- reusable NavigationItem instances;
- reusable Card instances;
- reusable Alert instances;
- semantic surface, canvas, and brand background variables;
- instance-scoped dark-sidebar appearance so the shared component default remains unchanged.

Updated settings specification: [HUD-03.20 v0.2](HUD-03-20-institution-and-branch-settings-screens.md).

## 6. Navigation baseline

HUD-03.2 is now version 2.0. It includes:
- the biometric notice/enrollment/manual alternative/withdrawal route family;
- the support ticket detail route;
- links from the route inventory to the new platform, supervisor, student, doctor, error, and mobile screen references.

The sitemap remains a navigation design contract. A route name, visible button, or hidden menu item does not authorize an API operation. FastAPI remains authoritative for authentication, permissions, institution/branch scope, and resource visibility.

## 7. Visual-review limitation

Selected screenshots were rendered and reviewed for:
- biometric consent disclosure;
- biometric capture/liveness;
- withdrawal confirmation;
- all three HUD-03.20 settings screens;
- lecture attendance before the final two-pixel height adjustment.

The Figma MCP screenshot tool then returned a Starter-plan call-limit error. Therefore, no individual screenshots could be obtained for every remaining biometric and HUD-03.22 frame, nor for the final post-height-adjustment lecture frame. These frames passed the structural checks, but the report does not misrepresent that as a full per-frame visual review.

The next full visual pass must inspect those frames when screenshot access is available, especially text wrapping, content clipping, RTL hierarchy, contrast, and mobile footer/scroll behavior.

## 8. Decisions still deferred

The following are engineering/legal decisions, not missing screen content to be guessed in Figma:
- exact face image-quality thresholds and liveness method;
- model acceptance threshold and retry/lockout policy;
- detailed consent persistence schema and final legally approved copy;
- category-specific biometric/data retention durations;
- deletion-service retry, reconciliation, and operational escalation implementation;
- production billing/subscription integration;
- live monitoring/telemetry sources;
- support ticket API and data-access boundaries;
- final WCAG 2.2 AA verification against interactive implementations.

The existing high-level privacy and attendance invariants remain in force. No numeric retention interval, biometric threshold, or unsupported provider behavior has been fabricated.

## 9. Approval boundary

**Approved as the design baseline:** completed design work through HUD-03.22, subject to the documented visual-screenshot limitation and deferred technical/legal decisions.

**Not approved or claimed:** production-ready UI, working Figma prototype, React implementation, FastAPI endpoints, real-time monitoring, subscription billing, camera/AI execution, biometric storage/deletion, or end-to-end accessibility conformance.

The design phase can now serve as the implementation reference. Before implementation begins, technical contracts for the deferred biometric/security items must be settled in their designated engineering tasks; no redesign of the overall journeys should be required if those contracts honor the accepted invariants.
