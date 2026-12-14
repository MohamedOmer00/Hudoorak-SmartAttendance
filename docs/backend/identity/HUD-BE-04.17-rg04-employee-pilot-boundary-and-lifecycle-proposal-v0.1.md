# HUD-BE-04.17 — RG-04 Employee Pilot Boundary and Lifecycle Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04; AUTH-OPEN-11 |
| Version | 0.1 |
| Status | ENGINEERING RECOMMENDATION — INSTITUTION / SECURITY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related logical model | HUD-BE-04.8 |
| Related physical model | HUD-BE-04.10 |
| Accepted onboarding direction | Staff accounts are invitation-only |

## 1. Purpose

This document clarifies the minimum Employee domain boundary for the first institutional pilot without turning Hudoorak into an HR information system.

The accepted product direction is that staff accounts are invitation-only. This proposal recommends keeping external HR integration out of the pilot unless the institution separately requests and authorizes it.

An Employee record is an institution-scoped employment identity record. It is not:
- the global User account;
- a Membership or permission grant;
- an invitation;
- an HR/payroll profile;
- a substitute for session or authorization checks.

A User may be a Student and Employee in the same institution and may hold relationships with more than one institution.

## 2. Recommended pilot data minimization

Recommended minimum Employee fields:

| Field | Purpose | Recommendation |
|---|---|---|
| `employee_id UUID` | Internal Employee resource identity | UUIDv4 / native PostgreSQL UUID |
| `organization_id INTEGER` | Institution ownership | Required; preserve legacy Organization key |
| `user_id UUID` | Link to global User | Required |
| `employment_state` | Minimal institutional employment lifecycle | Required; exact vocabulary requires institution acceptance |
| `created_at`, `updated_at` | Lifecycle traceability | Required |
| `ended_at` | End-of-employment evidence where relevant | Nullable |
| `employee_reference` | Optional institution-issued reference | Omit for pilot unless HR/registrar confirms a real need and uniqueness scope |

Do not add salary, payroll, bank details, national identifier, home address, birth date, family details, disciplinary records, medical information or broad HR profile fields to the identity foundation.

The Employee-to-User relationship must be constrained by a foreign key. A candidate `UNIQUE(organization_id, user_id)` supports one Employee identity per User per Organization, but remains conditional on institution confirmation of rehire, multiple contracts and concurrent appointments.

## 3. Pilot onboarding boundary

### 3.1 Invitation lifecycle

Recommended bounded flow:
1. An institution-authorized staff inviter nominates the staff member and requests a Membership scope and a role-template reference.
2. The invitation record remains pending; it is not an Employee record and does not grant access.
3. The invitee proves control of the verified phone and email required for staff onboarding and accepts the invitation.
4. The server resolves or creates the global User using the accepted global-contact ownership rules; contact equality alone never merges two existing Users.
5. After invitation, identity, institution and scope revalidation succeeds, create/link the Employee and Membership within one transaction with required audit evidence.
6. Any failure in the required business/audit writes rolls back the Employee/Membership activation. External message delivery remains an outbox concern.

This is aligned with the existing `createStaffInvitation` / `acceptStaffInvitation` API direction. It does not make the existing `x-authz: TBD` or `x-required-permission: TBD` operational.

### 3.2 Invitation is not proof of active employment by itself

An accepted invitation is evidence of a controlled onboarding workflow, but the institution must explicitly decide which authority is permitted to nominate and confirm the staff relationship. A person must not be able to invite themselves or approve their own privileged access.

The invitation's requested role-template reference is a request only. Role/permission grants remain blocked until AUTH-OPEN-12 is accepted and implemented.

### 3.3 No HR integration in the pilot

Recommendation: do not connect to an HR product or database for the first pilot. Use the already accepted invitation-only staff workflow, subject to institution appointment authority and approved RBAC.

An HR integration later would require:
- identified HR system owner/vendor and supported API/export;
- field-level data-sharing authority;
- stable employee key and conflict handling;
- permitted fields and retention;
- source precedence and change/termination events;
- security, audit, testing and support agreements.

Publicly visible OIU HR pages or historic software announcements are not sufficient to establish an integration contract or vendor responsibility.

## 4. Employee lifecycle and access invariant

Candidate employment vocabulary for review:
- ACTIVE — institution has confirmed current employment for the Employee record;
- SUSPENDED — employment/access is temporarily suspended under institution policy;
- ENDED — institution has formally ended the employment relationship.

These are proposal values, not approved enum values. A pending invitation remains an Invitation state, not an Employee state.

**Security invariant:** an Employee in SUSPENDED or ENDED state must never retain effective staff authorization.

The system must not rely on a stale browser Membership context or role label to preserve access. Before implementation, the institution/security owner must approve one enforceable design:
1. Employee state transition and relevant staff Membership suspension/ending occur atomically, followed by the approved session revocation/rotation behavior; or
2. the trusted AuthorizationPort evaluates the current Employee state as a mandatory prerequisite on every protected staff operation, with a defined cache and revocation consistency guarantee.

The two approaches are not interchangeable without analysis. AUTH-OPEN-01/14/16 session behavior and AUTH-OPEN-12 authorization semantics remain unresolved. No path may silently leave a terminated employee's staff privileges active.

Employee ending/suspension never deletes:
- the global User;
- the Student record or separate Employee history;
- Membership/role assignment history;
- prior attendance, attendance corrections or audit evidence.

## 5. Rehire, multiple appointments and identity continuity

Institution-owned questions:
- Does rehire reactivate the same Employee record or create a new employment episode?
- Can a person hold multiple simultaneous appointments in one institution?
- Can employee_reference change after rehire or department transfer?
- Which authority confirms suspension, termination and rehire?
- What is the retention period for ended employment records?

Engineering recommendation pending institution confirmation:
- preserve the global User identity;
- never create a second User solely because the staff member is rehired or changes department;
- preserve the previous employment state history;
- do not change Membership scope or permissions automatically because Employee data changed;
- require an audited institutional action for rehire/reactivation and separately approved Membership/session changes.

No employee-reference uniqueness constraint or one-Employee-per-User-per-Organization index should be finalized before these facts are confirmed.

## 6. Traceability and existing interfaces

| Action | Existing interface / screen | Requirements and security | Boundary |
|---|---|---|---|
| Create staff invitation | `createStaffInvitation` / IF-IDENTITY-004; HUD-03.17 invitation administration | REQ-010; AUTH-OPEN-02/04/05/07/08/11/12/14 | Existing contract is accepted as design only; authz and permission remain TBD |
| Accept staff invitation | `acceptStaffInvitation` / IF-IDENTITY-005; HUD-03.6 invitation acceptance | REQ-011; AUTH-OPEN-02/04/05/07/08/11/12/14 | Contact ownership and invitation lifecycle must be approved; no current live route |
| Read membership/staff relationship | `listInstitutionMemberships`, `readInstitutionMembership` / IF-MEM-001; HUD-03.17 | REQ-021; AUTH-OPEN-12 | Returns only the safe authorized projection; do not expose unnecessary HR data |
| Suspend/end employment | No approved interface in current OpenAPI | AUTH-OPEN-11/12 and session decisions | No operation, permission or UI action is created by this proposal |
| Rehire/reactivate employment | No approved interface | AUTH-OPEN-11/12 | Institution lifecycle policy required first |

The physical ERD may reserve the Employee entity and candidate fields, but it must not invent Employee mutation operations, role grants or HR interfaces.

## 7. Required test obligations

| Test ID | Required invariant |
|---|---|
| EMP-T01 | Pending invitation is not an Employee or active Membership |
| EMP-T02 | Invitation acceptance requires valid invite proof and both required verified staff contacts |
| EMP-T03 | Existing User linking is based on verified ownership and never contact similarity alone |
| EMP-T04 | Employee is institution-scoped and linked to one global User |
| EMP-T05 | Student and Employee records may coexist for the same User/Organization |
| EMP-T06 | Employee state does not itself grant a role or permission |
| EMP-T07 | SUSPENDED/ENDED Employee cannot pass a protected staff authorization check |
| EMP-T08 | Employee termination triggers the approved Membership/session revocation behavior |
| EMP-T09 | Audit failure rolls back the Employee/Membership state transaction |
| EMP-T10 | Employee ending preserves User, Student, Membership history, attendance and audit evidence |
| EMP-T11 | Concurrent duplicate invitation acceptance creates at most one current Employee link under the accepted cardinality rule |
| EMP-T12 | Rehire follows the approved institution policy and does not create a second global User |
| EMP-T13 | Employee reference remains absent/optional unless institution policy requires it |
| EMP-T14 | No payroll, national ID, address, salary or unnecessary HR field is persisted |
| EMP-T15 | HR-provider outages cannot silently activate or disable an Employee if no HR integration is approved |

These are proposal-local tests, not executed or canonical AC IDs.

## 8. Institution/security decisions still required

| Decision | Authority | Effect |
|---|---|---|
| Named officer/role allowed to nominate and confirm staff employment | Institution HR/Registrar | AUTH-OPEN-11 and staff invite authorization |
| Whether employee_reference is needed and its uniqueness scope | Institution HR/Registrar | Employee schema constraints |
| Employment states and transitions | Institution HR/Registrar + product owner | Employee lifecycle contract |
| Rehire/multiple appointment semantics | Institution HR/Registrar | Employee cardinality/history |
| Employee termination to Membership/session revocation behavior | Institution + security owner | AUTH-OPEN-01/11/12/14/16 |
| Confirmation that HR integration is out of pilot scope | Product owner + institution HR/ICTC | Avoids unapproved external data integration |

## 9. Review conclusion

**RECOMMEND INVITATION-ONLY, MINIMAL EMPLOYEE RECORDS FOR THE PILOT; NO HR INTEGRATION.**

The Employee entity remains distinct from User and Membership. Employee state must never independently grant access, and SUSPENDED/ENDED employees must not retain effective staff authorization. Institution-owned lifecycle and revocation facts remain necessary before final DDL or implementation.

AUTH-OPEN-11 remains OPEN. No HR adapter, Employee API, role grant, ORM model, migration or runtime behavior is created. RG-04 remains BLOCKED.
