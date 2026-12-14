# HUD-BE-04.32 — RG-07 Gate Attendance Identity Authorizer Integration Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-07 / AUTH-OPEN-12 |
| Version | 0.1 |
| Status | INTEGRATION DESIGN RECOMMENDATION — AUTHORIZATION ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Existing implementation | Gate Attendance PR #1 / feature/hudoorak-gate-attendance-core |
| Related contracts | AttendanceAdminPrincipal, AuthorizationPort, Gate Attendance administration API |
| Implementation boundary | No resolver, permission, runtime wiring, route or deployment configuration changed |

## 1. Existing Gate Attendance authorization boundary — verified code facts

The current Gate Attendance API defines an immutable AttendanceAdminPrincipal containing:
- user_id as a server-resolved User reference;
- organization_id as the legacy INTEGER Organization key;
- branch_id as the legacy INTEGER Branch key;
- permissions as a set of permission strings.

The administrative dependency:
- reads app.state.attendance_admin_authorizer;
- returns HTTP 503 if the trusted resolver is not configured;
- awaits the resolver if it is asynchronous;
- requires the returned object to be an AttendanceAdminPrincipal;
- returns 401 if a trusted principal is not established;
- checks the exact route-declared permission and returns 403 if absent;
- rejects incomplete organization/branch scope;
- never constructs the principal from request-body identity or scope values.

Current route-declared permission strings on Gate Attendance branch are:
- attendance.points.manage;
- attendance.devices.manage;
- attendance.gate.manual;
- attendance.gate.correct;
- retention.holds.manage.

The current route schema annotates these with x-authz scope descriptions. The Identity/Membership/Role provider is not wired. Therefore the routes remain fail-closed with HTTP 503 when no trusted resolver is configured.

The device-originated event endpoints use a separate DeviceAuthenticatorPort and DevicePrincipal. Machine/device authentication is not a human administrator session and must not be routed through AttendanceAdminPrincipal.

## 2. Recommended integration boundary

Implement the future Identity adapter at the application/API boundary, not inside each Gate Attendance route.

Recommended flow per administrative request:
1. FastAPI resolves the authenticated session from the approved server-side session store.
2. IdentityContextPort resolves the authenticated global User and exactly one selected current Membership context.
3. The repository resolves the Membership's Organization and Branch to trusted legacy INTEGER keys using the approved public-reference mapping where necessary.
4. The adapter asks AuthorizationPort to evaluate the exact route permission against the User, Membership, resource scope and current approved policy version.
5. Only after a positive authorization decision does the adapter construct an ephemeral AttendanceAdminPrincipal for the current request.
6. The existing _require_admin_permission dependency validates the expected principal type, required permission and complete branch scope.
7. The Gate Attendance application service performs the operation under its existing PostgreSQL UnitOfWork and atomic audit boundary.
8. The adapter does not persist a permission snapshot in the browser, request body or untrusted client storage.

The resolver must be server-side and freshly evaluated for every protected request. It must not accept:
- actor/user ID from request body or query;
- organization or branch from request body as authority;
- client-provided permission lists or role labels;
- a cached role title or Figma screen state as proof;
- a device bearer token as a human administrator identity.

## 3. AuthorizationPort mapping

The accepted identity port contract is:
- require(principal, permission_key, scope) → AuthorizationDecision;
- can_delegate(grantor, permission_set, scope) → AuthorizationDecision.

The Gate Attendance adapter should call the same trusted policy source rather than create a second permission engine.

Recommended mapping:

| Gate Attendance route family | Exact permission check | Required resource context |
|---|---|---|
| Attendance point creation | attendance.points.manage | Current institution + selected Branch context |
| Device issue/rotate/revoke | attendance.devices.manage | Current institution + exact selected Branch |
| Manual gate event | attendance.gate.manual | Current institution + selected Branch; acting staff identity |
| Gate-state correction | attendance.gate.correct | Current institution + selected Branch; fresh step-up candidate |
| Retention hold place/release | retention.holds.manage | Current institution + selected Branch; approved record target scope |

These strings are existing Gate Attendance route declarations, not newly approved Identity permission keys. The final identity permission registry must explicitly map them to canonical policy definitions and approved role/delegation behavior before a real authorizer can return ALLOW.

## 4. Membership and scope rules

For the current Gate Attendance administrative routes:
- the existing AttendanceAdminPrincipal requires both organization_id and branch_id;
- the selected Membership must be Branch-scoped for that exact branch, or an explicitly approved Organization Membership context must select that branch through a separately authorized branch-context policy;
- no implicit Branch access is granted merely because a User has an Organization Membership;
- the User's other unselected Branch Memberships do not contribute permissions;
- a Branch Membership cannot administer a sibling Branch;
- the Branch must belong to the same Organization in the trusted database relationship;
- User, Membership, Branch and Organization current state is checked on every request.

This preserves the existing API's branch-required scope. If a future product requirement allows an institution-level manager to act on multiple branches, the request must explicitly select and validate a branch context or use a separately designed institution-wide operation. Do not broaden the existing principal or route behavior silently.

## 5. Fail-closed error mapping

| Condition | Required behavior | Reason |
|---|---|---|
| No authorizer / policy service not configured | 503, as existing behavior | The service cannot safely decide authorization |
| No authenticated User/session | 401 | No trusted principal exists |
| Membership missing, suspended, ended or not owned by User | Deny; return non-enumerating scope-safe error | Client cannot select another User's Membership |
| Permission definition missing, Draft, retired or unknown | Deny | Deny by default |
| Required permission not held in the selected Membership scope | 403 | Authentication does not imply authorization |
| Organization/Branch scope incomplete or inconsistent | 403 or non-enumerating not-found based on endpoint contract | Prevent cross-tenant access |
| Revocation/policy state unavailable | Fail closed; safe unavailable response | No stale allow fallback |
| Audit write fails for a state-changing operation | Roll back business operation and return safe failure | Preserve atomic audit invariant |
| User supplies actor/scope/permission in request body | Ignore only if schema explicitly defines non-authoritative selection; otherwise reject validation | Prevent authority spoofing |

The API must not leak another institution's or branch's record existence when applying the not-found policy.

## 6. Session, step-up and revocation consistency

The adapter depends on AUTH-OPEN-01/14/16:
- server-side revocable sessions;
- secure cookie/CSRF/origin and proxy trust;
- immediate revocation or an explicitly accepted maximum stale authorization window.

It also depends on AUTH-OPEN-02/03:
- managers and sensitive operations require MFA;
- sensitive route permission metadata must trigger a fresh operation-bound step-up before the operation executes.

Recommended step-up candidates:
- gate-state correction;
- manual attendance recording where it materially changes official attendance;
- device credential issue/rotation/revocation;
- legal-hold placement/release;
- bulk or cross-branch attendance export if later added.

No step-up flag is implemented by this proposal. The final sensitive-operation catalogue must map each affected route to the approved MFA policy.

A permission or Membership revocation must be visible to the next protected request under the approved consistency guarantee. A stale process-local permission snapshot cannot keep a revoked grant effective.

## 7. Transaction boundary and race conditions

The current Gate Attendance operations already transact attendance/business state and audit evidence in PostgreSQL. The identity adapter must preserve this behavior.

Required integration guarantees:
- authorization is evaluated immediately before the application operation;
- the principal carries only trusted server-derived identifiers and approved scope;
- where revocation races can affect a high-impact operation, policy/Membership version or lock/recheck is required within the same transaction boundary before commit;
- do not hold database row locks during slow MFA or external provider calls;
- a denial has no business side effects;
- business/audit failure rolls back both;
- no fake authorization adapter is ever registered in a deployed environment.

The exact transaction/version coordination design must be proven through PostgreSQL concurrency tests before claiming instantaneous revocation.

## 8. Separate machine identity from human authorization

Device-originated attendance uses:
- device-specific bearer proof;
- DeviceAuthenticatorPort;
- DevicePrincipal with server-derived Organization, Branch, AttendancePoint and allowed event types.

This is a separate machine identity trust domain. It does not:
- authenticate a human administrator;
- confer an institution role;
- populate AttendanceAdminPrincipal;
- authorize point/device administration;
- substitute for User/Membership/RBAC.

A compromised device credential must be revoked through device lifecycle controls. It must not be usable to call protected human admin endpoints.

## 9. Traceability to existing routes, screens and tests

| Route family/action | Existing screen/system surface | Requirement/security links | Required integration evidence |
|---|---|---|---|
| Points/devices administration | HUD-03.17 / branch administration and Gate Attendance admin screens | Gate Attendance requirements; AUTH-OPEN-12; AUTH-OPEN-01/14 | Exact permission, branch scope, 401/403/503 and cross-tenant tests |
| Manual gate event | Supervisor/authorized staff operational flow | Attendance/manual verification requirements; AUTH-OPEN-12; MFA-sensitive catalogue | Actor identity, reason, verification method, audit atomicity |
| Gate-state correction | Authorized attendance correction flow | Attendance correction/audit requirements; AUTH-OPEN-12; step-up policy | Independent authority, previous/new state, rollback on audit failure |
| Retention hold | Legal/retention operational flow | HUD-FR-AUD-002 and retention requirements; AUTH-OPEN-12; AUD-ERD-02 | Branch-only scope, hold/release authority, atomic audit |
| Device-originated gate event | Machine/device API | Device credential and attendance event contracts | Device proof and scope tests, never human RBAC |
| Future platform/global audit | Platform Admin workspace only after approval | AUTH-OPEN-12; AUD-ERD-01/02 | Separate platform policy and scope; no current route authority |

No new API route or canonical IF ID is created by this proposal.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| GATE-AUTH-T01 | Missing app.state.attendance_admin_authorizer continues to return 503 |
| GATE-AUTH-T02 | Unauthenticated request returns 401 |
| GATE-AUTH-T03 | Resolver cannot be constructed from request-body actor/tenant/branch/permissions |
| GATE-AUTH-T04 | Resolver returns only server-authenticated User and current Membership context |
| GATE-AUTH-T05 | Exact route permission is checked for every administrative request |
| GATE-AUTH-T06 | Unknown/Draft permission fails closed |
| GATE-AUTH-T07 | Branch Membership cannot operate on sibling Branch |
| GATE-AUTH-T08 | Organization Membership cannot implicitly broaden to all branches |
| GATE-AUTH-T09 | A User's unselected Memberships do not contribute permissions |
| GATE-AUTH-T10 | Cross-Organization Branch resolution is denied |
| GATE-AUTH-T11 | Suspended/ended Membership blocks protected attendance administration |
| GATE-AUTH-T12 | RoleAssignment/delegation revocation is honored on the next request under approved consistency policy |
| GATE-AUTH-T13 | Sensitive gate operations require approved MFA step-up |
| GATE-AUTH-T14 | Device bearer proof cannot authenticate as AttendanceAdminPrincipal |
| GATE-AUTH-T15 | Admin principal cannot be created by a device token |
| GATE-AUTH-T16 | Authorization policy outage fails closed with safe error behavior |
| GATE-AUTH-T17 | Authorization denial produces no attendance/device/hold state mutation |
| GATE-AUTH-T18 | Audit failure rolls back attendance/device/hold business mutation |
| GATE-AUTH-T19 | Revocation racing a high-impact mutation cannot leave unauthorized state committed |
| GATE-AUTH-T20 | Existing Gate Attendance PostgreSQL tests still pass after identity adapter wiring |
| GATE-AUTH-T21 | No fake/allow-all authorizer is registered in production deployment configuration |

These are proposal-local obligations, not canonical AC IDs and not executed.

## 11. Implementation sequencing after approvals

1. Approve AUTH-OPEN-12 permission catalogue, role mappings, assignment and delegation governance.
2. Approve AUTH-OPEN-01/14/16 session/revocation/browser boundary and AUTH-OPEN-02/03 sensitive-operation MFA policy.
3. Implement the identity AuthorizationPort real provider and trusted IdentityContext resolver in a separate feature slice.
4. Implement a narrow Gate Attendance adapter that converts an approved authorization decision into the existing AttendanceAdminPrincipal for the current request.
5. Keep the resolver absent/unconfigured until every dependency is available; never inject a fake.
6. Add PostgreSQL integration tests for every route and negative/cross-tenant/revocation/failure case.
7. Verify exact commit CI before enabling administrative routes in the pilot.
8. Only then consider deployment activation through a separately reviewed release gate.

## 12. Review conclusion

**RECOMMEND A NARROW SERVER-SIDE IDENTITY ADAPTER THAT FEEDS THE EXISTING FAIL-CLOSED ATTENDANCE ADMIN DEPENDENCY; KEEP DEVICE IDENTITY SEPARATE.**

This reuses the existing route boundary rather than implementing a second authorization system. It preserves branch scope, trusted principal construction, atomic audit and device separation. AUTH-OPEN-12 and the related session/MFA policies remain open; no runtime wiring, role grant or administrative route activation is authorized.
