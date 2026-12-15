# HUD-SEC-01 — RBAC Permission Catalogue and Role Mapping Draft

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.3 |
| Status | DRAFT — HUD-SEC-02 IS THE DETAILED REVIEW BASELINE; NO EFFECTIVE GRANTS; AUTH-OPEN-12 NOT CLOSED |
| Baselines | HUD-SRS-001 v1.0; HUD-03.17/.18; HUD-BE-04.16/.27/.32 |
| Scope | Prepare permission taxonomy and reviewable role mapping after PostgreSQL identity context |

## 1. Security rule

This draft does not activate any role or grant. It is a structured inventory for product, institution and security review.

Authorization is evaluated for the authenticated global User, exactly one current selected Membership (where applicable), a target resource, an approved permission definition, current lifecycle state and required authentication assurance.

Deny by default. Unknown, Draft, retired, expired or unavailable policy means DENY. No permission is inferred from:
- screen visibility or a Figma badge;
- role/job-title display text;
- Membership existence;
- a valid UUID or tenant foreign key;
- a browser-supplied actor, organization, branch, role or permission list;
- another unselected Membership.

## 2. Permission dimensions

Every canonical permission must be registered with these attributes before any role can contain it:

| Attribute | Required value |
|---|---|
| key | Stable, globally unique, immutable identifier |
| resource | Exact resource or action family |
| action | read/create/update/decide/revoke/export/manage or another precise action |
| scope | PLATFORM, ORGANIZATION, BRANCH, RESOURCE_RELATIONSHIP or SELF |
| relationship predicate | Owner, assigned course/lecture, selected Membership, assigned branch or other explicit link |
| data sensitivity | Public/internal/confidential/restricted/biometric |
| step-up | Whether fresh MFA is mandatory |
| delegable | Default false; true only after explicit approval |
| grantable | Which authority may grant it |
| approval | Direct, independent approval or multi-person governance |
| audit | Required event and safe metadata allowlist |
| state/version | DRAFT, APPROVED, RETIRED with immutable version |
| effective window | Approved effective_from/effective_until |

A permission is atomic. A role template is a versioned bundle of permission IDs. A RoleAssignment attaches one approved template version to exactly one Membership. A Delegation is a bounded subset of currently held, explicitly delegable capabilities.

## 3. Inputs and relationships that constrain permissions

| Domain object | Authorization consequence |
|---|---|
| User | Global identity; self-service is distinct from tenant authority |
| UserContact | Only controlled self-service/contact verification; no broad staff directory access |
| Membership | Establishes maximum Organization or exact Branch context; does not grant permissions |
| Employee | Employee state is a prerequisite for staff access; suspended/ended Employee cannot retain effective staff authority |
| StudentIdentityLink | Proves a reviewed link between global User and institution Student record; does not grant staff/student actions by itself |
| Course / lecture assignment | Doctor's lecture operations must be limited to assigned lectures and the relevant course/branch |
| Attendance resource | Manual/correction actions require exact route permission, resource relationship, audit and any approved MFA step-up |
| Device identity | Device credentials are machine identities; never map to a human role |
| Audit scope | PLATFORM events require platform authority; tenant event visibility is scope-limited |
| Selected Membership | One protected request uses one selected context; no union across Memberships |

The course/lecture assignment relation must be established in the academic scheduling model before Doctor permissions can be made effective. A role title alone cannot show which lectures a Doctor may operate.

## 4. Role families for review

The role names below come from the product's role/workspace model. They are not final permission grants.

| Role family | Maximum candidate context | Intended responsibility | Hard exclusions |
|---|---|---|---|
| Platform Administrator | PLATFORM only | Platform configuration, subscription/platform operations and platform security governance | No automatic access to institution student/attendance data; sensitive support access requires explicit approved purpose and audit |
| Institution Manager | ORGANIZATION | Institution setup, membership administration, approved academic/operational settings and institution reporting | No Platform permissions; no implicit branch inheritance unless permission explicitly allows it |
| Branch Supervisor | BRANCH | Gate operations, device/point operations, approved manual attendance and corrections | No sibling branch or organization-wide actions; legal-hold powers remain separately gated |
| Doctor | RESOURCE_RELATIONSHIP / assigned lecture | View assigned schedules and take approved actions for assigned lectures | No gate/device administration by virtue of Doctor title; no lecture checkout operation |
| Student | SELF + own linked Student record | View own profile, schedule, attendance and submit allowed self-service requests | No access to another student's records; no staff/admin actions |

A User may hold more than one Membership. Each request must select and revalidate exactly one. If an Organization manager must administer a Branch-specific resource, an explicitly scoped Branch context or separately approved organization-to-child permission rule is required.

## 5. Existing Gate Attendance permission literals

These strings were found in the existing Gate Attendance route declarations. Treat them as **existing route literals**, not yet as a formally approved identity permission registry:

| Existing route literal | Action/resource | Required scope | Notes |
|---|---|---|---|
| attendance.points.manage | Create/manage attendance points | BRANCH | Requires a trusted branch principal |
| attendance.devices.manage | Provision/rotate/revoke devices | BRANCH | Machine credential lifecycle remains separate |
| attendance.gate.manual | Record authorized manual gate event | BRANCH | Requires staff identity, reason, verification evidence and audit |
| attendance.gate.correct | Correct gate state | BRANCH | Sensitive; step-up candidate |
| retention.holds.manage | Place/release existing attendance legal hold | BRANCH | Current API is branch-only; do not widen to PLATFORM/ORGANIZATION |

The existing Gate Attendance dependency fails closed when its authorizer is not configured. No allow-all or fake authorizer may be deployed.

## 6. Proposed permission domains — candidate inventory only

The following are permission domains, not canonical keys. Exact keys must be assigned through formal review and linked to REQ/IF/AC, endpoint, screen, resource predicate and tests.

| Domain | Candidate action inventory | Scope dimension |
|---|---|---|
| Account and profile | Read/update own profile; manage own sessions; change own security settings | SELF |
| Student onboarding | Claim own preloaded admission; submit own registration request; read own request | SELF + institution ownership proof |
| Student review | Read queue/detail; decide request with reason | ORGANIZATION; reviewer authority and UI/API traceability unresolved |
| Membership administration | Read institution memberships; invite staff; request/decide approved membership lifecycle changes | ORGANIZATION/BRANCH |
| Role governance | Read role templates/matrix; create/submit/approve versions; assign/revoke roles | PLATFORM or ORGANIZATION according to policy; high-impact approval |
| Delegation | Request/decide/revoke bounded delegation | Same or narrower scope than grantor |
| Academic scheduling | Manage courses, lectures, rooms and schedules | ORGANIZATION/BRANCH; assigned academic relationship |
| Lecture attendance | Open/close lecture record, view attendance, approve corrections | Assigned lecture relationship, not unrestricted organization scope |
| Daily gate attendance | Read current gate state; manual record; correct gate state | BRANCH |
| Devices and points | Create/configure/revoke points and device credentials | BRANCH; device authentication separate |
| Reports | Read/export scoped attendance and academic reports | ORGANIZATION/BRANCH/resource relationship; exports may require step-up |
| Audit and legal hold | Read audit projection; place/release legal hold; retention review | PLATFORM/ORGANIZATION/BRANCH; AUD-ERD-01/02 and legal policy gates |
| Platform operations | Manage organizations, subscriptions, platform configuration | PLATFORM; no automatic tenant-data access |

## 7. Preliminary role-to-domain review matrix

Legend:
- R = candidate read capability requiring resource filtering.
- W = candidate create/update operation requiring specific action permission.
- D = decision/approval capability requiring independent governance.
- — = no proposed authority.
- ? = must be resolved through Product/Security/Institution review.

| Domain | Platform Admin | Institution Manager | Branch Supervisor | Doctor | Student |
|---|---:|---:|---:|---:|---:|
| Own account/security | R/W (self) | R/W (self) | R/W (self) | R/W (self) | R/W (self) |
| Platform configuration/subscriptions | W/D | — | — | — | — |
| Institution/branch configuration | ? | W within own Organization | ? | — | — |
| User/member administration | ? | W within approved scope | ? | — | — |
| Student registration review | — | ? (authorized reviewer only) | ? (only if institution appoints) | — | — |
| Courses/rooms/schedules | ? | W | ? | R/W assigned academic duties | R own |
| Assigned lecture attendance | — | ? | ? | W assigned lectures | R own |
| Daily gate operations | — | ? | W exact Branch | — | R own |
| Device/point administration | — | ? | W exact Branch | — | — |
| Attendance correction | — | ? | D/W with step-up | ? for assigned lecture only | — |
| Reports/export | ? (platform projection only) | ? own Organization | ? own Branch | ? assigned lectures | R own |
| Audit/legal hold | ? platform authority only | ? institution audit authority | ? existing branch hold authority | — | — |

This matrix is intentionally incomplete. It is a review surface, not a grant script. In particular, manager and supervisor overlap, reviewer appointment and legal-hold authority must be explicitly approved rather than guessed.

## 8. PostgreSQL persistence model to be designed after the permission catalogue is approved

Candidate security-owned tables (not yet DDL-approved):

1. security.permission_definitions — immutable canonical permission keys and policy metadata.
2. security.role_templates — scope-bound, versioned role templates.
3. security.role_template_permissions — approved permission IDs contained in a template version.
4. security.membership_role_assignments — assignment to one Membership, exact scope, state, validity and grant/approval provenance.
5. security.assignment_approval_events — independent decisions for privileged grants where required.
6. security.permission_delegations — grantor assignment, grantee Membership, requested scope, state and mandatory expiry.
7. security.delegation_permissions — explicit subset of delegable permission IDs.
8. security.authorization_policy_versions — effective policy version and publication provenance, if needed by the final architecture.

Platform authority should use a separate platform assignment boundary; do not encode a platform super-role as an institution Membership with NULL organization_id.

Required structural constraints:
- assignment Membership must be current and belong to the same scope/tenant;
- assignment scope cannot exceed Membership scope;
- only APPROVED role-template versions may become effective;
- PENDING/REJECTED/EXPIRED/REVOKED/SUSPENDED assignments grant nothing;
- no self-approval for privileged assignment;
- delegated permissions must be a subset of grantor's currently active delegable permissions;
- delegation scope and expiry cannot exceed grantor authority;
- no onward delegation in the first pilot;
- every authorization-sensitive state change and audit record commits atomically;
- no permission catalogue or assignment row is writable by ordinary end-user routes.

The physical FK and unique-index design must be reviewed against PostgreSQL NULL semantics, partial indexes, lifecycle state and concurrent assignment races before migration.

## 9. Policy evaluation order

For every protected request, evaluate in this order:

1. Authenticate server-side session and global User.
2. Resolve one selected Membership context and revalidate ownership/current status.
3. Resolve exact target resource and authoritative tenant/branch/academic relationship.
4. Resolve approved permission definition and effective policy version.
5. Load active role assignments only for the selected Membership/scope.
6. Apply explicit denies and resource predicates.
7. Apply Employee/Student lifecycle and ownership rules.
8. Require MFA step-up when the operation is marked sensitive.
9. Evaluate delegation ceiling/expiry if permission is delegated.
10. Deny when any policy/context is missing, Draft, stale or unavailable.
11. Persist state change and audit evidence atomically.

Never combine permissions from other unselected Memberships. Never use client-supplied permission lists or role names.

## 10. Decision and test gate

AUTH-OPEN-12 remains OPEN until Product, Institution Operations and Security approve:
- canonical key catalogue;
- role families and template versions;
- organization/branch/platform scope boundaries;
- role-to-permission matrix;
- membership coexistence and lifecycle;
- privileged assignment and independent approval;
- delegation allowlist, maximum duration and no-onward rule;
- revocation/cache consistency;
- sensitive-operation MFA catalogue.

The RBAC design defines 34 proposal-local tests RBAC-T01..RBAC-T34. They remain specified/not executed and do not replace canonical SRS tests.

**No effective grant is activated by this draft.** The next implementation step, after the above approvals and PostgreSQL physical-model gate, is to implement the catalogue and constraints, then RLS and AuthorizationPort integration, and only then map approved templates to Product roles.


## 11. Detailed catalogue and five-role mapping — 2026-12-15 update

The earlier domain inventory and preliminary role matrix in Sections 6–7 are retained as historical design context. For the current review, the detailed machine-readable candidate catalogue and five-role mapping are defined by:

- `docs/security/HUD-SEC-02-permission-catalogue-and-five-role-mapping-v0.1.md`
- `docs/security/hudoorak-permission-catalogue-v0.1.json`

HUD-SEC-02 v0.3 defines 85 proposal-only permission candidates, five institution/branch role templates, a separate Platform principal, exact scope predicates, a bounded multi-role model of up to two assignments per Membership, RoleAssignment lifecycle rules, combination compatibility boundaries, OpenAPI traceability and 92 Given/When/Then test contracts. It supersedes the provisional role-to-domain cells in Section 7 for the present engineering review; it does not convert them into approved or effective grants.

Pilot policy defaults proposed in HUD-SEC-02 include deny-by-default, one selected Membership per request, no permission union across Memberships, up to two active RoleAssignments on one Membership only under an exact approved combination allowlist, no tenant-custom templates, no direct user grants and no delegation. Permission union is allowed only inside one selected Membership and retains RoleAssignment provenance. The approved multi-role combination list is currently empty; Doctor + Supervisor is a candidate only. These policies remain subject to Product, Institution and Security approval.

The new RBAC-C001..RBAC-C092 contracts supplement the earlier RBAC-T01..RBAC-T34 proposal tests. Both sets remain specified/not executed. No runtime authorization or database evidence is claimed.

AUTH-OPEN-12 remains OPEN. All effective grants remain disabled until the catalogue, role assignments, privileged approvals, MFA step-up, audit boundaries and API permission bindings are formally approved and implemented.
