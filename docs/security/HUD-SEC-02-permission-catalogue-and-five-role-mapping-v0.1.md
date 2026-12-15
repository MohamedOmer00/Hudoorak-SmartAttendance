# HUD-SEC-02 — Hudoorak Permission Catalogue and Five Institutional Role Mapping

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Version | 0.3 |
| Status | DRAFT ENGINEERING BASELINE — NO EFFECTIVE GRANTS; AUTH-OPEN-12 REMAINS OPEN |
| Date | 2026-12-15 |
| Machine-readable catalogue | `docs/security/hudoorak-permission-catalogue-v0.1.json` |
| Related baselines | HUD-SRS-001 v1.0; HUD-03.7; HUD-03.17; HUD-03.18; HUD-BE-04.27; HUD-BE-04.46 |
| Related OpenAPI | `docs/backend/identity/hudoorak-identity-v1.openapi.yaml` — draft only |
| Scope | Permission taxonomy, role templates, five institution/branch roles, separate Platform boundary, authorization semantics, assignment governance and test obligations |
| Explicit exclusions | No canonical production grant, no role-template persistence, no ORM, Alembic, DDL, GRANT/REVOKE, RLS, API/OpenAPI authz change, runtime authorization, or Figma change |

## 1. Executive decision

This document consolidates the proposed permission catalogue and role mapping for the five institution/branch roles:

1. Institution Administrator — مدير المؤسسة.
2. Branch Administrator — مدير الفرع.
3. Doctor — الدكتور.
4. Supervisor — المشرف.
5. Student — الطالب.

Platform Administrator is deliberately separate and is **not** a sixth tenant role or a tenant Membership template.

The machine-readable draft defines 85 permission candidates and a bounded multi-role assignment model of up to two active roles per Membership. The five institution/branch role templates reference these candidates, and a separate Platform template contains only platform-scoped candidates. The approved design decision now permits multiple active role assignments on one Membership, but only when the exact resulting role set is present in a separately approved, versioned combination allowlist. The current approved combination list is empty; Doctor + Supervisor is the only proposed candidate set, not an active grant. Branch Administrator + Supervisor is hard-incompatible; Branch Administrator + Doctor is deferred pending independent schedule-conflict controls; Student+staff combinations are prohibited on the same Membership during the pilot. These are design identifiers, not canonical permission IDs. The JSON metadata explicitly records `canonical=false`, `effective_grants_activated=0`, and `DRAFT_REVIEW_BASELINE_NO_EFFECTIVE_GRANTS`.

**No permission is active.** A role name, screen, URL, Membership, invitation, successful login, or Figma matrix cell does not grant authority. Until AUTH-OPEN-12 is approved and implemented, protected operations fail closed.

## 2. Role and identity boundaries

### 2.1 Separate the security objects

- **User** identifies the person globally.
- **Membership** establishes exactly one Organization or Branch relationship.
- **Role template** is a versioned, reviewed set of permission candidates.
- **Role assignment** attaches one approved template version to one Membership.
- **Permission** authorizes one precise action over one resource and scope.
- **Resource relationship** limits access further, for example a Doctor assigned to one lecture.
- **Delegation** would be a bounded subset of a grantor's current delegable permissions; delegation is disabled for the pilot.
- **Platform principal** is a separate identity/authorization path with no tenant Membership.

A role label or job title is descriptive only. Membership existence does not grant permissions. Device credentials are machine identities and must never inherit a human role.

### 2.2 Five tenant role contexts

| Role | Assignment scope | Primary responsibility | Explicitly excluded |
|---|---|---|---|
| Institution Administrator | One Organization Membership | Institution configuration, branch registry, institution-owned Membership administration, student registration decisions, academic structure and organization-level aggregate reporting | Platform administration; automatic unrestricted access to branch operations, biometrics or all audit data |
| Branch Administrator | One exact Branch Membership | Branch users/staff invitations, branch settings, rooms, schedules, attendance points/devices and branch summary reports | Organization-wide administration; student admission decisions; sibling branches; privileged-role assignment |
| Doctor | One Membership plus assigned course/lecture relationships | Assigned courses, lecture schedules/rosters, opening/closing assigned lectures and lecture attendance workflow | Gate operations, device administration, other Doctors' lectures, unrestricted student directory, daily gate checkout |
| Supervisor | One exact Branch Membership | Gate monitoring, gate-event review, approved manual identity verification and operational exception/synchronization visibility | Membership administration, student admission decisions, device credential provisioning, role assignment, legal holds by default |
| Student | One Membership plus a verified link to their own Student record | Own profile, schedule, attendance, requests, notifications and optional biometric-consent workflow | Other students' records, staff/admin actions, broad branch or organization reports, raw biometric templates |

### 2.3 Platform Administrator is separate

The Platform Administrator uses a separate PLATFORM principal and resolver. It may perform platform configuration, institution lifecycle, subscriptions and operational health functions when separately authorized. Platform authority does not create a tenant Membership and does not provide automatic access to student identities, attendance, biometric data, institution-owned audit events or academic records. Exceptional support access is not part of this catalogue.

## 3. Pilot authorization semantics — decisions proposed

The following are the conservative engineering defaults for this pilot. They must be reflected in every future service, route, query and test.

1. **Deny by default.** Unknown, missing, Draft, retired, expired, unapproved or unavailable permissions deny.
2. **One selected Membership per tenant request.** Resolve it from server-side Session state; validate User ownership, active state, context version, Organization and Branch.
3. **No permission union across Memberships.** A permission from an unselected Organization/Branch Membership cannot affect the request.
4. **Exact scope.** Organization scope authorizes Organization resources only. Branch scope authorizes the exact Organization+Branch pair only. Neither scope implicitly inherits the other.
5. **Multiple active role templates per Membership are permitted only through an exact approved role-set allowlist.** The complete resulting set of active role IDs on one Membership must match an approved, versioned combination exactly. An unlisted set is DENY. Pairwise approval does not authorize larger sets, and no transitive/subset inference is allowed. Role permissions are unioned only among approved active assignments attached to the single selected Membership; permissions from other Memberships are never combined. The current approved combination list is empty, so no multi-role set is operational yet.
6. **No tenant-custom role templates in the pilot.** Five built-in tenant templates are system-owned and immutable. Institutions cannot edit a template or publish a custom permission bundle.
7. **No direct per-user permission grants in the pilot.** All effective permission assignments derive from one approved role template and its scope/relationship predicates.
8. **No delegation in the pilot.** No role may request, approve, grant or use delegated permissions. All catalogue permissions are `delegable=false`.
9. **No explicit deny records are required.** Unassigned is DENY. Mandatory relationship, state, scope and policy restrictions always apply and cannot be overridden by a role template.
10. **No role hierarchy or implied inheritance.** Institution Administrator does not become Platform Administrator. Branch Administrator does not become Institution Administrator. Doctor/Supervisor/Student do not inherit administrative capabilities.
11. **Re-evaluate each request.** Pilot does not rely on a long-lived effective-permission cache. If caching is introduced later, policy version and revocation invalidation must be proven before use.
12. **Membership suspension/end is immediate at commit.** The Membership becomes non-authorizing and all Sessions selecting it are revoked atomically with mandatory audit. Reactivation never revives old Sessions.
13. **Role assignment does not alter Membership scope.** A branch transfer ends the old Branch Membership and creates a new one under the receiving Branch's authority.
14. **Client data is not authority.** Client-supplied User, Membership, Organization, Branch, role, permission, policy version or resource-owner identifiers are untrusted and must be checked against server-resolved records.

### 3.1 Exact role-combination allowlist

The approved owner decision (2026-12-15) is to support multiple active role assignments on the same Membership, under the controls below.

- Every RoleAssignment attaches to the same exact `user_id` and `membership_id`.
- A Membership may have multiple active RoleAssignments only if the **complete resulting set** of role template IDs exactly matches an entry in the active combination-policy version.
- A missing, Draft, expired or unapproved combination denies the new assignment and does not activate any partial set.
- Each role remains separately attributable and revocable.
- No duplicate active assignment of the same role template version is permitted for one Membership.
- Role assignments cannot change the Membership's Organization/Branch scope.
- A role template whose declared Membership-scope compatibility does not include the target Membership scope cannot be attached. Permission-level `SELF` or `ASSIGNED_RESOURCE` scope does not change the Membership scope ceiling.
- A role combination is not a new role title and does not change the underlying Student/Employee records.

The current `approved_sets` list is intentionally empty. **Multi-role capability is approved as a design model, but no specific multi-role combination is enabled yet.** A Membership may hold at most two active role assignments in the pilot; three or more roles are denied. One role template may still be assigned through its ordinary approval path. Before a second role is added, the resulting exact set must receive institutional operations and security approval and be published as an immutable policy version.

### 3.2 Candidate role combination — Doctor + Supervisor

The first candidate for institutional review is `ROLE-COMB-001`: Doctor + Supervisor in the same exact Branch Membership.

The candidate preserves two independent boundaries:
- Doctor authority is only for courses, lectures, rosters and attendance of lectures assigned to that Doctor.
- Supervisor authority is only for gate monitoring and approved manual verification in the exact Branch, with evidence, reason and audit.

It does **not** add device credential management, attendance correction, Student admission, Membership lifecycle administration or any other permission. The candidate is not approved or operational until Institution Operations and Security confirm that one person may hold both duties and approve the exact set.

### 3.3 Combination compatibility register

| Combination on the same Membership | Pilot disposition | Reason / required control |
|---|---|---|
| Doctor + Supervisor | Candidate only; not enabled | Separate academic and gate duties in one exact Branch; Institution Operations and Security must approve the exact pair; two distinct Institution Administrators approve the assignment; self-verification and self-review are denied. |
| Branch Administrator + Supervisor | Prohibited | Conflicting control: one role administers gate devices/points while the other performs manual gate verification and operational review. |
| Branch Administrator + Doctor | Deferred; denied in pilot | Branch Administrator may change schedules/rooms while Doctor operates assigned lectures; independent schedule/lecture controls and review are not designed yet. |
| Student + any staff/administrator role | Prohibited on the same Membership in the pilot | Student identity and staff authority need separate eligibility/conflict-of-interest controls. Distinct Organization/Branch Memberships may exist, but their permissions never combine. |
| Institution Administrator + Branch Administrator | Prohibited on the same Membership | Organization and Branch scope are not interchangeable. The same User may have separate Organization and Branch Memberships, with separate selected contexts. |
| Platform Administrator + any tenant role | Prohibited as one combined principal | Platform identity and authorization use a separate principal/resolver, not a tenant Membership. |
| Any other pair or any set of three or more roles | Deny by default | No exact approved-set entry; no transitive, subset or pairwise inference. |

Only an exact combination published in the active versioned `approved_sets` list may become effective. The current list is empty. The combination register is a security proposal, not evidence that Institution Operations or Security approved any listed candidate.

## 4. Scope and relationship rules

| Scope | Meaning | Required server-side predicate |
|---|---|---|
| SELF | The authenticated User's own account, session or request | Target owner equals authenticated User; only allow-listed own fields/resources |
| ORGANIZATION | One institution-owned resource or collection | Selected Organization Membership is active; target organization_id equals the selected Organization |
| BRANCH | One exact Branch | Selected Branch Membership is active; target organization_id and branch_id both match |
| ASSIGNED_RESOURCE | A course/lecture/roster relationship | Active assignment row binds the authenticated User/Membership to the exact target resource and Branch |
| PLATFORM | Platform registry/configuration/health | Separate active Platform principal and Platform permission; never inferred from a tenant Membership |

**Organization Administrator exception is deliberately narrow:** the Organization-owned Membership registry may contain Branch Membership rows. The Institution Administrator can administer those rows through an Organization-scoped Membership-administration command after verifying the Branch belongs to the same Organization. This does not grant access to Branch attendance, gate, devices, rooms or other Branch operational records. Those require an exact Branch context and permission.

A Branch Membership can never authorize Organization resources, a sibling Branch, or another institution. A Student's `SELF` permission is further constrained by a verified User↔Student identity link.

### 4.1 Membership-scope compatibility of role templates

The role template's own action scope and the Membership scope are distinct dimensions. A Doctor permission may target an assigned lecture, and a Student permission may target SELF, but this does not change which Membership may carry that role.

| Role template | Compatible Membership scope | Additional condition |
|---|---|---|
| Institution Administrator | ORGANIZATION only | The Membership belongs to the exact institution being administered. |
| Branch Administrator | BRANCH only | Exact Organization+Branch pair. |
| Doctor | BRANCH only | Active Employee eligibility and current course/lecture assignments in that Branch. |
| Supervisor | BRANCH only | Active Employee eligibility and explicit appointment for gate duties in that Branch. |
| Student | ORGANIZATION or BRANCH | Verified Student record must match the Organization and, when branch-specific, the exact Branch. All permission resources remain SELF. |
| Platform Administrator | Separate PLATFORM principal | Never attached to a tenant Membership. |

A role cannot be attached merely because its permission scope looks narrow. Membership compatibility is checked first; then each permission's own scope and relationship predicate are independently enforced.

## 5. Permission catalogue

The machine-readable JSON contains all 85 candidate definitions and their full metadata: key, resource, action, scope, relationship predicate, sensitivity, step-up condition, delegability, grant authority, approval policy, audit requirement, status, and applicable IF references.

The table below is a review index. Keys are **proposed stable labels only** until the project accepts and versions them.

| ID | Candidate permission key | Scope | Action | Proposed template(s) | Status | Step-up |
|---|---|---|---|---|---|---|
| HUD-PERM-001 | `profile.read_self` | SELF | read | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-002 | `profile.update_self` | SELF | update | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | REAUTH_POLICY_PENDING |
| HUD-PERM-003 | `sessions.read_self` | SELF | read | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-004 | `sessions.revoke_self` | SELF | revoke | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | REAUTH_POLICY_PENDING |
| HUD-PERM-005 | `security.read_self` | SELF | read | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-006 | `security.manage_self` | SELF | manage | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | AUTH_OPEN_01_03_14_REQUIRED |
| HUD-PERM-007 | `memberships.list_self` | SELF | read | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-008 | `memberships.select_self` | SELF | select | Institution Administrator, Branch Administrator, Doctor, Supervisor, Student | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-009 | `student.admission.claim_self` | SELF | submit | Student | CANDIDATE_ONLY | CONTACT_VERIFICATION_REQUIRED |
| HUD-PERM-010 | `student.registration.submit_self` | SELF | submit | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-011 | `student.registration.read_self` | SELF | read | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-012 | `student.schedule.read_self` | SELF | read | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-013 | `student.attendance.read_self` | SELF | read | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-014 | `student.requests.submit_self` | SELF | submit | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-015 | `student.requests.read_self` | SELF | read | Student | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-016 | `student.biometric_consent.manage_self` | SELF | manage | Student | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-017 | `membership.directory.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-018 | `membership.detail.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-019 | `membership.directory.read.branch` | BRANCH | read | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-020 | `membership.invitation.issue_staff.organization` | ORGANIZATION | create | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-021 | `membership.invitation.issue_staff.branch` | BRANCH | create | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-022 | `membership.lifecycle.activate.organization` | ORGANIZATION | activate | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-023 | `membership.lifecycle.suspend.organization` | ORGANIZATION | suspend | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-024 | `membership.lifecycle.reactivate.organization` | ORGANIZATION | reactivate | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-025 | `membership.lifecycle.end.organization` | ORGANIZATION | end | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-026 | `membership.lifecycle.activate_staff.branch` | BRANCH | activate | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-027 | `membership.lifecycle.suspend_staff.branch` | BRANCH | suspend | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-028 | `membership.lifecycle.reactivate_staff.branch` | BRANCH | reactivate | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-029 | `membership.lifecycle.end_staff.branch` | BRANCH | end | Institution Administrator, Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-030 | `student.registration.review.organization` | ORGANIZATION | decide | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-031 | `organization.settings.read` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-032 | `organization.settings.manage` | ORGANIZATION | manage | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-033 | `branch.create.organization` | ORGANIZATION | create | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-034 | `branch.update.organization` | ORGANIZATION | update | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-035 | `branch.lifecycle.manage.organization` | ORGANIZATION | manage | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-036 | `branch.settings.read.branch` | BRANCH | read | Branch Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-037 | `branch.settings.manage.branch` | BRANCH | manage | Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-038 | `rooms.read.branch` | BRANCH | read | Branch Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-039 | `rooms.manage.branch` | BRANCH | manage | Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-040 | `academic_structure.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-041 | `academic_structure.manage.organization` | ORGANIZATION | manage | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-042 | `schedule.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-043 | `schedule.manage.organization` | ORGANIZATION | manage | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-044 | `schedule.read.branch` | BRANCH | read | Branch Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-045 | `schedule.manage.branch` | BRANCH | manage | Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-046 | `doctor.assigned_courses.read` | ASSIGNED_RESOURCE | read | Doctor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-047 | `doctor.assigned_lectures.read` | ASSIGNED_RESOURCE | read | Doctor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-048 | `doctor.assigned_rosters.read` | ASSIGNED_RESOURCE | read | Doctor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-049 | `lecture.start.assigned` | ASSIGNED_RESOURCE | start | Doctor | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-050 | `lecture.close.assigned` | ASSIGNED_RESOURCE | close | Doctor | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-051 | `lecture.attendance.read.assigned` | ASSIGNED_RESOURCE | read | Doctor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-052 | `lecture.attendance.record.assigned` | ASSIGNED_RESOURCE | record | Doctor | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-053 | `gate.dashboard.read.branch` | BRANCH | read | Supervisor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-054 | `gate.events.read.branch` | BRANCH | read | Supervisor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-055 | `attendance.gate.manual` | BRANCH | record | Supervisor | EXISTING_LITERAL_REVIEW_REQUIRED | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-056 | `gate.exceptions.read.branch` | BRANCH | read | Supervisor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-057 | `gate.sync_status.read.branch` | BRANCH | read | Supervisor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-058 | `gate.exceptions.resolve.branch` | BRANCH | resolve | None — reserved | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-059 | `attendance.gate.correct` | BRANCH | correct | None — reserved | EXISTING_LITERAL_REVIEW_REQUIRED | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-060 | `attendance.points.manage` | BRANCH | manage | Branch Administrator | EXISTING_LITERAL_REVIEW_REQUIRED | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-061 | `attendance.devices.manage` | BRANCH | manage | Branch Administrator | EXISTING_LITERAL_REVIEW_REQUIRED | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-062 | `devices.status.read.branch` | BRANCH | read | Branch Administrator, Supervisor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-063 | `reports.attendance.aggregate.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-064 | `reports.attendance.aggregate.export.organization` | ORGANIZATION | export | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-065 | `reports.attendance.summary.read.branch` | BRANCH | read | Branch Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-066 | `reports.attendance.summary.export.branch` | BRANCH | export | Branch Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_14_REQUIRED |
| HUD-PERM-067 | `reports.lecture.read.assigned` | ASSIGNED_RESOURCE | read | Doctor | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-068 | `audit.events.read.organization` | ORGANIZATION | read | None — reserved | RESERVED_DISABLED_PILOT | AUTH_OPEN_12_AUD_ERD_REQUIRED |
| HUD-PERM-069 | `audit.events.read.branch` | BRANCH | read | None — reserved | RESERVED_DISABLED_PILOT | AUTH_OPEN_12_AUD_ERD_REQUIRED |
| HUD-PERM-070 | `retention.holds.manage` | BRANCH | manage | None — reserved | EXISTING_LITERAL_REVIEW_REQUIRED | LEGAL_PRIVACY_SECURITY_APPROVAL_REQUIRED |
| HUD-PERM-071 | `role.catalog.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-072 | `permission.matrix.read.organization` | ORGANIZATION | read | Institution Administrator | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-073 | `role.assignment.assign.standard.organization` | ORGANIZATION | assign | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_02_14_REQUIRED |
| HUD-PERM-074 | `role.assignment.assign.privileged.organization` | ORGANIZATION | assign | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_02_14_REQUIRED |
| HUD-PERM-075 | `role.assignment.revoke.organization` | ORGANIZATION | revoke | Institution Administrator | CANDIDATE_ONLY | AUTH_OPEN_01_02_14_REQUIRED |
| HUD-PERM-076 | `delegation.request.organization` | ORGANIZATION | request | None — reserved | RESERVED_DISABLED_PILOT | AUTH_OPEN_12_REQUIRED |
| HUD-PERM-077 | `delegation.decide.organization` | ORGANIZATION | decide | None — reserved | RESERVED_DISABLED_PILOT | AUTH_OPEN_12_REQUIRED |
| HUD-PERM-078 | `delegation.revoke.organization` | ORGANIZATION | revoke | None — reserved | RESERVED_DISABLED_PILOT | AUTH_OPEN_12_REQUIRED |
| HUD-PERM-079 | `platform.organizations.read` | PLATFORM | read | Platform Administrator (separate) | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-080 | `platform.organizations.create` | PLATFORM | create | Platform Administrator (separate) | CANDIDATE_ONLY | AUTH_OPEN_12_PLATFORM_REVIEW_REQUIRED |
| HUD-PERM-081 | `platform.organizations.lifecycle.manage` | PLATFORM | manage | Platform Administrator (separate) | CANDIDATE_ONLY | AUTH_OPEN_12_PLATFORM_REVIEW_REQUIRED |
| HUD-PERM-082 | `platform.subscriptions.manage` | PLATFORM | manage | Platform Administrator (separate) | CANDIDATE_ONLY | AUTH_OPEN_12_PLATFORM_REVIEW_REQUIRED |
| HUD-PERM-083 | `platform.settings.manage` | PLATFORM | manage | Platform Administrator (separate) | CANDIDATE_ONLY | AUTH_OPEN_12_PLATFORM_REVIEW_REQUIRED |
| HUD-PERM-084 | `platform.health.read` | PLATFORM | read | Platform Administrator (separate) | CANDIDATE_ONLY | NONE_PROPOSED |
| HUD-PERM-085 | `platform.audit.read` | PLATFORM | read | None — reserved | RESERVED_DISABLED_PILOT | AUD_ERD_LEGAL_PRIVACY_APPROVAL_REQUIRED |

### 5.1 Existing route permission literals

These exact strings exist in the current Gate Attendance route declarations. Their presence in code does not automatically approve the role mapping below. They must be aligned to the canonical catalogue and tested after policy approval.

| Existing literal | Catalogue candidate | Proposed role assignment | Status |
|---|---|---|---|
| `attendance.gate.manual` | `attendance.gate.manual` | Supervisor | EXISTING_LITERAL_REVIEW_REQUIRED |
| `attendance.gate.correct` | `attendance.gate.correct` | غير ممنوح افتراضيًا | EXISTING_LITERAL_REVIEW_REQUIRED |
| `attendance.points.manage` | `attendance.points.manage` | Branch Administrator | EXISTING_LITERAL_REVIEW_REQUIRED |
| `attendance.devices.manage` | `attendance.devices.manage` | Branch Administrator | EXISTING_LITERAL_REVIEW_REQUIRED |
| `retention.holds.manage` | `retention.holds.manage` | غير ممنوح افتراضيًا | EXISTING_LITERAL_REVIEW_REQUIRED |

### 5.2 Sensitive and currently unassigned capabilities

The following candidates intentionally have no default role assignment:

- `attendance.gate.correct` — restricted correction workflow; original events must remain preserved; independent review and step-up remain prerequisites.
- `gate.exceptions.resolve.branch` — not included in the standard Supervisor template; it changes operational state and needs an approved correction procedure.
- `retention.holds.manage` — legal/privacy authority only; no standard role receives it.
- `audit.events.read.organization`, `audit.events.read.branch`, and `platform.audit.read` — blocked pending AUD-ERD-01/02 Security, Audit, Legal and Privacy review.
- `delegation.*` — disabled for the pilot; no grant authority has been assigned.
- Exports are limited to allow-listed aggregate/summary reports and require the unresolved session/MFA step-up policy before production activation.
- Raw face images, embeddings, liveness payloads, password verifiers, session credentials and MFA secrets are not permissions to be given to any human role.

## 6. Role-to-permission mapping

The five tenant templates are mapped in the JSON by immutable draft role IDs. Their permission counts include the eight shared self-account/session permissions where applicable.

| Role template | Scope | Candidate permission count | Assignment policy |
|---|---|---:|---|
| مدير المؤسسة / Institution Administrator | ORGANIZATION | 38 | PRIVILEGED_TWO_PERSON_APPROVAL |
| مدير الفرع / Branch Administrator | BRANCH | 25 | PRIVILEGED_TWO_PERSON_APPROVAL |
| الدكتور / Doctor | ASSIGNED_RESOURCE | 16 | STANDARD_TEMPLATE_ASSIGNMENT |
| المشرف / Supervisor | BRANCH | 14 | STANDARD_TEMPLATE_ASSIGNMENT |
| الطالب / Student | SELF | 16 | STANDARD_TEMPLATE_ASSIGNMENT |
| Platform Administrator (separate principal) | PLATFORM | 6 | Separate platform bootstrap and approval policy |

### 6.1 Institution Administrator

May:
- Read and administer Organization Memberships and the Organization-owned registry of Branch Memberships inside their own Organization.
- Issue staff invitations within the Organization and child Branches.
- Activate/suspend/reactivate/end eligible Memberships within the Organization, subject to lifecycle invariants and audit.
- Decide Student registration requests within the Organization.
- Create/update/deactivate Branch registry entries owned by that Organization.
- Manage organization-owned settings, academic structure and organization schedules.
- Read/export allow-listed aggregate attendance reports.
- Read the approved built-in role catalogue/matrix and assign standard roles.
- Initiate/approve privileged Institution/Branch Administrator role assignments only through the two-person process.

Cannot:
- Access platform settings/subscriptions through tenant authority.
- Use Organization Membership to read/write Branch gate, device, room or attendance operational records.
- Read raw biometrics or unrestricted individual student data by default.
- Bypass Student admission, verified identity-link or Employee eligibility checks.
- grant roles/permissions beyond the approved catalogue, customize templates, or delegate.

### 6.2 Branch Administrator

May:
- Read Memberships in the exact selected Branch.
- Invite/manage eligible, non-privileged staff Memberships only in the exact Branch.
- Read/update Branch settings and manage rooms, schedules, attendance points and devices in the exact Branch.
- Read/export allow-listed Branch attendance summaries.
- Inspect device status for operational administration.

Cannot:
- Create or administer Organization Memberships.
- Access another or sibling Branch.
- Decide Student admission or alter Student registration outcomes.
- Assign roles, promote themselves, grant Institution Administrator, Branch Administrator or Platform Administrator privileges.
- Manage privileged staff Memberships through the ordinary staff workflow.
- perform gate manual verification or correct attendance solely by virtue of Branch Administrator role.

### 6.3 Doctor

May:
- Read assigned courses, lectures and minimum necessary rosters.
- Start/close only an assigned lecture.
- Use the approved lecture-attendance recording workflow for an assigned lecture.
- Read attendance and reports for assigned lectures only.

Cannot:
- Read all branch students, another Doctor's roster or institution-wide reports.
- Perform daily entry/exit gate operations.
- Manage devices, attendance points, rooms, memberships or roles.
- Create a lecture checkout. Lecture closure is not student gate checkout.
- Manually correct attendance except through a future separately approved capability.

### 6.4 Supervisor

May:
- Read the exact Branch gate dashboard and gate events needed for the duty.
- Perform manual gate identity verification using the approved university card or student number, matching the authoritative Student record, recording the reason and actor.
- Read operational exceptions, synchronization status and device status for the exact Branch.

Cannot:
- Issue/manage Memberships or decide Student registration.
- Provision/rotate/revoke device credentials or manage attendance points.
- Change lecture attendance or decide academic records.
- Correct raw gate events or place/release legal holds by default.
- Read another Branch's gate records or broad academic/student records.

### 6.5 Student

May:
- Read/update allow-listed own profile and security settings.
- List/select only their own current Memberships.
- Claim a preloaded admission or submit/read their own registration request.
- Read their own timetable, attendance and requests.
- Manage their own optional biometric consent via the dedicated consent workflow.

Cannot:
- Activate/approve their own registration or Membership.
- View another student's account, attendance, biometric consent or requests.
- Access staff dashboards, Branch-wide data, device/gate controls, role management or institution reports.
- Read or export their own raw biometric templates; withdrawal deletes the stored template under the accepted biometric policy.

### 6.6 Platform Administrator

The separate Platform role is limited to platform organization registry, subscription, configuration and health functions. The Platform Administrator does not receive tenant Membership lifecycle, academic, attendance, student, biometric or tenant-audit access. The separate platform event-read permission remains unassigned pending audit/privacy approval.

### 6.7 Cross-role capability matrix

Legend: **ALLOW** means a candidate capability is included in the proposed template; **LIMIT** means it is narrowly restricted by the stated resource relationship; **DENY** means no capability is mapped; **RESERVED** means policy/security approval is still required and no role receives it. This is still a draft matrix, not effective authorization.

| Capability domain | Institution Administrator | Branch Administrator | Doctor | Supervisor | Student | Platform Administrator |
|---|---|---|---|---|---|---|
| Own profile, sessions and security | ALLOW — own account | ALLOW — own account | ALLOW — own account | ALLOW — own account | ALLOW — own account | ALLOW — own account |
| Own Membership list/context selection | ALLOW — own Memberships | ALLOW — own Memberships | ALLOW — own Memberships | ALLOW — own Memberships | ALLOW — own Memberships | Separate platform session; not tenant Membership |
| Membership directory/lifecycle | ALLOW — own Organization and its Branch Membership registry | LIMIT — exact Branch, eligible non-privileged staff only | DENY | DENY | LIMIT — own status only | DENY — no tenant Membership control |
| Student admission review | ALLOW — own Organization | DENY | DENY | DENY | DENY — may submit own request only | DENY |
| Organization/Branch registry | ALLOW — own Organization and child Branch registry | DENY | DENY | DENY | DENY | LIMIT — platform institution registry only |
| Branch operational settings, rooms and schedules | LIMIT — organization schedule/structure; no Branch data inheritance | ALLOW — exact Branch | LIMIT — assigned lecture schedule only | DENY | LIMIT — own timetable only | DENY |
| Assigned lecture and academic attendance | LIMIT — organization aggregate reporting only | DENY — no lecture roster by role alone | ALLOW — assigned lectures only | DENY | LIMIT — own records only | DENY |
| Gate monitoring/manual verification | DENY — not in base template | DENY — config only, no manual gate record | DENY | ALLOW — exact Branch; evidence + reason + audit | LIMIT — own gate/attendance record only | DENY |
| Attendance points/device credentials | DENY — no base assignment | ALLOW — exact Branch | DENY | LIMIT — read device status only | DENY | DENY |
| Attendance reports/exports | ALLOW — organization aggregates; restricted export step-up | ALLOW — branch summaries; restricted export step-up | LIMIT — assigned lecture report | LIMIT — operational gate views only | LIMIT — own attendance only | DENY — no tenant reporting |
| Audit events/legal holds | RESERVED — no default grant | RESERVED — no default grant | DENY | DENY | DENY | RESERVED — platform events only after audit/legal review |
| Role catalogue/assignment | ALLOW — read; standard assignment; privileged two-person workflow | DENY | DENY | DENY | DENY | Separate platform role governance only |
| Permission delegation | DENY — disabled in pilot | DENY | DENY | DENY | DENY | DENY — no tenant delegation path |

The matrix clarifies the critical split: **Branch Administrator configures the Branch; Supervisor operates/monitors the gate; Doctor manages assigned lectures; Student sees only self; Institution Administrator manages the Organization and Membership registry; Platform Administrator remains on the separate platform boundary.**

## 7. Role assignment and lifecycle governance

### 7.1 Standard roles

The Institution Administrator may assign an approved standard template to an eligible existing Membership using the standard assignment workflow, after checking:
- Membership is active and its scope matches the template.
- Student assignment has a verified active Student identity link.
- Doctor/Supervisor assignment has an eligible active Employee record and any required academic/operational assignment relation.
- Target User is not the acting administrator.
- Template version is approved, current and immutable.
- The assignment and audit event commit atomically.

Branch Administrators cannot assign templates in the pilot. A staff invitation does not activate a role. Invitation acceptance proves contact control only; the separately approved role assignment is required.

### 7.2 Privileged roles

Institution Administrator and Branch Administrator are elevated roles. Their assignment requires:
- Two distinct, already-authorized Institution Administrators.
- One initiator and one independent approver.
- Neither actor is the target User.
- Mandatory reason and audit event.
- Fresh authentication/MFA step-up once AUTH-OPEN-01/02/14 policy is approved.
- Transactional protection of the last active Institution Administrator.

There is no self-promotion and no client-side first-admin bootstrap. The first Institution Administrator is provisioned using a documented out-of-band institution-authorized bootstrap process; that process remains a deployment blocker.

### 7.3 Role assignment state

Role assignment must not become effective unless Membership is active, the underlying User is active, the template version is approved, target eligibility is satisfied, declared Membership-scope compatibility passes, and any independent approval is complete. Pending/suspended/revoked/expired assignments grant nothing.

RoleAssignment lifecycle is separate from Membership lifecycle:

| Current state | Allowed next states | Terminal? |
|---|---|---:|
| `pending` | `active`, `revoked`, `expired` | No |
| `active` | `suspended`, `revoked`, `expired` | No |
| `suspended` | `active` after fresh approval/revalidation, `revoked`, `expired` | No |
| `revoked` | None; new assignment ID required | Yes |
| `expired` | None; new assignment ID required | Yes |

When a Membership is suspended, all active RoleAssignments become suspended in the same transaction; none can authorize while the Membership is suspended. When a Membership is ended, pending/active/suspended assignments become revoked and terminal. Reactivating the Membership does not reactivate its old RoleAssignments; each assignment requires a new review and approval against the current template and combination policy. Role changes are audited and never mutate Membership scope or historical attendance.

### 7.4 Role templates and policy publication

- Tenant templates are built-in, versioned and immutable during the pilot.
- No institution-specific custom role templates in the pilot.
- Permission keys cannot be silently renamed or reused; retirement requires a new version and migration plan.
- Role-template publication requires a reviewed policy version and explicit approval; no Draft permission can become effective.
- No direct per-user permission grant and no delegation in this pilot. Up to two active role assignments may attach to one Membership, but only an exact approved combination is effective.

## 8. Authorization evaluation contract

The application service must evaluate every protected request in this order:

1. Authenticate the server-side Session and global User.
2. Resolve exactly one selected Membership, or a separate Platform principal where the endpoint is platform-only.
3. Validate Session ownership, context version, Membership state and User ownership.
4. Load every active RoleAssignment attached to that exact Membership, validate each assignment's state/version/provenance, and confirm that the complete role-ID set exactly matches an approved combination-policy entry. A single-role set follows the single-role approval path; a multi-role set requires the additional independent approval.
5. Compute the permission union only from those active approved assignments on the selected Membership. Preserve the source RoleAssignment for each permission decision so revocation removes only the relevant contribution.
6. Resolve target resource and its authoritative Organization/Branch ownership from the database, not request identifiers.
7. Enforce exact scope and each permission's resource relationship predicate (assigned lecture, own Student record, etc.); the union never widens any predicate.
8. Enforce User/Student/Employee/Organization/Branch lifecycle status and mandatory hard-deny rules.
9. Apply required step-up/MFA and independent-approval conditions.
10. Deny if permission/policy/role set is missing, Draft, stale, unavailable, unapproved or ambiguous.
11. Perform the business operation and mandatory audit persistence in one transaction where state changes.
12. Return success only after commit. Notifications are post-commit.

The AuthorizationPort must receive the authenticated User, current Session and exactly one selected Membership (or separate Platform subject), requested permission and resolved resource scope. It must never accept client-supplied permission arrays or role labels as proof.

### 8.1 Error behavior

- Missing/invalid Session: 401.
- Authenticated User without eligible selected Membership or without permission: 403, except non-enumerating 404 where target existence itself is protected.
- Foreign/mismatched Membership or resource: fail closed; do not leak target details.
- Stale context/policy version or conflicting state transition: 409.
- Authorization dependencies unavailable or unapproved policy: 503/deny; never fall back to allow.
- Audit persistence failure for an auditable state change: rollback the state change.

Exact HTTP mappings must follow the existing API error contract and be approved when endpoints are bound to canonical permission keys.

## 9. OpenAPI, screen and requirements traceability

The current Identity OpenAPI draft contains 34 operations / 22 logical interface identifiers. Its RBAC, Membership and reviewer operations still contain `x-authz: TBD`; this catalogue does not invent or silently insert permission keys into those operations.

| Existing interface | Operation area | Candidate catalogue relationship | Current boundary |
|---|---|---|---|
| IF-AUTH-003 | List/select own Membership context | `memberships.list_self`, `memberships.select_self` | Self-only; selected Membership must be server-validated |
| IF-IDENTITY-001 | Claim preloaded admission | `student.admission.claim_self` | Authoritative matching workflow |
| IF-IDENTITY-002 | Submit own Student registration | `student.registration.submit_self` | Self-only; request does not create active Membership |
| IF-IDENTITY-003 | Decide Student registration | `student.registration.review.organization` | Institution reviewer; currently x-authz TBD |
| IF-IDENTITY-004 | Create staff invitation | Organization or Branch invite candidate | Exact scope and inviter grant ceiling; x-authz TBD |
| IF-IDENTITY-005 | Accept staff invitation | Account/contact proof | Does not assign an effective role by itself |
| IF-MEM-001 | Read Membership list/detail | Organization or exact Branch read candidate | x-authz TBD |
| IF-MEM-002-PROPOSAL | Membership removal proposal | No canonical permission assigned | Unapproved proposal; must not be enabled |
| IF-RBAC-001 | List role templates | `role.catalog.read.organization` | x-authz TBD; templates remain Draft |
| IF-RBAC-002 | Read permission matrix | `permission.matrix.read.organization` | x-authz TBD; Draft view only |
| IF-RBAC-003 | Assign role to Membership | Standard/privileged assignment candidates | x-authz TBD; two-person elevated assignment |
| IF-RBAC-004 | List/request/decide/revoke delegation | Delegation candidates | Disabled in pilot; x-authz TBD |

Related existing acceptance/design references: HUD-03.18 criteria HUD-RBAC-01..12 and HUD-DEL-01..05; role workspace descriptions in HUD-03.7; Membership admin screens in HUD-03.17. These are design references, not authorization implementation evidence.

Requirement references inherited from the existing contract include REQ-021..025, HUD-FR-USER-002/003, HUD-FR-SEC-006/026, HUD-FR-AUD-002/003, HUD-FR-AUTH-001/002 and HUD-FR-TEN-007/008/009/010 where applicable. The canonical SRS identifiers are not renamed or recreated here.

## 10. Test obligations

A machine-readable contract catalogue is defined separately as `tests/contracts/rbac_permission_catalog_contracts.json`. It contains 92 Given/When/Then test obligations covering:
- default-deny, role-label spoofing and selected-Membership isolation;
- Organization/Branch/Platform boundaries and the narrow Organization Membership-registry exception;
- role-specific Doctor/Supervisor/Student restrictions;
- invitation/admission and Student/Employee eligibility;
- standard and privileged role assignment / two-person approval;
- last-administrator safety, revocation, transaction and audit atomicity;
- exact approved role-set composition, same-Membership-only permission union, no transitive combinations, assignment provenance and concurrency;
- exports, biometric protection and disabled delegation;
- PostgreSQL direct-login, RLS/GRANT and concurrency evidence;
- frontend navigation versus backend authorization.

All 92 are specified only and not functionally executed. PostgreSQL cases must use direct `hudoorak_app` LOGIN for application assertions; a separate admin connection is only for disposable fixture setup/cleanup. No `SET ROLE` substitution is accepted as proof of direct app permissions.

## 11. Approval and rollout gates

| Decision | Engineering baseline in this document | Approval still required |
|---|---|---|
| Five tenant role families | Defined | Institution confirms role responsibility and delegation |
| Scope/relationship semantics | Defined | Security review of enforcement and tenant isolation |
| Candidate permission keys | 85 entries, draft identifiers | Canonical product/security approval and stable version |
| Multiple active roles per Membership | Owner-approved design; exact-set, versioned allowlist; two-person approval for multi-role sets; no permission union across Memberships | Institution approves specific combinations; Security approves conflict/SoD checks; current approved combination list remains empty |
| No template customization/direct grants/delegation | Disabled in pilot; multi-role sets separately allowlisted | Institution/Security approval for each exact role set and delegation remains disabled |
| Institution/Branch Administrator assignment | Two distinct Institution Admins | Institution appoints authorized approvers and first-admin bootstrap |
| Student registration decision | Institution Administrator | University confirms actual admissions authority |
| Export step-up | Required before enablement for restricted export | Session/MFA policy approval |
| Audit-read / legal hold | No role grants | Security, Audit, Legal and Privacy approval |
| API mapping | Existing interfaces documented | Canonical permission IDs and x-authz metadata review |
| Persistence model | Not designed/approved by this document | Gate B physical schema, security and PostgreSQL review |

AUTH-OPEN-12 remains **OPEN** until canonical permission identifiers, five role mappings, exact multi-role combination policy, assignment provenance/governance, Platform boundary, cache/revocation semantics, delegation policy, MFA step-up and audit boundaries receive the required approval. This document alone does not close Gate B or authorize implementation.

### 11.1 Multi-role assignment and permission provenance

A future persistence model must represent one RoleAssignment row per role-template assignment, rather than storing a comma-separated role list on Membership. The pilot allows at most two active assignments per Membership, and the count must be enforced transactionally under a Membership row lock.

Each assignment must retain:
- User and exact Membership IDs;
- immutable role-template ID and version;
- assignment state and effective/revocation timestamps;
- grantor and, for multi-role or privileged assignments, independent approver;
- mandatory reason/source reference;
- active combination-policy version and request/correlation reference.

Adding a role must lock/revalidate the Membership first, then its RoleAssignment rows in stable ID order; calculate the resultant exact role set; check the two-role cap, Membership-scope compatibility, allowlist and hard incompatibilities; obtain two distinct authorized Institution Administrator approvals for a multi-role set; and commit assignment + audit atomically. The combination policy itself requires Institution Operations and Security approval before publication. Concurrent additions must not create a transient or final unapproved set.

Removing a role must invalidate the effective permission calculation immediately. The resulting set must itself be a valid single-role baseline or an exact approved set; an unapproved intermediate or final set is denied. If another role in the same still-approved set independently supplies a permission, that permission remains and its remaining source must be recorded. No stale effective-permission cache may preserve a removed role's contribution. The implementation must retain provenance for positive and negative authorization decisions.

Membership suspension suspends all active assignments atomically. Membership ending revokes all assignments terminally. Membership reactivation does not automatically re-enable any old role assignment.

A multi-role addition requires two distinct authorized Institution Administrators as initiator and approver; neither may be the target User. A role-composition policy itself requires Institution Operations and Security approval before publication. This requirement is additional to, and does not replace, the two-person approval for elevated Institution/Branch Administrator assignments.

## 12. Explicit non-actions and next implementation boundary

This work is a documentation and machine-readable specification update only. It does not:
- alter `backend/`, current route permissions or AuthorizationPort behavior;
- set `x-authz` or `x-required-permission` in OpenAPI;
- create identity/security ORM models or Alembic revisions;
- add tables, functions, GRANT/REVOKE, RLS policies or database roles;
- change `hudoorak_dev`, `hudoorak_migration_test` or any database;
- enable a role, permission, direct grant or delegation;
- edit the Figma screens or claim that static mockups enforce authorization.

Next technical work, after approval, is to finalize the policy version and assignment model, bind canonical keys to exact existing/new interfaces, add negative and positive AuthorizationPort/API contracts, and only then design the physical RBAC persistence schema. PostgreSQL direct-login privilege tests and tenant-isolation tests remain mandatory before any permission can become effective.
