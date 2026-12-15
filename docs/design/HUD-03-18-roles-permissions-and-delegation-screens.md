# HUD-03.18 — Roles, Permission Matrix, Membership Access and Delegation Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.18 |
| Version | 1.1 |
| Status | ACCEPTED — original visual baseline; multi-role interaction requirements added, visual Figma update pending |
| Date | 2026-12-11 |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.7 |
| Related identity | HUD-03.1 — Identity and Onboarding User Flows |
| Related administration | HUD-03.17 — Organization, Branch and Membership Administration Screens |
| Related audit | HUD-03.12 — Audit, Security Events and Change Detail Screens |
| Related architecture | ADR-HUD-002-001 — Modular Monolith; ADR-HUD-002-002 — Web Frontend Architecture |

## 1. Purpose and scope

This work item defines four connected administrative screens:

1. Institution role catalogue.
2. Role-to-permission matrix review.
3. Role and scope assignment to an existing membership.
4. Permission-delegation request and review center.

The design uses the approved distinction between:
- **User account** — the unified identity used to sign in.
- **Membership** — the person's relationship with an institution and, where applicable, a branch.
- **Role** — a named collection/administrative grouping of capabilities within an allowed scope.
- **Permission** — an explicit capability to perform a protected action.
- **Scope** — the institution, branch, or permitted resource range in which the capability may be exercised.
- **Delegation** — a limited grant of a permission that the grantor is themselves authorized to delegate.

A job title or organizational label does not create a permission. A visible navigation item, route, or button is not a security boundary. FastAPI must independently authenticate and authorize every protected operation.

This work item is a Figma design baseline. It does not implement role CRUD, permission policy storage, effective-permission calculation, membership assignment, delegation persistence, or backend authorization.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Figma frame |
|---|---|---|---|
| ROLE-01 | Role Catalog | `/institution/access-control/roles` | `62:1137` |
| ROLE-02 | Role Permission Matrix | `/institution/access-control/matrix` | `62:1245` |
| ROLE-03 | Membership Access Assignment | `/institution/users/:userId/memberships/:membershipId/permissions` | `62:1444` |
| ROLE-04 | Permission Delegation Center | `/institution/access-control/delegations` | `62:1527` |

Additional route patterns recorded in HUD-03.2 v1.7:
- `/institution/access-control/roles/:roleId` — review a single role's permission template and change history.
- `/institution/access-control/delegations/new` — submit a permission-delegation request.
- `/institution/access-control/delegations/:delegationId` — inspect, review, or revoke a delegation within the caller's authority.

These routes document navigation intent. They do not mean corresponding frontend route handlers or APIs exist.

## 3. ROLE-01 — Institution Role Catalog

### 3.1 Purpose

Provide a catalogue of the already-approved institutional role names and make the distinction between role identity and permission configuration explicit.

### 3.2 Institutional roles represented

The screen lists the five approved institution/branch role contexts:
- مدير المؤسسة.
- مدير الفرع.
- الدكتور.
- المشرف.
- الطالب.

Platform administrator privileges are not included in the institution matrix. They belong to the separate platform authorization boundary.

The role names shown here reflect the approved product role catalogue. The status labelled "role template" refers to the role definition/review state; it must not be read as final approval of every permission mapped to that role.

### 3.3 Catalogue controls

The screen includes:
- Search by role name/description.
- Role scope filter.
- Configuration/review status filter.
- Role descriptions and assignment-scope summaries.
- A link to review the permission matrix.
- A link to inspect role-change history.

The summary counts and active-delegation count are illustrative UI values, not production metrics.

### 3.4 Role-management rules

- Do not infer permissions from a person's job title.
- Do not create a new global role simply to represent a new staff title.
- An institution role cannot be assigned to a membership outside the authorized institution.
- A branch-scoped role cannot be assigned outside the permitted branch.
- Platform-level roles and privileges are administered separately.
- Changes to role definitions and role-permission mappings require an auditable, explicitly authorized operation.

## 4. ROLE-02 — Role Permission Matrix

### 4.1 Purpose

Provide a reviewable view of permission domains against the institutional role catalogue.

The matrix includes the following domains:
- Branch management.
- Users and memberships.
- Academic structure.
- Lectures.
- Attendance.
- Manual identity verification.
- Reports and exports.
- Audit-log reading.

The five institutional role columns are displayed separately so reviewers can assess the intended scope of each domain.

### 4.2 Draft state — not an approved permission policy

The cell values visible in the Figma matrix — "مراجعة", "مقيّد", and "غير محدد" — are illustrative review placeholders. They do not represent final allow/deny decisions, do not grant a capability, and must not be loaded into production authorization data.

The matrix footer explicitly identifies the policy as Draft and states that it is not applied to current memberships.

The screen also warns that no permission should be activated until the policy, scope, and delegation rules have been reviewed and formally approved.

### 4.3 Policy decisions intentionally not invented here

The following authorization semantics must be resolved in the engineering/security policy before implementation:
- Whether role templates are immutable defaults or institution-customizable within a controlled permission catalogue.
- How multiple role grants on one membership combine.
- Whether explicit deny overrides, role hierarchy, or permission inheritance exists.
- How resource-level restrictions interact with institution and branch scope.
- Which permissions require separation of duties or a second approver.
- Who may change institution-level role templates.
- Which permissions may be delegated, and which are never delegable.
- Whether changes apply immediately or require an approval/publish step.
- How policy versions are migrated for existing memberships.

Until these decisions are documented and accepted, the matrix remains a design/review artefact only.

## 5. ROLE-03 — Membership Access Assignment

### 5.1 Purpose

Allow an authorized institution administrator to review and assign a permitted role and organizational scope to an existing membership.

### 5.2 Existing membership selection

The form requires an existing user/membership context. It does not create a new user account and does not merge memberships.

The example selector uses generic sample identity text. The eventual API must:
- Resolve the membership from the authenticated user's permitted institution.
- Confirm the membership is active and eligible for the requested assignment.
- Prevent membership-ID substitution from exposing or changing an out-of-scope person's membership.
- Avoid treating a student number, display name, or browser-provided role label as proof of authorization.

### 5.3 Role selection

The form includes the ordinary institutional/branch role choices relevant to the selected membership, such as student, doctor, supervisor, or branch administrator.

The design does not offer a casual self-service grant of the elevated institution-administrator or platform-administrator role. Any such elevation requires a separate approved administrative process and must not be achieved by manipulating this form or its request payload.

### 5.4 Scope selection

The form shows:
- Active institution.
- Permitted branch scope.

The backend must verify both values and ensure the target scope is within the assigning administrator's own delegation authority. A user must not assign a branch role or branch-scoped capability outside the institution or branch scope they control.

### 5.5 Effective-access review

The right-side panel previews:
- The institution and branch scope that would result.
- The effective permissions that the backend expects to apply.
- A review-pending state and least-privilege reminder.

The displayed permission badges are an illustrative example for a student membership only. They are not a canonical student permission list or a final permission template.

The backend must calculate the effective result from the approved policy, active membership, role grants, explicit scoped grants, and any applicable restrictions. The frontend must display the server-derived result; it must not calculate authorization from role labels locally.

### 5.6 Save behavior

The save action must:
1. Re-authenticate or challenge the user where policy requires it.
2. Verify the caller's role/permission to assign the requested role.
3. Verify institution and branch scope.
4. Verify the target membership and current state.
5. Validate the proposed effective-permission result.
6. Persist the assignment and audit event atomically or through the approved reliable event mechanism.
7. Return success only after the backend confirms persistence.

The interface must provide a review step before the saved assignment takes effect. A failed authorization or persistence operation must not leave a partial membership/permission change.

## 6. ROLE-04 — Permission Delegation Center

### 6.1 Purpose

Provide a controlled view of permission-delegation requests and active/revoked delegation records.

The screen includes:
- Filters for delegation state, scope, and grantor/recipient.
- Summary indicators.
- A list of delegation requests.
- Selected-delegation detail.
- Access to delegation history.
- A request-new-delegation entry point.
- A revoke action for a delegation the current user is authorized to revoke.

The sample counts and delegation rows are illustrative and do not represent live operational grants.

### 6.2 Delegation invariants

A delegation must never increase the grantor's authority.

The backend must enforce all of the following:
- The grantor currently holds the permission they are attempting to delegate.
- The grantor is explicitly authorized to delegate that permission.
- The delegated scope is equal to or narrower than the grantor's permitted scope.
- The recipient and target membership are eligible.
- The permission is marked delegable by the approved policy.
- The requested delegation does not bypass separation-of-duties requirements.
- Revocation is limited to an authorized actor and the intended delegation record.

A user cannot create a new global role through delegation. Delegation is a limited permission grant, not a job title or role-creation mechanism.

### 6.3 Delegation record and audit data

The delegation record must retain safe references to:
- Grantor identity and active membership.
- Recipient identity and active membership.
- Permission being delegated.
- Institution/branch/resource scope.
- Business reason or justification.
- Request and approval/rejection state.
- Creation, review, revocation, and other relevant event timestamps.
- Reviewer/approver identity where a review is required.

No credential, session secret, biometric image, or face embedding belongs in the delegation record.

The design does not prescribe a delegation expiry duration. Validity and expiry behavior remain policy decisions to be approved before implementation.

### 6.4 Revoke behavior

A revoke action must:
- Confirm the selected delegation and its scope.
- Re-check the caller's revoke authority.
- Invalidate the delegated permission in the effective-access calculation.
- Record who revoked it, why, and when.
- Ensure subsequent protected requests are denied when the revoked permission was required.

The UI must not claim that access has been revoked until the backend confirms the state change.

## 7. Authorization, tenant isolation, and audit invariants

1. Backend authorization is authoritative for every operation.
2. Job titles, display labels, menu visibility, and route names never create permissions.
3. The institution matrix contains institution/branch role contexts only; platform privileges are separately managed.
4. Every membership, role assignment, permission grant, and delegation is checked against the active organization and branch scope.
5. A user cannot grant or delegate a permission they do not currently hold and are not explicitly authorized to delegate.
6. A user cannot expand their scope by assigning a broader branch, membership, or institution identifier.
7. Effective permissions are calculated server-side from the approved authorization policy.
8. The permission matrix remains non-operational until its values and semantics are formally approved.
9. The assignment form must not permit casual elevation to institution/platform administrator.
10. Delegation does not create a new role or job title.
11. Role changes, permission changes, membership grants, delegation requests, approvals, rejections, and revocations create attributable audit events.
12. Audit records capture actor, membership, permission, scope, action, reason, and timestamp while excluding secrets.
13. Unauthorized requests must fail closed; frontend state cannot override a backend denial.
14. Permission caches and active sessions must be updated or invalidated according to the approved revocation policy.
15. The effective permission result shown in the UI must be based on the server's authoritative evaluation.

## 8. Visual and structural validation

All four frames were rendered and visually reviewed. The first review identified three issues, all corrected before final acceptance:
- The permission matrix table and its footer extended beyond the panel, and an additional warning card was clipped below the workspace. The matrix panel was resized to 711 px and the redundant lower warning card was removed; the policy disclaimer remains visible above the matrix.
- The membership assignment form's save button was clipped. The form and side review panels were increased to 760 px; the save button is now visible inside the form.
- The delegation filter row was shorter than its 104 px Input components. Its height was corrected to 104 px.
- A new delegation-request action was added to the selected-delegation panel.

### 8.1 Final structural results

| Check | Role Catalog | Permission Matrix | Membership Assignment | Delegation Center |
|---|---:|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 107 | 195 | 82 | 94 |
| Frames | 23 | 65 | 16 | 22 |
| Reusable component instances | 25 | 48 | 20 | 20 |
| Image-filled nodes | 0 | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 | 0 |
| Shared app shell | Pass | Pass | Pass | Pass |

Total reusable component instances: 113.

Additional checks:
- The matrix's final footer fits inside its 711 px panel.
- The membership-save button fits within the 760 px form panel.
- The delegation filters match their 104 px Input components.
- The delegation-request button is present.
- All four frames contain their required role/scope/delegation guidance.

The audit confirms design-tree structure and visible bounds. It does not certify runtime authorization, usability, browser accessibility, or security correctness.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-RBAC-01 | Catalogue shows the five approved institutional roles | ROLE-01 |
| HUD-RBAC-02 | Role identity is explicitly separated from job title | ROLE-01 |
| HUD-RBAC-03 | Platform-level privileges are kept outside the institution matrix | ROLE-01 and this specification |
| HUD-RBAC-04 | Permission domains are represented across the five institutional roles | ROLE-02 |
| HUD-RBAC-05 | Matrix values remain Draft and non-operational | ROLE-02 |
| HUD-RBAC-06 | Membership assignment selects an existing membership | ROLE-03 |
| HUD-RBAC-07 | Role assignment is scoped by institution and branch | ROLE-03 |
| HUD-RBAC-08 | Effective permissions are reviewed before save and are server-derived | ROLE-03 |
| HUD-RBAC-09 | Elevated institution/platform roles are not granted through casual membership assignment | ROLE-03 |
| HUD-DEL-01 | Delegation center lists request and grant states | ROLE-04 |
| HUD-DEL-02 | User can enter a new delegation request | ROLE-04 |
| HUD-DEL-03 | Delegation cannot exceed grantor permission or scope | ROLE-04 and this specification |
| HUD-DEL-04 | Revocation is an explicit, audited action | ROLE-04 |
| HUD-DEL-05 | Delegation does not create a new role | ROLE-04 |
| HUD-RBAC-10 | All four frames pass structural checks | Figma audit |
| HUD-RBAC-11 | All four final frames are visually reviewed | Final screenshots |
| HUD-RBAC-12 | No flattened screenshots are used | Image-node audit |

These are design acceptance criteria. They do not mean role/permission tables, policy evaluation, membership assignment, delegation approval, revocation, or audit persistence have been implemented.

## 10. Completion status and boundaries

HUD-03.18 — Roles, Permission Matrix, Membership Access and Delegation Screens is complete and accepted as a Figma design baseline.

The four editable frames have been visually reviewed, corrected, and structurally audited. The permission matrix is deliberately a Draft review artefact and must not be treated as the final authorization policy.

The following remain engineering/policy work before implementation:
- Formal permission catalogue and stable permission identifiers.
- Approved role-to-permission mapping.
- Permission combination/inheritance/deny semantics.
- Scope model and enforcement rules.
- Delegable-permission catalogue and grant/revoke policy.
- Elevated-role assignment/approval process.
- Audit event schema for authorization changes.
- Backend effective-permission evaluator and its security tests.


## 11. Multi-role Membership assignment interaction requirements — 2026-12-15

The Project Owner accepted the multi-role-per-Membership model. The detailed permission and combination policy is maintained in HUD-SEC-02 v0.3. These requirements update the intended ROLE-02/ROLE-03 behavior; they do **not** claim the existing Figma frames have already been redrawn or that APIs/runtime authorization exist.

### 11.1 ROLE-03 must become a RoleAssignment manager

The membership access view must no longer assume a single role selector. It must show a list of independent RoleAssignments attached to the selected Membership, including:
- role name and immutable template version;
- assignment state: pending, active, suspended, revoked or expired;
- granting actor and independent approver where required;
- reason/source reference and effective/revocation times;
- current combination-policy version and compatibility result.

Each role is a separate assignment record. Do not store a comma-separated role list on Membership and do not present the combination as a new role title.

### 11.2 Adding a role

The add-role flow must:
1. Load the current Membership and all active RoleAssignments from the server.
2. Show only role templates compatible with the exact Membership scope and target eligibility.
3. Ask the backend to evaluate the complete resulting role set against the active, versioned combination allowlist.
4. Show the effective permission preview with source role/assignment for each permission; preserve scope and resource predicates.
5. Require two distinct authorized Institution Administrators for a multi-role addition; neither may be the target User.
6. Show the required Institution Operations/Security policy approval state. A candidate or unpublished combination must be disabled, not offered as an active grant.
7. Return success only after assignment and audit commit.

Current status: no multi-role set is approved. Doctor + Supervisor is a review candidate only. Branch Administrator + Supervisor is prohibited; Branch Administrator + Doctor is deferred; Student+staff on one Membership is prohibited for the pilot; Platform stays separate. The UI must not permit any of these combinations as an effective assignment until the relevant policy is explicitly published.

### 11.3 Permission preview and revocation

The preview must calculate the union of permissions from active assignments on this exact selected Membership only. It must display the contributing assignment(s) for each capability. It must never include permissions from another Membership or from a Platform principal.

When one role is removed/revoked:
- its unique permission contributions disappear on the next authorization evaluation;
- an overlapping permission remains only if another active role in the same still-approved set independently supplies it;
- the UI shows the remaining source assignment;
- stale success state or cached access must not be shown.

Mandatory scope, resource relationship, eligibility, self-approval, conflict-of-interest, audit and step-up restrictions cannot be overridden by a role combination.

### 11.4 RoleAssignment lifecycle display

The UI must distinguish role-assignment state from Membership state:

| RoleAssignment state | UI behavior |
|---|---|
| pending | Awaiting approval; no effective access |
| active | Effective only within selected Membership and approved policy |
| suspended | No effective access; review/re-activation action subject to policy |
| revoked | Terminal history entry; new assignment required for a later grant |
| expired | Terminal history entry; new assignment required for a later grant |

Membership suspension suspends active role assignments atomically. Membership ending revokes all assignments terminally. Membership reactivation does not automatically restore prior assignments.

### 11.5 Current API and visual-design gap

The current Identity OpenAPI draft has `IF-RBAC-003 / assignRoleToMembership` for role assignment, but still leaves `x-authz` and `x-required-permission` as TBD. It does not yet establish a complete canonical contract for RoleAssignment revoke/suspend/reactivate/history operations. Do not invent new IF IDs in the frontend; the API design must resolve whether those are added under IF-RBAC-003 or receive new approved interface identifiers.

The current Figma ROLE-03 frame is an initial static assignment design, not a validated multi-role interaction design. Figma visual changes, keyboard/accessibility review and responsive variants remain pending. Until those are completed, this specification is the behavior target only; no production frontend or visual update is claimed.
