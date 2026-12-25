# HUD-BE-01 — Backend Specification Review Index

- **HUD-ACA-005 v1.0 — Academic Calendar, Stage, Enrolment and Lecture Domain Contract:** approved domain-design baseline; migration planning may proceed, but implementation/database changes require separate authorization.

**Status:** DRAFT — phase not closed.  
**Owner review applied:** scheduling of non-immediate work has been recorded in the deferral register.

## Current artifacts

- Original screen-to-interface draft: [HUD-BE-01 screen-to-interface traceability v0.1](HUD-BE-01-screen-to-interface-traceability-v0.1.md)
- [Phase scheduling and reminder register v0.1](HUD-BE-01-deferral-and-reminder-register-v0.1.md)
- [HUD-ACA-005 — Academic Calendar, Stage, Enrolment and Lecture Domain Contract v0.1](HUD-ACA-005-academic-calendar-stage-and-enrollment-contract-v0.1.md) — DRAFT for owner review; no migration authorized.
- Full row-level workbook is currently delivered as an attached/downloadable artifact: `Hudoorak_HUD-BE-01_Requirement_and_Interface_Traceability_v0.3.xlsx`.
- OpenAPI 3.1 provisional draft, G/W/T plan, interface test register, Phase 4 isolated sample and security deferred-decision register are included in the HUD-BE-01 package.

## Review outcome

73 proposed crosswalk rows now have refined row-level REQ/IF/Port/Gap targets in the workbook sheet `Crosswalk Review 73`, plus a delivery disposition and reminder trigger in `Decisions & Reminders`: 35 remain current design/core constraints, 23 are pre-pilot/pre-production/release/migration gates, and 15 are deferred or not applicable to the on-premises pilot. All referenced REQ/IF IDs resolve to the known catalogues; the associations remain proposals pending final owner acceptance. No canonical requirement was removed, renumbered or downgraded.

Verification: OpenAPI YAML parses as 3.1.0 with 81 unique operations across 75 paths; the isolated Phase 4 sample has 6 passing unit tests. The existing 51 baseline test cases remain unexecuted.

## What remains before closure

1. Exact action-level validation of the 73 candidate REQ/IF mappings or explicit no-interface classification.
2. Owner review and approval of HUD-ACA-005 as the target academic ERD/data contract; migration planning remains blocked until approval.
3. Formal permission catalogue and scope rules.
4. Product disposition for the registration-review and Excel/CSV import UX gaps.
5. Recovery of `DEC-011..014` original text or retention as explicitly unresolved.
6. Operation-specific OpenAPI schemas and expanded tests after those inputs are approved.

Do not wire the sample into the live FastAPI backend or begin production implementation before the remaining inputs are reviewed.