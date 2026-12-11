# HUD-03.17 — Organization, Branch and Membership Administration Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.17 |
| Version | 1.0 |
| Status | ACCEPTED — organization, branch and membership screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.4 |
| Related identity flows | HUD-03.1 — Identity and Onboarding User Flows |
| Related account screens | HUD-03.16 — Unified Profile, Account Security and Active Session Screens |
| Related architecture | ADR-HUD-002-001 — Modular Monolith; ADR-HUD-002-002 — Web Frontend Architecture |
| Related security | HUD-02.3 — Tenant Isolation and Component Contracts; HUD-02.5 — Runtime and Deployment Architecture |

## 1. Purpose and scope

This work item designs three management screens for:
- Platform-level institution directory.
- Institution-level branch management.
- Institution-level user and membership administration.

It fills a gap between the role dashboards already designed and the operational workflows that require administrators to find institutions, manage branches, and manage people within a clear organization/branch scope.

The screens use existing routes in HUD-03.2. They do not create a new application, a new default role, or a new authorization model.

The first pilot institution is the Human Development College, Omdurman Islamic University, Al-Arda campus. The sample institution name and Al-Arda branch are used to make the pilot context recognizable. Other branch and organization entries and all numeric counters in these screens are illustrative placeholders.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Role | Figma frame |
|---|---|---|---|---|
| ORG-01 | Organization Directory | /platform/organizations | Platform administrator | 54:1028 |
| BR-01 | Branch Management | /institution/branches | Institution administrator | 54:1127 |
| USER-01 | Users and Memberships | /institution/users | Institution administrator | 54:1221 |

These routes already exist in HUD-03.2 — Screen Inventory and Navigation Sitemap v1.4. This work item adds screen detail but does not require a route-catalogue version change.

## 3. ORG-01 — Organization Directory

### 3.1 Purpose

Provide the platform administrator with a directory of institutions and a safe, high-level view of their setup and operational lifecycle.

### 3.2 Filters

The screen includes:
- Institution name or identifier search.
- Institution status.
- Subscription/plan filter.

The filters must be resolved and authorized by the backend. A platform directory view is not a backdoor into institution attendance, biometric, or academic records.

### 3.3 Summary indicators

The screen shows illustrative values for:
- Total institutions.
- Active institutions.
- Institutions in setup.

These are design placeholders, not production platform metrics.

### 3.4 Institution list

Each list entry identifies:
- Institution ID.
- Institution name.
- University/parent context where applicable.
- Branch count.
- Institution lifecycle status.

The pilot institution appears as:
- College: Human Development College.
- University: Omdurman Islamic University.
- Branch count in the sample: one.

The ORG-0001 identifier is a Figma example, not a claim that this is the institution's production database ID.

### 3.5 Selected institution summary

The detail panel displays the selected institution's name and university, plus the current pilot branch, Al-Arda.

The panel includes a privacy boundary reminder: platform-level institution management does not automatically authorize access to student attendance records or biometric material.

The Create Institution action is available only to a platform account with the relevant explicit platform permission. It must not be exposed as a general action to institution or branch administrators.

## 4. BR-01 — Branch Management

### 4.1 Purpose

Allow an institution administrator to review and manage the branches belonging to the active institution.

### 4.2 Filters and summary

The screen includes:
- Branch name or identifier search.
- Branch lifecycle status.
- Branch location.

Illustrative KPI values show three branches, one active branch, and two branches in setup. The two demo branches are sample entries, not verified operational branches.

### 4.3 Branch list

The sample rows include:
- BR-ARDA — Al-Arda campus, the current pilot branch.
- BR-DEMO-02 — illustrative setup branch.
- BR-DEMO-03 — illustrative setup branch.

A branch record belongs to exactly one institution. A branch administrator must not be able to create, view, or modify a branch outside the active institution's scope.

### 4.4 Selected branch summary

The detail panel includes:
- Branch name and identifier.
- Location.
- A short description of the operating scope.
- A branch-isolation reminder.
- An Add Branch action.

The Add Branch operation must:
- Be authorized for the institution administrator within the active institution.
- Validate that the branch name/identifier does not conflict within the institution.
- Assign the new branch to the current institution server-side.
- Not allow a browser-supplied organization ID to redirect the branch into another institution.
- Record the creation actor, time, and relevant audit evidence.

The screen also links to branch settings, which remain governed by the branch's own scope.

## 5. USER-01 — Users and Memberships

### 5.1 Purpose

Provide a scoped directory of people and their organization/branch memberships without conflating the unified user account, employment/student identity, membership, and permission grants.

### 5.2 Filters

The screen provides:
- Search by name, number, or phone.
- Membership category such as student, doctor, supervisor, or administrative membership.
- Branch and membership status.

The search must operate only within institutions/branches visible to the current administrator. Search criteria cannot expand tenant scope.

### 5.3 Summary indicators

Illustrative counters show:
- Active memberships.
- Staff memberships.
- Pending invitations.

The example active-student count is kept below the pilot's target of 1,000 students. The figures are mock data for interface layout and not live enrolment totals.

### 5.4 User and membership list

The sample directory demonstrates:
- A unified user account with a student membership.
- A doctor membership.
- A supervisor membership.
- A pending staff invitation.

The list differentiates the person/account identifier from the membership information and its current branch/status. A person may have multiple memberships, and each membership may carry different scope and grants.

The sample user and invitation IDs are visual placeholders. They are not copied from a live institution database.

### 5.5 Selected membership summary

The detail panel displays:
- The person associated with the membership.
- The institution and branch context.
- The granted role/permission context.
- A least-privilege reminder.
- An entry point to view membership/permission details.

A role such as Student, Doctor, Supervisor, or Branch Administrator is an authorization context. It is not automatically the same thing as an employment title or academic job description.

### 5.6 Invite Staff action

The Invite Staff action starts the existing staff invitation flow defined in HUD-03.1. Staff accounts remain invitation-only.

This action must not be repurposed as open student registration:
- Students use the preloaded admission-list path or the reviewed student self-registration route.
- Staff use an authorized one-time invitation.
- Existing unified user accounts are linked only after account ownership has been verified.
- The inviter may only grant roles and institution/branch scope that are within the inviter's own authority.

The screen shows a pending staff invitation to illustrate this lifecycle but does not implement invitation creation.

## 6. Identity, membership and permission rules

The three screens must preserve these separations:

| Concept | Meaning | Example |
|---|---|---|
| User account | One unified login identity for a person | One Hudoorak account |
| Person/student/staff record | Institution-specific academic or employment record | Student record or staff record |
| Membership | The person's participation in an institution/branch | Student membership at Al-Arda |
| Role | A named authorization bundle/context | Student, Doctor, Supervisor |
| Permission | An explicit allowed action | Manage branch users, review excuses |
| Scope | The institution/branch/resource boundary | Current institution and permitted branches |
| Job title | An employment/organizational description | Lecturer, registrar, department head |

A job title must not silently grant permissions. The backend authorizes actions through explicit grants and scope.

## 7. Tenant isolation and least-privilege invariants

1. The platform organization directory provides high-level institution metadata only; it does not grant blanket access to institutional data.
2. Institution administrators see only their own institution and authorized branches.
3. Branch membership and resource assignment must be checked server-side.
4. A branch cannot be attached to another institution merely by changing a browser parameter.
5. Users and membership search results remain institution/branch scoped.
6. A unified user may have multiple memberships; similar names do not justify automatic account merging.
7. Existing accounts may be linked only after account ownership has been verified.
8. The Invite Staff action is restricted to users who may invite staff and grant the selected role/scope.
9. Student enrolment is not performed through staff invitations.
10. Membership, role, permission, and scope changes are auditable.
11. Support grants and other special permissions remain explicit capabilities; they are not implied by the job title or the presence of a menu item.
12. Hidden menu items or UI guards are not security boundaries; every protected backend operation must perform authorization and tenant-scope checks.

## 8. Reusable component and design-system integration

The three screens reuse Hudoorak components:
- Input for search and filters.
- Card for institutional/branch/membership summary indicators.
- Badge for lifecycle and membership states.
- Alert for tenant-isolation and least-privilege guidance.
- Primary and Secondary buttons for creation, viewing, and invitation entry points.
- NavigationItem for role-aware navigation.

The screens use the HUD-03.4 semantic color and typography foundations. All content is editable Figma text and component structure; no flattened screenshots or rasterized interface panels were used.

## 9. Visual and structural validation

All three screens were rendered and visually reviewed after their final changes.

| Check | Organization Directory | Branch Management | Users and Memberships |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 100 | 95 | 102 |
| Frames | 21 | 19 | 21 |
| Component instances | 21 | 21 | 22 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

A structural check initially found that each KPI container was 90 px high while its Card components were 94 px. All three KPI containers were increased to 94 px; the following content panels were repositioned automatically. The final visual pass and structural audit confirmed:
- All KPI cards fit their containers.
- The selected-entity panels and new creation/invitation buttons fit within the 500 px detail panels.
- All three main content panels remain within the 888 px workspace.
- No checked direct child extends beyond its parent.
- No flattened image nodes were used.

### 9.1 Final screen actions

The final screenshots visibly include:
- Create Institution on the platform institution summary.
- Add Branch on the selected branch panel.
- Invite Staff on the selected membership panel.

The actions are permission-dependent entry points. The destination forms and backend operations are separate implementation/design tasks.

## 10. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-ORG-01 | Platform administrator can locate institutions by name/ID and status | ORG-01 |
| HUD-ORG-02 | Institution directory distinguishes active/setup states | ORG-01 |
| HUD-ORG-03 | Platform organization actions require an explicit platform grant | ORG-01 and this specification |
| HUD-BR-01 | Institution administrator can find branches by name/ID, location, and status | BR-01 |
| HUD-BR-02 | Branch records are scoped to one institution | BR-01 and this specification |
| HUD-BR-03 | Add Branch action is present in the branch workspace | BR-01 |
| HUD-USER-01 | Institution user directory supports search and membership filters | USER-01 |
| HUD-USER-02 | User account is distinguished from institution/branch membership | USER-01 |
| HUD-USER-03 | Role and permission are distinct from job title | USER-01 |
| HUD-USER-04 | Invite Staff action leads to the invitation flow and is grant-controlled | USER-01 |
| HUD-USER-05 | Student registration remains separate from staff invitation | This specification |
| HUD-ORG-04 | All three Figma screens pass structural bounds checks | Figma audit |
| HUD-ORG-05 | All three final screens are visually reviewed | Figma screenshots |
| HUD-ORG-06 | No flattened screenshots are used | Figma image-node audit |

These are screen-design acceptance criteria. They do not mean organization creation, branch creation, user management, role/permission grants, or staff invitation APIs have been implemented or tested in the running system.

## 11. Completion status and boundaries

HUD-03.17 — Organization, Branch and Membership Administration Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 frames, 64 reusable component instances, no flattened images, and zero direct-child overflow findings. The new institution, branch, and staff-invitation entry points are visible in the final screenshots.

The designs do not implement organization or branch CRUD, user search APIs, membership changes, role/permission assignment, student bulk import, staff invitation issuance, or approval workflows. These remain engineering work for the organization/tenancy, identity/authorization, student/staff, academic, and frontend phases.
