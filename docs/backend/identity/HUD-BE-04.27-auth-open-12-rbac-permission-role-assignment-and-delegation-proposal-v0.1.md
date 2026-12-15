# HUD-BE-04.27 — AUTH-OPEN-12 RBAC, Permission, Role Assignment and Delegation Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-07 / AUTH-OPEN-12 |
| Version | 0.2 |
| Status | SECURITY / PRODUCT DESIGN RECOMMENDATION — FORMAL ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Baselines | HUD-SRS-001 v1.0; HUD-BE-03.1..03.5; HUD-BE-03.4 AuthorizationPort |
| Existing contract | HUD-BE-03.2 OpenAPI 3.1 — 34 operations / 22 logical interfaces |
| Implementation boundary | No permission keys, role mappings, grants, ORM, route or runtime policy are approved by this proposal |

## 1. Purpose and current security boundary

AUTH-OPEN-12 is the critical unresolved decision for the Hudoorak identity and administration boundary. The HUD-03.18 permission matrix is Draft/non-operational. The accepted OpenAPI includes role-template, permission-matrix, assignment and delegation operations, but x-authz and/or x-required-permission remain TBD for effective security-sensitive actions.

This proposal recommends an authorization model and governance workflow without inventing:
- canonical permission keys;
- final role names or role-to-permission mappings;
- platform or institution administrative grants;
- effective role assignment;
- delegation eligibility lists or maximum expiry;
- reviewer, HR, legal-hold or support permissions.

**Until AUTH-OPEN-12 is formally approved and implemented, all effective authorization decisions must fail closed.** Role labels, Figma matrix cells, user-selected scope, a successful login, or the existence of a Membership do not grant permission.

## 2. Recommended authorization model

Use **Membership-bound RBAC with server-evaluated resource and relationship scope checks**.

This means:
- A role template groups a reviewed set of permission definitions.
- A RoleAssignment attaches an approved role-template version to one specific Membership.
- The Membership defines the maximum institution/branch context in which that assignment may be used.
- The server evaluates the authenticated User, one current selected Membership, the active RoleAssignment/Delegation set, requested operation, target resource scope, current policy state and any required authentication assurance.
- Resource and relationship conditions remain part of authorization. A role label by itself is not enough to decide access.

This is not an approval to implement a complete ABAC/ReBAC engine. The recommendation is to retain the project's current RoleAssignment/AuthorizationPort concepts while ensuring that tenant, branch, resource relationship and action-specific checks are mandatory.

### 2.1 Authorization is distinct from authentication

Authentication answers: “Which User/session is making this request?”

Authorization answers: “May this authenticated User perform this exact operation on this exact resource, within this exact scope, under the current policy?”

A valid authenticated session does not authorize every endpoint. A manager label or role-template name must never be used as a substitute for a server-side permission check.

### 2.2 One selected Membership context per request

Align with HUD-BE-04.16:
- The User may have more than one current Organization/Branch Membership.
- A protected request is evaluated against exactly one selected, server-revalidated Membership context.
- Permissions are not implicitly combined across unselected Memberships.
- The context is loaded from the server-side session/identity state and rechecked for ownership, status, organization, branch and revocation.
- A browser-supplied membership_id, organization_id, branch_id, role label or permission list is only untrusted input and can never establish authority.

If a User needs to act within another Membership context, the User must explicitly select that context through the existing approved membership-context operation. A new login or context selection does not create additional rights.

## 3. Scope hierarchy and hard boundaries

Use three separate authority domains:

1. **PLATFORM scope** — platform-wide resources and platform administration.
2. **ORGANIZATION scope** — resources belonging to one institution.
3. **BRANCH scope** — resources belonging to one branch within one institution.

Candidate scope invariants:

| Selected Membership | Permitted assignment scope | Hard boundary |
|---|---|---|
| Organization Membership | Organization scope; any branch-level assignment only if a separately approved policy explicitly permits narrowing it | No other Organization and no implicit Platform authority |
| Branch Membership | The exact Branch attached to that Membership | No sibling Branch, no Organization-wide administration, no Platform authority |
| Platform principal/context | Platform scope only for approved platform resources | Platform context does not automatically provide institutional student/attendance access |

A role assignment scope must never be broader than the Membership scope. A branch assignment must carry the exact same organization and branch relationship as the target Membership.

**Recommended default:** do not implement implicit downward inheritance from Organization scope into every Branch. If the institution needs an Organization-scoped permission to cover child Branch resources, that behavior must be explicitly defined per permission and tested. It must not emerge from a generic “organization admin” role label.

The database must enforce tenant/branch relationships through the composite foreign keys proposed in HUD-BE-04.10. Runtime authorization must still validate scope on every request; a valid UUID or foreign key is not itself authorization.

## 4. Canonical permission catalogue — proposed governance, not permission names

The permission catalogue should be a versioned, reviewed set of immutable permission definitions. This proposal does not create canonical permission keys.

Each approved permission definition should document at least:

| Attribute | Required meaning |
|---|---|
| Permission identifier | Canonical immutable key assigned through formal registry/change control |
| Display name/description | Human-readable purpose; not used as a security decision |
| Resource type | Exact protected object or action family |
| Action | Read, create, update, decide, revoke, export, administer or another precisely defined action |
| Allowed scope levels | PLATFORM, ORGANIZATION and/or BRANCH as explicitly approved |
| Resource predicates | Ownership, organization, branch, lifecycle and relationship constraints |
| Sensitive-operation flag | Whether fresh MFA/step-up is required |
| Delegability | Whether this permission may ever be delegated |
| Grantability | Which approved grant-authority policy may assign it |
| Approval rule | Immediate/one-person/independent multi-person approval as approved |
| Audit requirement | Mandatory event type and metadata allowlist |
| Version/status | Draft, approved, retired; only approved version may take effect |
| Effective date | When the permission definition may be used |
| Deprecation/sunset | How existing grants are reviewed or revoked when policy changes |

Permission definitions must be action-specific and resource-specific. Avoid broad permissions such as an unqualified “admin” permission that implicitly grants all functions.

### 4.1 Separate role templates from permission definitions

- A Permission is the atomic authorization capability.
- A RoleTemplate is a reviewed named package of one or more permission references.
- A RoleAssignment attaches an approved RoleTemplate version to one Membership and scope.
- A Delegation is a constrained grant of an explicitly delegable permission subset; it is not a new role.
- A role display label or job title has no authorization effect.

A RoleTemplate version must be immutable once approved. Changing its permission contents creates a new version and requires review. Existing RoleAssignments must retain which approved template version was used so that a later template edit cannot silently expand or reduce existing access.

## 5. Permission evaluation and decision precedence

Recommended server-side decision order:

1. Resolve the trusted authenticated User and current session.
2. Resolve one selected Membership context and verify it belongs to the User and is current.
3. Resolve the exact route/operation and target resource.
4. Derive Organization/Branch/Platform resource scope from trusted server-side data.
5. Load the active approved RoleAssignment and applicable active Delegations for that Membership.
6. Verify the permission is known and its definition/version is APPROVED and effective.
7. Verify assignment scope is not broader than the selected Membership and target resource.
8. Verify resource relationship, lifecycle, ownership and field-level restrictions.
9. Verify any required MFA/step-up and freshness condition.
10. Apply deny-by-default: if any required policy, context, permission, scope, resource attribute, audit dependency or security decision is unknown/unavailable, deny or return the documented safe unavailable response.
11. Record mandatory authorization-sensitive state changes with audit evidence in the same database transaction.

### 5.1 Deny and unknown policy

- A request with no matching approved allow rule is denied.
- An unknown permission key is denied.
- A Draft, retired, expired or unavailable permission definition has no allow effect.
- Client-side route guards improve navigation only; they never grant access.
- No “fallback admin”, role-name inference, default allow, hidden superuser or emergency support bypass is introduced.
- An explicitly approved deny/restriction, where such a policy exists, takes precedence over a grant. No global deny-list is invented by this proposal.

### 5.2 Validate on every request

The backend must enforce authorization on every protected request, even if the React UI hides a button or the user navigated from a previously authorized screen.

For list/query operations, authorization must constrain the database query itself, not merely filter a fully loaded cross-tenant result in the UI. For object operations, re-check target ownership/scope and current Membership state at the operation boundary.

## 6. Role-template lifecycle

Candidate lifecycle states:

- DRAFT — editable proposal; never grants permissions.
- IN_REVIEW — submitted for governance review; no effect.
- APPROVED — immutable version eligible for assignment under policy.
- RETIRED — no new assignments; existing assignments require an explicit transition/review policy.

Rules:
- Draft role templates and permission matrix placeholders are metadata only.
- Approval must identify the approving authority, policy version and audit event.
- Editing an approved template creates a new version; it does not mutate existing assignments.
- Retiring a template does not silently grant an alternate role. The impact on existing assignments must be reviewed and audited.
- Institution templates cannot reference Platform permissions unless a separate cross-domain policy explicitly allows it; recommendation is to prohibit this.

The existing listInstitutionRoleTemplates operation may return only the templates visible to the authorized scope. readInstitutionPermissionMatrix must continue to identify Draft/non-operational status until a formally approved matrix exists.

## 7. Role-assignment governance

The existing assignRoleToMembership operation is a request boundary, not permission to assign arbitrary role/scope.

### 7.1 Required server-side checks

- Requester is authenticated and acting under one current Membership context.
- Requester has an approved capability to administer role assignments for the target scope.
- Target Membership is current and belongs to the requested User/Organization/Branch relationship.
- Requested RoleTemplate version is APPROVED and not retired.
- Requested role scope is equal to or narrower than target Membership scope.
- Each permission in the template is grantable at that scope.
- Requested assignment does not exceed the requester's own assignment authority/grant ceiling.
- The requester cannot assign Platform authority through an institution/branch context.
- No client-supplied actor, organization, branch, permission list, role state or “approved” flag is trusted.
- The assignment and mandatory audit record are committed atomically.

### 7.2 Approval workflow recommendation

Until the institution and security owner approve a privilege-classification matrix, **all new role-assignment requests should remain PENDING and have no effective authorization effect**.

After that matrix is approved, the institution may decide that routine low-risk assignments can become ACTIVE immediately when a grantor has explicit assignment authority, while privileged roles require independent approval. This proposal recommends:
- no self-approval of privileged assignments;
- separation of requester and approver for platform, institution-wide, security, financial/data-export or similarly sensitive grants;
- two-person review for changes that can widen access to many students or staff;
- immediate denial of any assignment whose required policy/approver is unavailable.

This does not create a current approval threshold or role permission.

### 7.3 Assignment state recommendation

Candidate states:

- PENDING — request exists; grants nothing.
- ACTIVE — approved and effective.
- REJECTED — denied by an authorized decision.
- SUSPENDED — temporarily inactive under an approved lifecycle policy.
- EXPIRED — time-bounded assignment reached its approved end.
- REVOKED — explicitly withdrawn by approved authority.

All state transitions must record actor, timestamp, reason where required, target Membership, scope, template/version and audit correlation. No direct state mutation by browser input is permitted.

## 8. Delegation policy

A Delegation is not a Role and must not become an uncontrolled permission transfer.

### 8.1 Delegation ceiling

For any delegation request:

- Requested permission set must be a subset of the grantor's currently held permissions that are explicitly marked delegable.
- Requested scope must be no broader than the grantor's own active assignment and selected Membership scope.
- The grantee Membership must be current and belong to the intended Organization/scope.
- The delegated set cannot include Platform authority when the grantor only holds institutional or branch authority.
- A delegation cannot grant the right to manage roles/delegations unless that exact permission is itself explicitly delegable and approved.
- The permission catalogue's non-delegable default applies to every permission without an explicit approved delegability flag.
- No onward delegation is allowed in the first pilot (recommended) to avoid unbounded delegation chains.
- Delegated permissions automatically expire no later than the grantor's underlying permission/Membership expiration or revocation.
- Delegation cannot outlive the grantor's own authority, selected Membership context, or policy version.

### 8.2 Request and approval lifecycle

Existing API operations:
- requestPermissionDelegation creates a PENDING request and grants no effective permission.
- decidePermissionDelegation records APPROVE/REJECT within the caller's approved authority.
- revokePermissionDelegation revokes an active delegation within approved scope.

Recommended rules:
- requester cannot approve their own delegation request;
- approver must hold a separate approved delegation-approval capability within the exact scope;
- approval recomputes the grantor's current rights at decision time, not merely at request time;
- any change in grantor membership, role assignment, permission version or expiry before approval may invalidate the request;
- a request cannot be changed to broader permissions/scope after approval; submit a new request;
- rejected/revoked/expired delegations cannot be reused or reactivated;
- use idempotency keys for request/decision and safe conflict behavior for repeated decisions.

The accepted API does not define grantee acknowledgment as a separate action. Do not add a new acknowledgement requirement or operation without formal contract change. The institution/security owner must decide whether approval alone activates the delegation or a grantee acknowledgement is required before a future API can be finalized.

### 8.3 Expiry

No numeric delegation maximum is approved. Recommended policy constraints:
- expiry is mandatory for every active delegation;
- expiry must be bounded by the grantor's underlying authority and approved policy maximum;
- caller-supplied expires_at is only a requested value; the server validates/clamps/rejects it under approved policy;
- no indefinite delegation;
- expiry/revocation is checked during every protected request or via an explicitly approved, tested revocation mechanism.

## 9. Platform, institution and branch authority separation

- Platform permissions are maintained in a separate platform authority domain.
- Institution role templates cannot grant platform actions.
- Institution administrators cannot create or approve platform roles/delegations.
- Branch Membership and Branch-scoped assignment cannot expand to another branch or the whole Organization.
- Organization-scoped assignment has no implicit branch-resource inheritance unless a specific permission/resource policy explicitly permits that operation and is approved.
- Platform access to institution data is not automatic; it requires an explicit platform permission, business purpose, scope and audit policy.
- Impersonation/support access is not implied by a platform role. It needs a separate, strongly controlled and auditable design before implementation.

## 10. Separation of duties and privileged operations

Recommend distinct permission categories for:
- role-template administration;
- role assignment request;
- role assignment approval;
- delegation request;
- delegation approval;
- delegation revocation;
- privileged emergency response.

No permission keys are named here.

For privileged grants:
- requester and approver must be distinct people;
- approver must have independent authority and cannot approve beyond their own scope/grant ceiling;
- self-assignment or self-approval of privileged access is prohibited;
- sensitive approval/revocation requires fresh MFA according to the approved AUTH-OPEN-02/03 step-up policy;
- every grant, approval, rejection, expiry and revocation is audited;
- emergency exceptions, if ever allowed, must be time-limited, narrowly scoped, independently reviewed and documented. No emergency bypass is enabled by this proposal.

## 11. Revocation and live request behavior

Authorization state must be current. Recommended behavior:
- Membership suspension/ending blocks every new protected operation in that context.
- RoleAssignment revocation/suspension blocks the affected permissions immediately under the approved session-consistency policy.
- Delegation revocation/expiry blocks subsequent authorization; no stale permission snapshot may keep it effective.
- A role-template version retirement does not silently rewrite a grant; the approved migration/review policy determines whether existing assignments are grandfathered, suspended or revoked.
- If the authorization catalogue, membership context or policy provider is unavailable or Draft, fail closed for protected operations.
- Session and authorization cache invalidation must follow AUTH-OPEN-01/14/16; any cache requires explicit maximum-staleness and revocation tests.
- No UI route guard, local permission list or client-submitted role can override a server denial.

## 12. Audit and transaction boundaries

The following changes require audit evidence:
- create/edit/submit/approve/retire RoleTemplate;
- create/activate/suspend/revoke/expire RoleAssignment;
- request/approve/reject/revoke/expire Delegation;
- attempts denied because of privilege ceiling, cross-scope access or policy unavailability, subject to approved audit volume and privacy policy.

For state-changing grant operations:
- persist assignment/delegation state and required audit evidence in the same PostgreSQL transaction;
- if audit fails, roll back the state transition;
- do not log password, MFA proof, session cookie, CSRF token or invitation secret;
- record target Membership ID, approved scope, template/version, granted permission references and decision outcome only as allowed by the audit metadata policy;
- global/platform operations use the approved AUD-ERD-01 scope; no fake Organization is permitted.

## 13. Traceability to current OpenAPI operations and screens

| Existing operation | REQ / IF | User action / screen | Current state and boundary |
|---|---|---|---|
| listInstitutionRoleTemplates | REQ-022 / IF-RBAC-001 | View available role templates / HUD-03.18 | Metadata only; only approved templates are eligible for assignment |
| readInstitutionPermissionMatrix | REQ-023 / IF-RBAC-002 | View role-permission matrix / HUD-03.18 | Existing contract says Draft/non-operational; placeholder cells have no authorization effect |
| assignRoleToMembership | REQ-024 / IF-RBAC-003 | Request role assignment for one Membership / HUD-03.18 | x-authz and x-required-permission remain TBD; current policy prerequisite requires approved catalogue/mapping; fail-closed |
| listPermissionDelegations | REQ-025 / IF-RBAC-004 | List scoped delegation requests/records | Read only within current authorized scope; no permission expansion |
| requestPermissionDelegation | REQ-025 / IF-RBAC-004 | Request explicit permission subset for grantee Membership | x-authz and x-required-permission TBD; pending response grants nothing |
| decidePermissionDelegation | REQ-025 / IF-RBAC-004 | Approve/reject delegation | Approver authority, independence and ceiling remain gated |
| revokePermissionDelegation | REQ-025 / IF-RBAC-004 | Revoke active delegation | Must revalidate scope/authority and audit atomically |

Screen boundaries:
- HUD-03.18 role templates and permission matrix are design surfaces; Draft matrix is not operational.
- HUD-03.17 User/Membership administration may display assignment/delegation information only where the caller has an approved read capability.
- Platform Admin workspace and institution Admin workspace remain separate; no platform permission is assumed from institution administration.
- No additional screens/actions, permission keys, operationIds or IF IDs are created by this proposal.

## 14. Required test obligations

| Test ID | Required invariant |
|---|---|
| RBAC-T01 | Unknown permission key is denied |
| RBAC-T02 | Draft/retired/unapproved role template grants no permission |
| RBAC-T03 | Draft permission matrix cells have no allow/deny runtime effect |
| RBAC-T04 | Every protected request is checked server-side |
| RBAC-T05 | Client-supplied actor/User/Organization/Branch/permission/role cannot establish authority |
| RBAC-T06 | Missing/unavailable authorization policy fails closed |
| RBAC-T07 | Permission is evaluated against exactly one selected server-revalidated Membership context |
| RBAC-T08 | Permissions are not unioned across unselected Memberships |
| RBAC-T09 | Branch Membership cannot access another branch or organization-wide resources |
| RBAC-T10 | Organization Membership does not gain implicit branch inheritance without explicit approved permission policy |
| RBAC-T11 | Institution role cannot grant Platform permission |
| RBAC-T12 | Platform permission is not automatically inherited as institution-level student/attendance access |
| RBAC-T13 | Role assignment scope cannot exceed target Membership scope |
| RBAC-T14 | Requester cannot assign an unapproved/retired role template |
| RBAC-T15 | Requester cannot elevate beyond own assignment/grant ceiling |
| RBAC-T16 | Privileged assignment self-approval is rejected |
| RBAC-T17 | Independent approver must have authority for the exact target scope |
| RBAC-T18 | RoleAssignment state change and audit event commit atomically |
| RBAC-T19 | Delegated permissions are a subset of explicitly delegable grantor permissions |
| RBAC-T20 | Delegation scope cannot exceed grantor, grantee Membership or approved policy scope |
| RBAC-T21 | Delegation cannot include non-delegable permissions or Platform authority from institutional grantor |
| RBAC-T22 | Pending delegation has no effective permission |
| RBAC-T23 | Requester cannot approve own delegation |
| RBAC-T24 | Grantor authority is re-evaluated at delegation approval time |
| RBAC-T25 | Delegation expiry is mandatory and cannot outlive grantor permission/Membership |
| RBAC-T26 | Onward delegation is denied in the pilot policy |
| RBAC-T27 | Rejected/revoked/expired delegation cannot be reused |
| RBAC-T28 | Revocation/expiry removes effective access on the next protected request under approved consistency policy |
| RBAC-T29 | Membership suspension/ending invalidates its assignments/delegations as defined by approved lifecycle |
| RBAC-T30 | Audit failure rolls back role/delegation state changes |
| RBAC-T31 | Cross-tenant target membership cannot be assigned roles or delegations |
| RBAC-T32 | Idempotent retries do not create duplicate active assignments/delegations |
| RBAC-T33 | Sensitive grant/approval requires approved MFA step-up |
| RBAC-T34 | Authorization error does not reveal cross-tenant resource existence or internal permission catalogue details |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 15. Decisions and accountable authorities still required

| Decision | Required authority | Effect |
|---|---|---|
| Permission catalogue and canonical permission keys | Security owner + product owner | Blocks any effective grant and final role template inventory |
| Platform/institution/branch permission boundaries | Security owner + platform/institution product owners | Blocks scoped RBAC |
| Role templates, versions and assignment grantability | Security owner + product owner | Blocks role assignment |
| Assignment approval thresholds and separation-of-duties | Security owner + institution operations | Blocks privileged assignment activation |
| Delegable permission allowlist and no-onward policy | Security owner + product owner | Blocks delegation |
| Delegation maximum duration, expiry and revalidation | Security owner + product owner | Blocks final delegation contract |
| Grantee acknowledgment requirement | Product/security owner | Current API lacks a separate acknowledgement action; requires contract review if mandated |
| Revocation propagation/cache consistency | Security owner + backend/database architect | Must align with AUTH-OPEN-01/14/16 |
| Sensitive-operation step-up catalogue | Security owner | AUTH-OPEN-02/03 |
| Audit scope/access and retention | Security/audit/legal owners | AUD-ERD-01/02 |

## 16. References

1. OWASP Cheat Sheet Series, **Authorization Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html (reviewed 2026-12-14). It recommends least privilege, deny by default, permission validation on every request, server-side enforcement and automated authorization tests.
2. OWASP Cheat Sheet Series, **Authorization Patterns Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Patterns_Cheat_Sheet.html (reviewed 2026-12-14). It describes policy enforcement points and service-level authorization close to protected resources.

## 17. Review conclusion

**RECOMMEND MEMBERSHIP-BOUND RBAC WITH EXPLICIT RESOURCE/SCOPE CHECKS, DENY-BY-DEFAULT, NO PERMISSION UNION ACROSS UNSELECTED MEMBERSHIPS, GRANT CEILINGS AND SEPARATION OF DUTIES.**

This provides a secure design direction for the existing IF-RBAC-001..004 contract without inventing permission keys or effective role mappings. AUTH-OPEN-12 remains OPEN/CRITICAL pending Security, Product and institutional approval. No role grant, delegation, permission catalogue, API change, ORM model or runtime authorizer is implemented.


## 13. Owner decision update — multi-role Membership model (2026-12-15)

The Project Owner accepted a multi-role-per-Membership authorization model after the initial conservative single-role proposal. The current detailed policy is HUD-SEC-02 v0.3 and its machine-readable companion.

The approved architectural direction is:
- up to two active RoleAssignments may be attached to one Membership during the pilot;
- multiple-role effective permissions are unioned only within the single server-selected Membership;
- each RoleAssignment has its own immutable template version, lifecycle state, grantor/approver, reason and audit provenance;
- the complete active role set must exactly match an approved versioned combination policy; pairwise or transitive inference is not permitted;
- no cross-Membership permission union, direct per-user grants, tenant-custom templates or delegation;
- assignment changes lock the Membership and assignment rows, revalidate the exact resulting set, and commit audit atomically.

The first candidate combination is Doctor + Supervisor in the same exact Branch Membership. It is **PROPOSED_NOT_APPROVED** and is not operational. The approved combination list is empty. Branch Administrator + Supervisor is prohibited for separation of duties; Branch Administrator + Doctor is deferred; Student+staff on the same Membership is prohibited for the pilot; Institution Administrator + Branch Administrator cannot share one Membership due to scope mismatch; Platform remains a separate principal.

This updates the role-composition direction in the earlier proposal only. It does not approve canonical permission keys, exact combinations, institution office holders, API authorization bindings, runtime grants, or physical schema. AUTH-OPEN-12 and Gate B GB-12/GB-13 remain OPEN. The 92 RBAC-C001..C092 contracts are specified only and not functionally executed.
