# HUD-03.17 — Organization, Branch and Membership Administration Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.17 |
| Version | 1.0 |
| Status | ACCEPTED — administrative screen-design baseline |
| Date | 2026-12-11 |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.5 |
| Related architecture | ADR-HUD-002-001 — Modular Monolith; ADR-HUD-002-002 — Web Frontend Architecture |
| Related requirements | HUD-01 — Organization/Branch Isolation, Memberships, Roles, Invitations, Least Privilege |

## 1. Purpose and scope

This work item defines three administrative web screens that were missing from the existing Figma inventory:
1. Platform administrator — institution directory.
2. Institution administrator — branch management.
3. Institution administrator — users and memberships.

The screens follow the approved multi-tenant model. A unified user account is distinct from institution memberships, role assignments, and student/employee domain records. A branch is owned by one institution; users, devices, rooms, schedules, and attendance records must remain within the permitted organization/branch scope.

The screens are static design assets. They do not create organizations, branches, invitations, users, or membership records in the running backend.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Figma frame |
|---|---|---|---|
| ORG-01 | Organization Directory — Platform Admin | `/platform/organizations` | `54:1028` |
| BRANCH-01 | Branch Management — Institution Admin | `/institution/branches` | `54:1127` |
| USER-01 | Users and Memberships — Institution Admin | `/institution/users` | `54:1221` |

The corresponding creation/detail route patterns are registered in HUD-03.2 v1.5:
- `/platform/organizations/new`
- `/platform/organizations/:organizationId`
- `/institution/branches/new`
- `/institution/branches/:branchId`
- `/institution/users/invitations/new`
- `/institution/users/:userId/memberships/:membershipId`

These are route definitions, not proof that corresponding route pages or APIs have been implemented.

## 3. ORG-01 — Platform organization directory

### 3.1 Purpose and audience

The screen is intended for an authorized platform administrator to find institutions, review their high-level setup/operational status, and enter permitted institution details.

### 3.2 Screen content

- Search by institution name or identifier.
- Filter by institution status and subscription.
- Summary cards for total, active, and setup-pending institutions.
- Institution list with identifier, name, parent/university context, branch count, and status.
- Selected-institution summary and branch context.
- A platform-boundary notice explaining that platform administration does not automatically authorize access to institution student records or biometric data.
- Entry points to view institution details and create a new institution.

The displayed institution counts, statuses, and names are illustrative UI data only. They are not production metrics.

### 3.3 Authority boundary

The platform administrator may manage platform-level institution lifecycle and subscription operations only through explicit platform permissions. Platform-wide visibility does not imply unrestricted access to student attendance, academic records, biometric templates, or institution-owned content. Any exceptional support access must be separately granted, purpose-limited, time-limited where applicable, and audited.

## 4. BRANCH-01 — Institution branch management

### 4.1 Purpose and audience

The screen is intended for an authorized institution administrator to manage branches belonging to the active institution.

### 4.2 Screen content

- Search branches by name or identifier.
- Filter by branch status and location.
- Summary cards for total branches, active branches, and setup-pending branches.
- Branch list with identifier, name, location, and status.
- Selected branch detail panel.
- Branch operating-scope summary.
- A branch-isolation notice.
- Entry points to branch settings and branch creation.

The pilot context is represented by كلية التنمية البشرية — جامعة أم درمان الإسلامية, with مجمع العرضة shown as the first pilot branch. Other branch entries and counts are illustrative placeholders, not assertions that additional real branches exist.

### 4.3 Branch ownership and isolation

- Every branch belongs to exactly one institution.
- The backend must verify the institution scope before reading or changing a branch.
- A user, device, room, timetable, or attendance record cannot be assigned across institution boundaries.
- Institution administrators can manage only branches covered by their granted institution scope.
- A branch administrator must not gain institution-wide access by changing a URL or request parameter.
- Branch deactivation, deletion, or archival must follow lifecycle rules and must not silently orphan historical attendance or audit data.

## 5. USER-01 — Institution users and memberships

### 5.1 Purpose and audience

The screen is intended for authorized institution administrators to find users and review their institution memberships, invitations, branch context, status, and explicitly granted permissions.

### 5.2 Screen content

- Search by name, account/user identifier, student/employee number, or phone where authorized.
- Filter by membership category, branch, and status.
- Summary cards for active memberships, staff, and pending invitations.
- Directory rows showing account identity, membership context, branch, role/permission summary, and status.
- Selected-membership detail panel.
- A least-privilege notice.
- Entry points to inspect membership/permissions and invite an eligible staff member.

The displayed names, identifiers, counts, and invitation statuses are synthetic examples. They are not live user records. No real personal name is used in the final sample rows.

### 5.3 Account, membership, and domain-record separation

The screen must not collapse these concepts:
- User account: the person's unified authentication identity.
- Membership: the person's relationship with one institution and optionally a branch scope.
- Role/permission assignment: the capabilities granted within a defined scope.
- Student or employee record: institution-specific academic/employment data.

A person may have multiple memberships, and the active membership is a context choice validated by the backend. Changing membership context must not merge accounts or grant privileges that were not assigned.

### 5.4 Staff invitations

The invitation entry point is for eligible staff only, consistent with the approved invite-only employee onboarding policy. An institution administrator must not create a staff account by silently bypassing the invitation/acceptance workflow.

The invitation flow must:
- Validate the inviter's permission and institution scope.
- Collect only the minimum required invitee information.
- Issue a time-limited, single-use invitation challenge.
- Avoid exposing invitation secrets in logs or analytics.
- Record inviter, target institution/branch scope, invitation state, expiry, and acceptance/revocation events.
- Prevent an invitation from granting more permissions than the inviter is authorized to delegate.

Student registration remains governed by the approved preloaded-admission-list or reviewed self-registration paths; this staff-invitation screen does not replace those flows.

## 6. Authorization and privacy invariants

1. The backend is the authority for authentication, tenant isolation, resource ownership, and permission checks.
2. Frontend navigation visibility and route guards are usability controls, not security boundaries.
3. Platform-wide institution management does not imply automatic access to institution-owned student, attendance, or biometric data.
4. Every branch belongs to one institution, and branch-scoped resources must be checked against that institution.
5. Institution users and memberships are queried only within the active authorized institution/branch scope.
6. A role label or job title alone does not grant permissions.
7. Membership switching is validated against active memberships and permissions on the server.
8. Invitation creation is staff-only and requires explicit delegation permission.
9. A user cannot grant permissions that exceed the user's own delegation scope.
10. Deactivation/archival must preserve required historical and audit references.
11. Search, filters, counts, and detail endpoints must not leak records outside the caller's scope.
12. Sensitive personal and biometric data must not be included in broad directory responses unless strictly required and explicitly authorized.
13. All create/update/deactivate/invite/revoke/permission-change operations must create appropriate audit evidence without storing secrets.
14. Sample names, identifiers, metrics, and statuses in the Figma frames are mock data only.

## 7. Reusable design-system integration

The three screens reuse the existing application shell and design-system components:
- Shared app header and role-aware right sidebar.
- Input components for search/filter fields.
- Cards for high-level metrics and detail summaries.
- Status badges for institution, branch, membership, and invitation state.
- Alerts for tenant-isolation and least-privilege guidance.
- Secondary actions for details/settings.
- Primary actions for create institution, add branch, and invite staff.

The screens use the established semantic color and typography variables and reusable component instances. They are editable Figma frames, not flattened screenshots.

## 8. Visual and structural validation

All three final screens were rendered and reviewed.

| Check | Organization Directory | Branch Management | Users and Memberships |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 100 | 95 | 102 |
| Reusable component instances | 21 | 21 | 22 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |
| Shared app shell | Pass | Pass | Pass |
| Required content check | Pass | Pass | Pass |

Total reusable component instances: 64.

Privacy correction: the initial user-directory sample included a real person's name. It was replaced in both visible occurrences with the generic label "طالب تجريبي" before the final audit. The final screen contains no occurrence of that personal name.

The audit verifies frame dimensions, shared shell presence, expected content, absence of flattened image fills, and direct-child bounds within the main workspace and nested frames. It is a design-structure check, not a browser accessibility audit or functional test.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-ORG-01 | Platform administrator can conceptually locate institutions and inspect summary details | ORG-01 |
| HUD-ORG-02 | Platform boundary notice distinguishes institution administration from student/biometric access | ORG-01 |
| HUD-ORG-03 | Institution create/detail route patterns are included in sitemap | HUD-03.2 v1.5 |
| HUD-BR-01 | Institution administrator can conceptually list/filter branches within the institution | BRANCH-01 |
| HUD-BR-02 | Pilot branch مجمع العرضة is represented without inventing real additional branches | BRANCH-01 |
| HUD-BR-03 | Branch isolation is clearly communicated | BRANCH-01 |
| HUD-BR-04 | Branch create/detail route patterns are included in sitemap | HUD-03.2 v1.5 |
| HUD-USER-01 | Institution user directory represents account, membership, branch, role/permission and status separately | USER-01 |
| HUD-USER-02 | Least-privilege guidance is visible | USER-01 |
| HUD-USER-03 | Staff invitation entry point is provided without replacing student registration flows | USER-01 |
| HUD-USER-04 | Invitation and membership route patterns are included in sitemap | HUD-03.2 v1.5 |
| HUD-ADMIN-01 | All three frames pass the final structural checks | Figma audit |
| HUD-ADMIN-02 | All three frames were visually reviewed | Final Figma screenshots |
| HUD-ADMIN-03 | No flattened image nodes or real personal names remain in the sample screens | Figma audit and text inspection |

## 10. Completion status and boundaries

HUD-03.17 — Organization, Branch and Membership Administration Screens is complete and accepted as a design baseline.

The three editable Figma frames have been created, visually reviewed, privacy-corrected, structurally checked, and mapped into the updated route catalogue.

This acceptance does not mean that institution CRUD, branch CRUD, user-directory APIs, invitation issuance/acceptance, membership assignment, permission delegation, or audit persistence have been implemented or tested. Those remain engineering tasks for the relevant backend and frontend implementation phases.
