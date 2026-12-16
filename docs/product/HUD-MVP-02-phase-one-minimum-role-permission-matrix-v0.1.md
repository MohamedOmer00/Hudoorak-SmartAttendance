# HUD-MVP-02 — Phase One Minimum Role & Permission Matrix Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-MVP-02 |
| Version | 0.1 |
| Status | OWNER DECISION PROPOSAL — NOT APPROVED / NOT ACTIVE |
| Pilot | One institution, one branch, one gate, fewer than 500 students |
| Scope | Minimum RBAC for Phase One only |

## 1. Why this proposal exists

The current identity work deliberately keeps effective RBAC fail-closed. The canonical permission catalogue and approved role-combination allowlist are not yet operational. The Phase One product needs a small, understandable permission set so implementation can proceed without inventing broad administrator powers.

This proposal narrows the first release. It does not close AUTH-OPEN-12, Gate B, or authorize production grants/RLS/route activation. It requires owner review and then the relevant institution/security approval before operational use.

## 2. Important distinction: identity type is not a role

- **User** is the login identity.
- **Membership** connects the User to one institution or branch.
- **Student / Employee** are institutional records linked to the User/Membership.
- **Role** grants a bounded set of operational permissions within one selected Membership.
- A Student or Employee record does not automatically grant administrative permissions.

A student account receives self-service access because of its own record and approved self-service policy, not because the word "Student" is treated as a privileged role. An employee account is invite-only; extra operational permissions require an explicit role assignment.

## 3. Proposed Phase One roles

For the first pilot, operational role sets should contain exactly one active role per Membership. The underlying model can retain the future ability to represent multiple assignments, but multi-role combinations and delegation remain disabled until explicitly approved. This avoids ambiguous permission unions in the first release.

| Role | Scope | Intended operator |
|---|---|---|
| Institution/Branch Manager (مدير) | Exact pilot Branch for Phase One | Manages the pilot branch's users, roster, schedule, attendance operations and devices |
| Doctor (دكتور) | Assigned courses/lectures within the pilot Branch | Manages attendance for assigned lectures only |
| Supervisor (مشرف) | Exact pilot Branch / approved gate points | Operates gate exception/manual attendance and monitors gate status |
| Student (طالب) | Own account and own student record | Self-service read-only access |
| Employee (موظف) | Own account and own employee record | Self-service read-only access |
| Platform Administrator | Platform scope only; not a pilot branch role | Reserved for platform operations; no default access to student/attendance data |

For the initial one-branch pilot, "مدير" is branch-scoped. Do not infer institution-wide or platform-wide authority from the display label.

## 4. Proposed minimum permissions

Permission keys below are candidate identifiers for review only. They must not be wired into runtime policy until the canonical catalogue is approved.

| Candidate permission | Manager | Doctor | Supervisor | Student | Employee |
|---|:---:|:---:|:---:|:---:|:---:|
| account.self.read | ✓ | ✓ | ✓ | ✓ | ✓ |
| account.self.update_limited | ✓ | ✓ | ✓ | ✓ | ✓ |
| student.roster.read_branch | ✓ | Assigned students only | ✓ if needed for gate verification | — | — |
| student.roster.import | ✓ | — | — | — | — |
| staff.invite_branch | ✓ | — | — | — | — |
| membership.role.assign_branch | ✓, excluding Manager/Platform grants | — | — | — | — |
| course.read_assigned | ✓ | ✓ | — | — | — |
| lecture.attendance.record_assigned | ✓ | ✓ | — | — | — |
| lecture.attendance.read_assigned | ✓ | ✓ | — | — | — |
| attendance.gate.read_branch | ✓ | — | ✓ | Own records only | Own records only |
| attendance.gate.manual | ✓ | — | ✓ | — | — |
| attendance.gate.correct | ✓ with reason and audit | — | only if separately approved; default deny | — | — |
| attendance.device.read_branch | ✓ | — | ✓ | — | — |
| attendance.device.manage_branch | ✓ | — | — | — | — |
| attendance.report.read_branch | ✓ | Assigned lectures only | Gate summary only | Own records only | Own records only |
| attendance.report.export_branch | ✓ | Assigned lecture subset only if approved | Gate subset only if approved | — | — |
| audit.read_branch | restricted audit view only | — | own gate-operation evidence only if approved | — | — |

### 4.1 Restrictions that apply to every role

- All permissions are evaluated against exactly one server-resolved Membership.
- No permission union across Memberships.
- Branch-scoped users cannot access sibling Branches or Organization-wide administration.
- The client cannot submit a role label, permission list, actor ID or tenant scope as proof of authority.
- Users cannot assign roles to themselves or approve their own elevated role grant.
- Manager cannot grant Platform Administrator or create another Manager by default.
- Doctor can act only on assigned courses/lectures and their authorized students.
- Supervisor cannot change course, lecture, roster, password or role data.
- Student and Employee self-service is read-only for attendance; neither can edit or correct attendance.
- Manual gate attendance requires a verification method and non-empty reason; it is visibly distinct from face-recognized attendance.
- Sensitive actions must be audited; audit failure must prevent the state change.
- Unknown, unapproved, expired or unavailable policy means deny.

## 5. Account creation and linking rules for Phase One

| Account/record | Proposed creation path | Guardrail |
|---|---|---|
| First pilot Manager | One-time controlled bootstrap by an authorized project/institution operator | No public manager registration; remove bootstrap path after initial setup |
| Additional Manager | Invitation/approval by an independently authorized institution authority | No self-grant; second-person approval recommended for privileged grants |
| Doctor | Invitation by Manager after institution confirms staff identity | Only assigned courses/lectures become accessible |
| Supervisor | Invitation by Manager after institution confirms appointment | Gate-specific permissions only |
| Student | Import from approved admission roster, then claim/link account | No automatic merge by name similarity; resolve collisions |
| Employee | Invitation-based account and institution employee record | No open self-registration as employee |
| Platform Administrator | Separate platform-controlled provisioning | Never created by a branch Manager |

The first manager bootstrap authority, institutional roster source, and staff appointment source must be confirmed by the institution. This document does not assert that a project developer may appoint real university staff.

## 6. Deferred for later releases

- Delegation and temporary grants.
- Multiple concurrent operational roles per Membership and role-combination policies.
- Custom institution role templates.
- Organization-wide manager inheritance into branches.
- Fine-grained export permission variants beyond the initial approved reports.
- Advanced separation-of-duties workflows, multi-party approvals beyond the initial privileged bootstrap.
- Platform support impersonation or break-glass access.
- Dynamic ABAC policy authoring.

These are deferred features, not reasons to weaken the Phase One branch/resource checks.

## 7. Decisions required before implementation

1. Confirm the Phase One role names and scope.
2. Confirm whether the proposed single-active-role-per-Membership policy is acceptable for the pilot.
3. Confirm the exact permissions granted to Manager, Doctor and Supervisor, especially manual correction, device management, audit visibility and report export.
4. Confirm who at the institution may approve the first Manager, Doctors, Supervisors and student roster source.
5. Security/Database review must approve the canonical permission catalogue, assignment lifecycle, audit integration and enforcement tests.
6. AUTH-OPEN-12 and the relevant Gate B blockers must be closed before effective role grants or protected admin route activation.

## 8. Acceptance tests required

- Role cannot access a sibling Branch.
- Doctor cannot read or modify unassigned lectures.
- Supervisor cannot change student roster or role assignments.
- Student and Employee cannot change their own attendance.
- Manager cannot grant self or another user Platform authority.
- Pending/suspended/ended Membership denies protected operations.
- Pending/suspended/revoked/expired RoleAssignment contributes no permission.
- Changing role or Membership context invalidates stale authorization.
- Unknown permission key denies.
- Client-supplied organization_id, branch_id, role or permission list never establishes authority.
- Role change and audit evidence commit atomically.
- Revoked device cannot submit gate events even if the local client still has a cached credential.

**Current result:** proposal only. No role/permission is active, no production grant or RLS policy is changed, and no new runtime behavior is claimed.
