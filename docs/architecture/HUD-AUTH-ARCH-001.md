# HUD-03-A: Accounts, Memberships, Roles and Permissions

Document ID: HUD-AUTH-ARCH-001
Version: 1.0
Status: APPROVED
Project: Hudoorak SmartAttendance

## 1. Purpose

Establish a secure identity, membership, role and permission
architecture for Hudoorak.

The architecture supports multiple institutions and branches
while maintaining a single personal account per user.

## 2. Approved Architecture Decisions

- HUD-AUTH-001: User is independent from Student and Employee.
- HUD-AUTH-002: One User may have memberships in multiple organizations.
- HUD-AUTH-003: Membership connects User to Organization.
- HUD-AUTH-004: Role defines a reusable functional role.
- HUD-AUTH-005: Permission represents an atomic authorization capability.
- HUD-AUTH-006: RolePermission connects roles to permissions.
- HUD-AUTH-007: MembershipRole assigns roles to memberships.
- HUD-AUTH-008: Roles support organization and branch scopes.
- HUD-AUTH-009: UserSession manages authenticated sessions.
- HUD-AUTH-010: Organization and branch isolation is mandatory.
- HUD-AUTH-011: Audit actor_id remains a string identifier.
- HUD-AUTH-012: Attendance authorization integrates through
  AttendanceAdminPrincipal without bypassing existing checks.

## 3. Core Entities

### User
Personal account containing login identifiers and password hash.

### Membership
Connects a User to an Organization.

Statuses:
- pending
- active
- suspended
- revoked

A User may have only one membership per Organization.

### Role
Reusable role definition.

Initial built-in roles:
- organization_admin
- doctor
- supervisor
- student

Organization-specific custom roles may be supported.

### Permission
An atomic capability identified by a stable code.

Examples:
- students.view
- students.manage
- attendance.view
- attendance.points.manage
- attendance.devices.manage
- attendance.correct
- reports.view
- users.manage
- memberships.manage
- roles.manage

### RolePermission
Maps roles to permissions.

### MembershipRole
Assigns a role to a membership.

A null branch_id means organization-level scope.
A non-null branch_id means branch-level scope.

The branch must belong to the same organization as the membership.

### UserSession
Stores a hash of the session token, never the raw token.

Supports expiration, revocation and last-use tracking.

## 4. Authorization Rules

1. Inactive users cannot authenticate.
2. Only active memberships may be used.
3. Expired memberships cannot authorize requests.
4. Suspended and revoked memberships cannot authorize requests.
5. Branch-scoped roles cannot authorize another branch.
6. Branch and organization identifiers must match.
7. Users cannot grant permissions they are not authorized to delegate.
8. Missing authorization infrastructure must fail closed.
9. Unauthenticated requests return HTTP 401.
10. Authenticated requests without permission return HTTP 403.
11. Unavailable authorization infrastructure returns HTTP 503.

## 5. Attendance Integration

The authorization service will produce the existing
AttendanceAdminPrincipal:

- user_id
- organization_id
- branch_id
- permissions

The existing attendance API dependency remains fail-closed.

The trusted authorization context must not be derived from
unverified organization or branch identifiers supplied by clients.

## 6. Audit

Audit actor_id remains String(128).

The actor_type field distinguishes users, local administrators,
devices and automated services.

Sensitive operations must generate auditable events.

## 7. Database Strategy

SQLAlchemy models are implemented and tested before migrations.

SQLite and PostgreSQL compatibility must be reviewed.

Unique constraints and partial indexes must handle nullable
branch scopes correctly.

Composite foreign keys must prevent cross-organization branch links.

No existing database is modified until migration review and approval.

## 8. Implementation Sequence

1. Model design and registration.
2. Model relationship and constraint tests.
3. Membership application services.
4. Role and permission services.
5. Authorization service.
6. Attendance API integration.
7. Authentication and session management.
8. Migration review and execution.
9. Full security and integration tests.

## 9. Scope Boundary

HUD-03-A covers accounts, memberships, roles, permissions,
authentication and sessions.

Student and Employee account linking belongs to HUD-03-B.

Biometric enrollment and consent workflows remain separate
and must retain their existing privacy and security requirements.

## 10. Change Control

This document records approved architecture decisions.

Implementation must preserve existing local changes.

No Git commit, push, merge or pull request is authorized by this document.
