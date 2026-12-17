# HUD-MVP-01 — Phase One Working Release Scope & Delivery Plan

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-MVP-01 |
| Version | 0.1 |
| Status | PROPOSED DELIVERY BASELINE — owner direction recorded; detailed implementation gates remain |
| Pilot | كلية التنمية البشرية — جامعة أم درمان الإسلامية، مجمع العرضة |
| Initial scale | Fewer than 500 students; one gate |
| Architecture | Modular Monolith backend + separately deployable local Edge Gateway |
| Cost | Zero recurring hosting/service cost unless separately approved |

## 1. Product direction

The first release must be usable, not perfect. It must create accounts, authenticate users, enforce basic role and branch scope, record gate attendance, manage the first gate, and provide essential operational views. Enhancements such as multi-gate orchestration, advanced analytics, complex HA, broad integrations and sophisticated automation are later phases.

"Not perfect" does not mean unsafe. Tenant isolation, authentication, authorization, consent, auditability, event idempotency, backup/restore and device revocation are minimum safety properties, not optional polish.

Build a small working vertical slice end-to-end, then extend it. Avoid implementing isolated infrastructure components that cannot yet be used by a student, supervisor or administrator.

## 2. Phase One scope

### 2.1 Included

- One institution and one pilot branch.
- Students and employees only; no visitors or temporary permits.
- Account creation and sign-in, session expiry/revocation, password recovery/contact verification according to approved policy.
- Canonical User identity separated from institution Membership and Student/Employee records.
- One active selected Membership per request; never combine permissions across memberships.
- Basic role assignment and server-side permission enforcement for:
  - Platform Administrator (platform scope only);
  - Institution/Branch Manager;
  - Doctor (lecture/course operations);
  - Supervisor (authorized gate/manual attendance operations);
  - Student (own profile and permitted own attendance views);
  - Employee (limited self-service according to approved role policy).
- Student admission/import and account linking with review for ambiguous matches; employee accounts invitation-based.
- One registered gate device and one attendance point.
- Local face recognition at the gate, subject to model licensing, consent, liveness and hardware validation.
- Server-authoritative attendance event acceptance, daily ENTRY/EXIT state, per-lecture attendance, duplicate prevention and audit.
- Authorized manual fallback using university card or student number, with reason and actor audit.
- Basic device status, credential rotation/revocation and attendance-point management.
- Offline event queue and idempotent synchronization.
- Basic student/employee lookup, attendance filters and essential PDF/Excel export only if the existing report pipeline is ready; otherwise deliver CSV first and track PDF/XLSX as the next increment.
- Arabic-first interface with RTL, and English support where already available.
- Basic health/status, structured logs and backup/restore runbook.

### 2.2 Explicitly deferred

- Multiple live gates and large device fleets (design for them, do not operate them in Phase One).
- Multi-institution public SaaS onboarding and subscription billing.
- Visitor/temporary access workflows.
- Advanced analytics, predictive features and custom dashboards.
- Complex multi-region HA, automatic failover and production-grade DR automation.
- Full self-service student account creation without admission validation.
- Advanced biometric model optimization or GPU deployment.
- Automated retention deletion until retention periods and legal-hold policy are approved.
- Nonessential notifications and external integrations.
- Production migration or service activation on any paid tier.

### 2.3 Minimum quality bar

- No cross-institution or cross-branch data access.
- No privilege escalation by changing request body, URL, client role label or tenant ID.
- No unauthenticated administrative action.
- No face template/image use without valid consent and approved licensing.
- No duplicate attendance event after retry/offline replay.
- No accepted event when the device is revoked or outside its registered scope.
- No user may edit their own attendance record.
- Sensitive administrative changes are audited.
- Manual attendance is clearly distinguished from face-verified attendance.
- Device/backend failure has a documented manual fallback.

## 3. Current implementation position

Repository review on the feature branch at `d9e784e0fe095948129fb9f8ae2c9227b2d78f36` shows:

- The existing prototype still loads InsightFace in the FastAPI process and has a single-student pickle-based recognition implementation. It is not yet the target local Edge Gateway.
- Gate attendance persistence and device API/offline/manual operations have implementation and PostgreSQL CI evidence on feature branches. They are not merged to `main`, deployed, or connected to a fully active identity/authorization provider.
- The unified identity/bootstrap/RLS work has a PostgreSQL integration proof on its feature branch, but its own documentation states it does not activate effective permissions or authorize production changes.
- The inspected root has no reproducible dependency manifest/lock file.
- Therefore the repository is not yet an end-to-end usable MVP. Feature-level green CI is not the same as a running application or a completed pilot.

## 4. Delivery strategy: one usable vertical slice at a time

### Slice 0 — Reproducible development baseline

- Create a supported Python/dependency manifest and lock.
- Define local development profile, environment variables, safe sample data and test commands.
- Keep SQLite for quick isolated developer tests only where supported; use disposable PostgreSQL CI for PostgreSQL-specific behavior.
- Add a documented one-command local startup path only after the dependency set is reproducible.
- No cloud account or hosting activation.

**Exit:** a clean checkout can install, migrate a disposable database, start the API and pass baseline tests.

### Slice 1 — Accounts and authorization

- Close the remaining identity/bootstrap and Gate B review blockers.
- Finalize the Phase One permission catalogue and role-to-permission assignments.
- Wire the canonical User/Membership/Session resolver to FastAPI dependencies.
- Implement login/logout/session revocation and password lifecycle under the approved auth policy.
- Implement institution/branch scoped account administration.
- Enforce permissions at the server boundary; fail closed if the authorization provider is absent.
- Add tests for cross-branch access, inactive membership, revoked session, wrong role and privilege escalation.

**Exit:** a manager can sign in, create/invite permitted accounts, assign approved roles, and every API route enforces the correct scope.

### Slice 2 — Student and employee records

- Import/admit students with preview, duplicate detection and row-level errors.
- Link accounts to student/employee records without name-only account merging.
- Allow students to view only permitted own data.
- Allow staff to view/manage only their authorized institution/branch records.

**Exit:** a pilot administrator can populate the initial roster and resolve exceptions safely.

### Slice 3 — One-gate attendance without face recognition dependency

- Configure one attendance point and one registered device.
- Connect the device API to the trusted identity/authorization provider.
- Record ENTRY/EXIT with stable event IDs and server-derived scope.
- Enable authorized manual verification as a safe fallback.
- Add basic daily attendance and current inside/outside view.
- Test replay, concurrent events, revocation and audit atomicity.

**Exit:** the institution can reliably record and inspect gate attendance even before local biometric recognition is enabled.

### Slice 4 — Local Edge Gateway recognition

- Resolve the InsightFace/model/liveness licensing gate.
- Benchmark the existing laptop; select a supported Python/native dependency set.
- Implement a separate local gateway process using a versioned device/event contract.
- Protect local template cache and apply consent/freshness/revocation rules.
- Synchronize events idempotently to the backend.
- Keep manual fallback available.

**Exit:** one gate can perform locally validated recognition and produce server-accepted attendance events under controlled pilot conditions.

### Slice 5 — Lecture attendance and essential reports

- Apply accepted scheduling and grace-period rules.
- Record lecture attendance independently from daily gate ENTRY/EXIT.
- Do not create lecture checkout records.
- Do not mark absence automatically at lecture start; wait until lecture end/closure.
- Provide essential filters and reports for authorized roles.

**Exit:** the pilot can use both daily gate attendance and per-lecture attendance correctly.

### Slice 6 — Pilot readiness

- Verify HTTPS, secrets, backup/restore, audit, retention hold behavior, monitoring and incident response.
- Validate the free-hosting limitations and ensure no resource can create an unapproved charge.
- Close the independent witness and authority requirements before any deployment that claims those guarantees.
- Use test identities first; real student data only after institutional/privacy approvals and security gates.

**Exit:** a controlled pilot approval package with measured performance, known limitations, rollback and support procedures.

## 5. Architecture and future expansion rules

- Keep the accepted Modular Monolith; do not introduce microservices for Phase One.
- Keep domain modules separated: identity, authorization, organization, student/employee registry, attendance, devices, biometric enrollment, audit, reporting and operations.
- Edge Gateway communicates through a versioned API contract; it never connects directly to the application database.
- Use stable IDs and explicit organization/branch/device scope.
- Use additive migrations; never silently rewrite existing attendance history.
- Keep event ledger authoritative and state/reporting projections rebuildable.
- Make device enrollment, revocation and model/cache updates independently manageable per device.
- Version API and edge event schema.
- Preserve a migration path from one gate to multiple gates and from one pilot branch to additional branches.
- Do not use future scale as an excuse to delay the first working vertical slice.

## 6. Governance and implementation boundaries

- Draft PRs remain unmerged until their stated gates and reviews are complete.
- Passing CI proves only the tested contracts and environment; it does not prove local Windows operation, real camera behavior, institutional readiness or production security.
- No production database DDL, grants, RLS, auth activation, deployment, paid service, account creation or payment method is changed by this plan.
- Any unresolved decision that changes identity authority, biometric processing, data retention, hosting cost or production trust boundary must be raised before implementation.
- Development implementation may proceed on isolated feature branches once the corresponding contract and security gate is clear.

## 7. First execution queue

1. Complete HUD-EDGE-01 laptop environment inventory and compatibility/performance baseline.
2. Create reproducible dependency manifest and lock, resolving supported Python version and model license.
3. Reconcile the current feature-branch graph so the identity and gate attendance slices have one reviewable integration path.
4. Close the identity/authorization blockers needed to connect gate admin endpoints.
5. Build the first end-to-end non-biometric gate attendance path with login, roles, device authentication, manual fallback and audit.
6. Add local Edge Gateway recognition only after licensing and local benchmark pass.
7. Complete lecture attendance and essential reporting.
8. Prepare the one-branch controlled pilot readiness checklist.

## 8. Acceptance statement

Phase One is accepted when a real pilot operator can authenticate, manage authorized accounts/roles, maintain the initial student roster, operate one gate, record and review daily and lecture attendance, use a documented manual fallback, recover from a temporary network outage, and produce essential reports—with tenant isolation, audit, device revocation and consent safeguards verified.

This is a working first release, not a claim of perfect scale, HA, or production-grade DR.
