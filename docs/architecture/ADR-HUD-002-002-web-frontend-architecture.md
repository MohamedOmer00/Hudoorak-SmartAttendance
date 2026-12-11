# ADR-HUD-002-002 — Web Frontend Architecture

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Decision ID | ADR-HUD-002-002 |
| Phase | HUD-02 — Engineering Architecture |
| Task | HUD-02.4 |
| Version | 1.0 |
| Status | ACCEPTED |
| Decision date | 2026-12-11 |
| Related decision | ADR-HUD-002-001 — Modular Monolith |

## 1. Context

Hudoorak requires a browser-based interface for platform administrators, institution administrators, branch administrators, doctors, supervisors, and students. The web application must consume the existing and evolving FastAPI backend without bypassing backend authentication, authorization, or institution/branch isolation.

The first pilot is limited to the Human Development College, Omdurman Islamic University, Al-Arda campus. The frontend architecture must also allow later institutional expansion without creating role-specific applications.

## 2. Decision

Adopt a separate React + TypeScript web frontend, built with Vite, and organized by business feature. Keep the backend as a Python + FastAPI Modular Monolith as established by ADR-HUD-002-001.

The browser communicates with the backend through the versioned REST API. It must never connect directly to the database or hold database credentials.

## 3. Technology decisions

| Concern | Decision | Notes |
|---|---|---|
| UI framework | React | Browser-based application |
| Language | TypeScript | Strict type checking |
| Build and development | Vite | Separate frontend workspace |
| Routing | React Router | Protected route layouts; route visibility is not authorization |
| Server-state | TanStack Query | Fetching, caching, invalidation, retries |
| Local UI state | React state and context where appropriate | Keep transient UI state local |
| Forms | React Hook Form | Form state and validation integration |
| Schema validation | Zod | Client feedback; backend remains authoritative |
| Styling | Tailwind CSS | Utility-based styling |
| UI primitives | shadcn/ui where suitable | Accessible, editable components; avoid locking business logic into the library |
| Localization | i18next and browser/document direction support | Arabic and English, RTL and LTR |
| API types | Generated from FastAPI OpenAPI | Do not hand-maintain duplicate DTO definitions |
| Unit/component tests | Vitest and React Testing Library | Isolated and component behavior |
| End-to-end tests | Playwright | Critical user journeys |
| Accessibility checks | axe-core plus manual keyboard/screen-reader checks | Target WCAG 2.2 AA |

### Version policy

This ADR approves technology choices, not immutable patch versions. During frontend bootstrap, select currently supported stable releases that are mutually compatible, pin exact versions in package.json and the lockfile, use an active Node.js LTS release, and record the compatibility check in the implementation PR. Do not treat version numbers mentioned in planning discussions as installed or tested dependencies.

## 4. Frontend architecture

Use feature-based organization with explicit separation of application shell, route definitions, reusable UI, API infrastructure, and business features.

Suggested initial structure:

```text
frontend/
├── public/
├── src/
│   ├── app/
│   │   ├── providers/
│   │   ├── router/
│   │   └── bootstrap/
│   ├── layouts/
│   │   ├── public/
│   │   └── authenticated/
│   ├── features/
│   │   ├── auth/
│   │   ├── dashboard/
│   │   ├── organizations/
│   │   ├── academic/
│   │   ├── scheduling/
│   │   ├── attendance/
│   │   ├── devices/
│   │   ├── biometric/
│   │   ├── reports/
│   │   ├── notifications/
│   │   ├── audit/
│   │   ├── support/
│   │   └── subscriptions/
│   ├── shared/
│   │   ├── api/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── schemas/
│   │   ├── types/
│   │   └── utilities/
│   ├── i18n/
│   ├── styles/
│   └── test/
├── package.json
├── lockfile
├── tsconfig.json
└── vite.config.ts
```

The structure is a target design. It must be introduced incrementally when the frontend is built; it does not imply that these files already exist.

## 5. Routing and role-aware navigation

Use one authenticated application shell and permission-aware navigation. The six user-facing role groups are:

- Platform administrator
- Institution administrator
- Branch administrator
- Doctor
- Supervisor
- Student

A user may have more than one membership or role context. The active organization, branch, and membership context must be explicit in the UI where applicable.

The frontend may hide links and actions that the current user cannot use, but every request and resource access must still be authorized by the backend. Client-side guards are usability controls only.

## 6. API contract and data handling

- Base path: `/api/v1/`.
- Transport: HTTPS in production.
- Payload format: JSON unless an endpoint explicitly requires a file upload.
- API contract source: FastAPI-generated OpenAPI specification.
- Generate TypeScript API types from the OpenAPI document in a repeatable build/development command.
- Keep request/response schemas aligned with backend contracts.
- Use a consistent error representation based on RFC 9457 where adopted by the backend.
- Represent instants with an explicit timezone, normally ISO 8601 timestamps; render them using the institution's configured timezone.
- Do not use frontend-calculated permissions or attendance decisions as authoritative records.

## 7. Authentication and security boundaries

The target browser session approach is secure, HttpOnly cookies with Secure and appropriate SameSite settings, with CSRF protection for state-changing requests. The exact cookie/session implementation is owned by the backend identity and security tasks and must be verified before production.

The frontend must:
- Never store passwords, face images, face embeddings, or long-lived bearer credentials in localStorage.
- Avoid logging personal, attendance, authentication, or biometric data.
- Treat organization and branch identifiers received from the browser as untrusted input.
- Handle 401, 403, session expiry, rate-limit responses, and temporary backend unavailability consistently.
- Avoid exposing whether a hidden cross-tenant resource exists.
- Keep secrets and service credentials out of browser bundles.

Backend authorization and tenant isolation remain authoritative.

## 8. Deployment topology

Production requests follow this path:

1. Browser requests the web application over HTTPS.
2. Reverse proxy / TLS termination serves frontend static assets.
3. Requests under `/api/v1/*` are routed to FastAPI.
4. FastAPI applies authentication, authorization, tenant isolation, and business rules.
5. Backend modules access persistence through backend infrastructure.
6. Notifications and other external provider calls are processed outside the browser; where appropriate, use the backend transactional outbox design.

The browser has no direct database connection. SPA routes must be configured to return the frontend entry document on direct navigation and refresh.

## 9. User experience and accessibility

- Arabic is the initial/default interface language; English is also supported.
- Support RTL and LTR at document, layout, and component levels.
- Responsive layouts: phone, tablet, and desktop.
- Target WCAG 2.2 AA.
- Provide loading, empty, error/retry, offline, unauthenticated, and access-denied states.
- All essential workflows must be operable by keyboard and have visible focus.
- Do not communicate state by color alone; labels and semantic cues are required.
- Respect zoom, reflow, touch target, contrast, and screen-reader semantics.

## 10. Offline boundary

The approved offline attendance queue belongs to trusted attendance devices and the synchronization subsystem defined in HUD-02.3. The browser frontend may show connection state and retry safe read operations, but it must not create a second authoritative attendance queue or fabricate attendance timestamps.

Any later browser-based offline capability requires a separate threat model, product decision, and synchronization contract.

## 11. Testing and acceptance

Frontend implementation is accepted only when the following are demonstrated:

1. Public and authenticated routes render and refresh correctly.
2. The six role groups receive the correct navigation for their active membership.
3. Backend authorization denies forbidden actions even if a user manually calls the API or changes browser state.
4. Organization and branch data are not exposed across tenant boundaries.
5. API types are generated from the backend OpenAPI contract and remain compatible.
6. Arabic/English switching updates language and direction correctly.
7. Responsive behavior is verified at phone, tablet, and desktop widths.
8. Loading, empty, 401, 403, 409, 422, 429, 5xx, timeout, and offline states behave consistently.
9. Critical paths pass automated end-to-end tests.
10. Accessibility automation and manual keyboard checks meet the agreed WCAG 2.2 AA target.

These are acceptance criteria for future implementation. This ADR does not claim that frontend code or tests have already been implemented or executed.

## 12. Consequences

### Positive
- Clear separation between browser presentation and backend business rules.
- Shared frontend application for all roles with contextual navigation.
- Typed API boundary reduces request/response drift.
- Feature-based organization supports gradual growth.
- Frontend can be deployed independently while preserving a single backend Modular Monolith.

### Trade-offs
- Frontend and backend require a coordinated API contract and compatibility checks.
- Generated API types must be refreshed when OpenAPI changes.
- Client-side permission checks improve UX but cannot replace backend controls.
- Accessibility, responsive behavior, and multiple locale directions increase UI testing requirements.

## 13. Out of scope / deferred

- Exact package patch versions and lockfile.
- Final production hosting provider and domain topology.
- Final backend session implementation details.
- Full visual design system tokens and branded component library.
- Browser-based offline attendance capture.
- Android UI architecture; it will be handled in its dedicated mobile phase.

## 14. Related Figma diagrams

Figma FigJam file: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

Reviewed HUD-02.4 diagrams:
- Frontend Architecture Overview
- Role-based Web Navigation
- Frontend Project Structure
- OpenAPI Contract Lifecycle
- Deployment and API Topology (Reviewed v1.1)
- Global UI States (Reviewed v1.1)
- Accessibility and Responsive Acceptance (Reviewed v1.1)

Older deployment, UI-state, and accessibility diagrams were marked SUPERSEDED; use the reviewed v1.1 diagrams.

## 15. Approval

Status: ACCEPTED for architecture and design.

Approval does not mean frontend dependencies have been installed, source files have been created, API endpoints are complete, or deployment has been performed.
