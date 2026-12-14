# HUD-ADR-UI-001 — Responsive Role Workspaces and Version 1 Product Shell

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Status | ACCEPTED — PRODUCT/UI ARCHITECTURE DECISION |
| Decision date | 2026-12-14 |
| Scope | Version 1 product shell, role workspaces, responsive behavior and implementation direction |
| Related baselines | HUD-SRS-001 v1.0; HUD-03 screen inventory; ADR-HUD-002-001; ADR-HUD-002-002; runtime ADR-HUD-002-003 |

## 1. Decision

The owner accepts one responsive web application with a shared application shell, role- and permission-aware workspaces, a central backend, and a central production database. The product will not be split into three independent applications or three independent databases for the first release.

The first-release primary workspaces are:
1. Student workspace.
2. Doctor workspace.
3. Institution administration workspace.

The product also includes:
- A Supervisor operational workspace for gate monitoring, manual verification, exceptions, devices and synchronization.
- A separate Platform Administrator workspace for platform-level institution, subscription, user and system operations.

These are workspaces within one product, not permission bundles. Actual navigation and actions are determined by server-authorized grants and active institution/branch context. A role label or hidden menu item is never authorization.

## 2. Responsive device strategy

The application must adapt to phone, tablet and desktop/laptop widths. Reference design viewports are:
- Phone: 390 × 844.
- Tablet: 834 × 1194.
- Desktop: 1440 × 960.

These are test/design reference viewports, not supported-device limits. Layouts must reflow rather than merely scale down. Wide administrative tables must use an intentional narrow-screen pattern such as responsive columns, row cards or contained horizontal scrolling. Essential student and operational workflows remain usable on phones. Complex administration and reporting may be optimized for wider screens without falsely claiming every administrative operation is equally convenient on a phone.

Primary usage emphasis:
- Student: phone-first.
- Doctor: tablet/desktop, with a usable mobile subset.
- Institution administration: desktop-first, responsive tablet and phone access for essential tasks.
- Supervisor: tablet/desktop operational workspace with mobile access for essential monitoring and exception tasks.
- Platform administration: desktop-first, with responsive access for essential oversight.

## 3. Technical implementation direction

The accepted technical direction remains:
- Frontend: React + TypeScript, Vite, feature-based modules.
- Backend: Python + FastAPI modular monolith.
- API boundary: versioned HTTP API, target prefix `/api/v1/`, with generated frontend types from the approved OpenAPI contract.
- Database: PostgreSQL for the pilot/production target. Existing SQLite remains prototype/local-test data and is not silently migrated or repurposed by this decision.
- Authorization: server-side authentication, authorization and tenant/branch scope enforcement. Frontend route guards and menu filtering are user-experience controls only.
- AI inference: separate private process/container as defined by the runtime architecture.

The frontend must never connect directly to the database. All reads and writes pass through backend APIs. A successful UI action is shown only after the backend confirms the operation and its persistence result.

## 4. Identity and workspace behavior

A user has one global account and may have one or more institution/branch memberships. Workspace selection is derived from the authenticated user's active, verified memberships and actual grants. The client cannot choose an arbitrary user ID, role, institution or branch to obtain access.

A common authenticated application shell is preferred over duplicating the entire application for every role. Workspace navigation is filtered by effective grants, but every protected API independently enforces authorization and scope.

The Supervisor and Platform Administrator workspaces remain distinct from Institution Administration:
- Supervisor permissions are operational and limited to assigned gate/device/exception tasks.
- Platform Administrator permissions are platform-scoped and must not imply access to institution attendance or biometric data by default.
- Institution administrators remain institution-scoped and cannot gain platform-wide authority from UI visibility.

## 5. Design and implementation boundary

This decision approves the product and responsive architecture direction. It does not claim that the Figma screens are connected to a database, that React pages/routes have been implemented, or that production APIs and identity services are operational.

Existing Figma frames are design artifacts. Each screen must still be reconciled with:
1. Actor and active scope.
2. User actions and states.
3. Approved API operation/interface identifiers.
4. Requirements and acceptance criteria.
5. Required permissions and security decisions.
6. Data read/write boundaries.
7. Unit, integration, end-to-end and accessibility tests as applicable.
8. Phone, tablet and desktop responsive behavior.

No new production route, permission grant, database schema or migration is authorized merely by this decision.

## 6. Verification and acceptance gates

Before a screen is marked implementation-ready:
- Every visible action maps to an approved backend operation or is explicitly marked non-interactive.
- Every operation maps to canonical requirements and acceptance tests.
- Authorization and tenant/branch scope are enforced by the backend.
- Loading, empty, validation, unauthenticated, forbidden, not-found, conflict, rate-limit, network-loss and server-error states are designed.
- Arabic RTL and English LTR are supported.
- Responsive behavior is reviewed at the reference phone, tablet and desktop viewports.
- Accessibility is assessed against the project WCAG 2.2 AA target.
- No UI state claims success before server confirmation.

Before version 1 pilot activation, the applicable identity, data, privacy, infrastructure, security and operational gates must also pass. This ADR does not close AUTH-OPEN decisions or RG-03/04/05/06/07/08.

## 7. Owner acceptance

The owner accepted this direction on 2026-12-14:
- One responsive web product, not three separate applications.
- Three primary workspaces: Student, Doctor and Institution Administrator.
- A distinct Supervisor operational workspace.
- A separate Platform Administrator workspace.
- One backend and central production database, with frontend access only through APIs.
- Phone, tablet and desktop support, with role-appropriate optimization.

This is an accepted architecture/product decision. Screen-by-screen responsive design, API mapping, implementation and runtime verification remain separate work items.
