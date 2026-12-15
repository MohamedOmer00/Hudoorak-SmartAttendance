# HUD-BE-04.46 — Membership Lifecycle Authority Matrix and Pilot Policy

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / Identity Authorization |
| Version | 0.4 |
| Status | ENGINEERING BASELINE PROPOSED FOR PILOT; INSTITUTIONAL AUTHORITY CONFIRMATION REQUIRED BEFORE ENABLING GRANTS |
| Parent review | HUD-BE-04.45 — Gate B Consolidated Physical Schema and Bootstrap Security Review |
| Related accepted design | HUD-03.1, HUD-03.7, HUD-03.17, HUD-03.18, HUD-BE-04.34 through 04.44; HUD-SEC-02 v0.3 (draft permission catalogue and bounded multi-role policy) |
| Scope | Who may issue, activate, suspend, reactivate and end Organization/Branch Memberships |
| Explicit exclusions | No final permission IDs/catalogue, role grants, API/route/OpenAPI changes, ORM, migration, DDL, database, GRANT/REVOKE, RLS, Figma edit or runtime authorization change |

## 1. Executive decision

Adopt the following least-privilege pilot authority model as the engineering baseline:

1. Institution Administrators administer Memberships inside their own Organization, including Branch Membership records belonging to that Organization.
2. Branch Administrators administer only eligible staff Memberships in their exact assigned Branch.
3. Student enrollment approval remains an Institution Administrator responsibility. A Branch Administrator cannot approve a student admission or alter a Student Membership through the staff-invitation workflow.
4. Doctor, Supervisor and Student roles receive no Membership lifecycle administration capability.
5. Platform Administrator privileges do not include tenant Membership administration. Platform support access remains a separate, purpose-limited and audited security design; no default support bypass is created.
6. A Membership state transition never grants a role or permission. Role/permission assignment is a separate authorization operation and remains blocked until the permission catalogue and role mapping are formally approved.
7. No actor may issue, activate, suspend, reactivate or end their own Membership.
8. Lifecycle permissions are non-delegable in the pilot.
9. Every action is checked against the actor's active Session-selected Membership, explicit capability and exact administrative scope; a role label or UI control is not authorization.
10. Institution-specific approval of the named office holders and operational delegation remains mandatory before these proposed capabilities are enabled in production.

This resolves the engineering allocation of responsibility without pretending that a design document itself appoints a person or proves that the institution has delegated authority.

## 2. Existing role model used

HUD-03.18 identifies five institution/branch role contexts:

- Institution Administrator (مدير المؤسسة).
- Branch Administrator (مدير الفرع).
- Doctor (الدكتور).
- Supervisor (المشرف).
- Student (الطالب).

Platform Administrator is outside the institution role matrix and has a separate platform authorization boundary.

A role name describes a role template, not an automatic permission. All rows below are proposed capability assignments, not active grants. The role-to-permission matrix in HUD-03.18 remains Draft/non-operational until approved. The permission strings in this document are stable design labels only; they are not canonical permission IDs or an implemented catalogue.

## 3. Scope model and key distinctions

### 3.1 Exact scope remains mandatory

- An Organization Membership authorizes only Organization-scoped requests.
- A Branch Membership authorizes only requests for that exact Organization and Branch.
- A Branch Membership never grants authority over its Organization, another Branch, or Platform.
- An Organization Membership does not implicitly authorize branch operational records.

### 3.2 Explicit Organization-level Membership administration

The Institution Administrator may administer Branch Membership records through an explicitly Organization-scoped Membership-administration command, because the Membership registry is an Organization-owned administrative collection.

This is **not** a general inheritance rule. Every such command must:
- use an Organization Membership selected in the Session;
- identify the target Organization from trusted server-side context;
- verify that the target Branch belongs to that same Organization;
- limit the action to Membership administration, not Branch attendance, academic or personal records;
- fail if the request tries to name a different Organization.

### 3.3 Branch administration

A Branch Administrator must have an active Branch Membership for the exact target Branch and an explicit branch-scoped lifecycle capability. It may not:
- create or administer Organization Memberships;
- administer memberships in a sibling or foreign Branch;
- change a Membership's scope or move it to another Branch;
- approve institution-wide student admission;
- assign Institution Administrator or Platform Administrator privileges.

A branch transfer is an end of the old Branch Membership and creation/activation of a new Membership at the destination, through the authority of the receiving scope. It is never an in-place scope edit.

## 4. Authority matrix

Legend:
- **ALLOW** — proposed capability for the defined scope and target category, after institutional sign-off.
- **DENY** — explicitly prohibited in the pilot baseline.
- **SYSTEM-WORKFLOW** — a narrowly controlled server workflow may complete the action only after the stated authoritative preconditions; it is not a user privilege.
- **OUT OF SCOPE** — separate Platform or permission-governance path.

| Actor / role context | Issue Organization Membership | Activate Organization Membership | Suspend / Reactivate / End Organization Membership | Issue Branch Membership | Activate Branch Membership | Suspend / Reactivate / End Branch Membership | Student registration review |
|---|---|---|---|---|---|---|---|
| Institution Administrator | ALLOW — own Organization | ALLOW — own Organization | ALLOW — own Organization | ALLOW — Branches owned by own Organization | ALLOW — same Organization | ALLOW — Branches owned by same Organization | ALLOW — own Organization |
| Branch Administrator | DENY | DENY | DENY | ALLOW — own exact Branch, staff memberships only | ALLOW — own exact Branch, staff invitation acceptance only | ALLOW — own exact Branch, staff memberships only | DENY |
| Doctor | DENY | DENY | DENY | DENY | DENY | DENY | DENY |
| Supervisor | DENY | DENY | DENY | DENY | DENY | DENY | DENY |
| Student | DENY; may submit own registration request only | DENY | DENY | DENY; may submit own registration request only | DENY | DENY | DENY |
| Platform Administrator | OUT OF SCOPE — no tenant Membership authority | OUT OF SCOPE | OUT OF SCOPE | OUT OF SCOPE | OUT OF SCOPE | OUT OF SCOPE | OUT OF SCOPE |
| Verified admission workflow | SYSTEM-WORKFLOW only for a matched, authoritative admission record | SYSTEM-WORKFLOW after eligibility, identity ownership and required phone verification | DENY | SYSTEM-WORKFLOW only when authoritative enrollment data specifies a Branch | SYSTEM-WORKFLOW under the same checks | DENY | Not applicable |

### 4.1 Institution Administrator boundary

The Institution Administrator is the single tenant-side administrative authority for:
- Organization-scoped Memberships;
- Branch Memberships across Branches belonging to the administrator's own Organization;
- institution-level student registration review;
- issuing and managing staff invitations within the Organization and its Branches, within its approved grant ceiling.

It cannot act on another Organization, create a Platform principal, or use Organization Membership as a route to Branch business records.

### 4.2 Branch Administrator boundary

The Branch Administrator is a delegated operational administrator for one exact Branch:
- may invite eligible staff into that Branch;
- may manage lifecycle of staff Memberships assigned to that Branch;
- cannot create Organization Memberships;
- cannot administer Student enrollment or admission decisions;
- cannot grant or change the elevated Institution Administrator / Branch Administrator role;
- cannot administer a target whose Organization/Branch pair differs from the administrator's selected Membership.

This is consistent with the existing design intent that Branch Administrators manage branch users while student registration remains on the separate institution review/admission path.

### 4.3 Doctor, Supervisor and Student

These roles have no Membership lifecycle administration capability.

- Doctor manages assigned teaching/lecture work only.
- Supervisor performs explicitly authorized gate, manual-verification and operational exception tasks only.
- Student may submit a registration request and view their own request/Membership status, but cannot approve or change the Membership state.

The absence of a Membership-administration capability does not remove the user's ordinary business permissions under a separately approved role matrix.

### 4.4 Platform Administrator

Platform Administrator manages platform-level institution lifecycle and subscriptions through separate Platform permissions. It does not receive a tenant Membership, cannot select a tenant Membership on behalf of a user, and cannot create/suspend/end tenant Memberships through ordinary Platform access.

Exceptional support access, if ever required, must be a separate approved feature with a named purpose, target, expiry, explicit grant, independent audit and revocation. It is not part of this pilot matrix.

## 5. Action-by-action rules

### 5.1 Issue

“Issue” means creating a pending tenant Membership or initiating an authorized staff invitation. It does not mean assigning an effective role or permission.

- Institution Administrator: may issue Organization or Branch Membership relationships within the same Organization.
- Branch Administrator: may issue staff invitations / pending staff Memberships only for its own Branch.
- Student: may submit a registration request, not create an authoritative Membership.
- Open staff self-registration is denied.
- A staff invitation remains a separate one-time invitation record; it is not itself an active Membership and does not prove account ownership.
- A pending Membership reserves the exact uniqueness slot defined in HUD-BE-04.44.

The issuer must verify the User/account link, target scope, target eligibility and their current authority. If the target User does not yet exist, the invitation is retained as an invitation, and the Membership is created only after the invitee establishes/links the unified User account through the approved flow.

### 5.2 Activate

Only an authorized approval workflow may transition pending → active.

Required conditions:
1. The actor/workflow is authorized for the exact Membership category and scope.
2. The User account is verified and eligible.
3. The Organization is active; for Branch scope, the Branch belongs to that Organization and is active.
4. For staff, a valid, unexpired, unrevoked, unused invitation has been accepted and the invitee has proved control of the invited contact.
5. For Student self-registration, an Institution Administrator has approved the request and identity collision checks have completed.
6. For preloaded admissions, the official admission record is matched, the student number and required verified phone checks pass, and any existing account is linked only after ownership is proven.
7. No self-activation is possible through a client-supplied Membership ID, role, scope or state.

The verified admission path may activate by a narrowly controlled server workflow only after all authoritative admission and identity checks. This is not an unauthenticated self-service activation endpoint.

### 5.3 Suspend

active → suspended is a temporary protective action.

- Institution Administrator: may suspend an eligible target in its Organization.
- Branch Administrator: may suspend an eligible non-privileged staff Membership in its exact Branch.
- No actor may suspend their own Membership.
- Suspending an Institution Administrator or Branch Administrator's privileged access is restricted to an Institution Administrator. Any emergency freeze must be audited and flagged for independent review before reactivation.
- A suspended Membership remains current and reserves uniqueness.
- All Sessions selecting the suspended Membership are revoked in the same transaction as the state change and mandatory audit event.
- The suspension reason is mandatory.

The action must not delete the User account, Student/Employee domain record, or historical attendance data.

### 5.4 Reactivate

suspended → active is permitted only after an explicit review.

- Institution Administrator: may reactivate eligible Memberships in its Organization.
- Branch Administrator: may reactivate eligible staff Memberships in its exact Branch.
- No self-reactivation.
- The reason and evidence that the suspension condition was resolved are mandatory.
- The system rechecks the User, Organization, Branch, Membership and actor authority.
- Previous Sessions remain revoked. The User must authenticate and select a valid Membership again.
- If the Membership was ended, it cannot be reactivated; a new relationship requires a new Membership ID.

### 5.5 End

pending → ended, active → ended, and suspended → ended are terminal transitions.

- Institution Administrator: may end eligible Memberships in its Organization.
- Branch Administrator: may end eligible non-privileged staff Memberships in its exact Branch.
- No self-ending through an administrative action.
- The target's Student or Employee domain record is not physically deleted by ending a Membership.
- The record, state history, mandatory audit and Session revocation evidence are retained under the approved retention policy.
- Rejoining requires a new Membership ID; the ended row is never reopened.

Self-service leave/removal, account deletion, employment termination, academic withdrawal and data erasure are separate workflows. IF-MEM-002 remains unapproved and is not created by this matrix.

## 6. Role assignment is separate from Membership lifecycle

This separation is mandatory:

- Membership establishes the relationship and scope.
- Role assignment describes a capability template for that Membership.
- Permission grants authorize individual protected actions.
- Invitation acceptance proves control of an invitee contact; it does not grant more authority than was approved by the inviter.
- Activation does not automatically assign a role, permission, or delegation.
- A role label such as “مدير الفرع” is not itself a permission check.

Until the formal permission catalogue and role-to-permission mapping are approved:
- do not seed or activate role grants based on the illustrative HUD-03.18 matrix;
- do not let a generic Membership action assign Institution Administrator, Branch Administrator or Platform Administrator;
- invitations may reference only a role template that has been separately approved for assignment;
- if there is no approved template for the requested role, invitation/activation fails closed.

The elevated Institution Administrator and Branch Administrator role assignment path remains separate from ordinary Membership issuance. Initial Institution Administrator provisioning requires a controlled, documented, institution-authorized bootstrap procedure; no self-promotion or client-side “first admin” shortcut is permitted.

## 7. Separation of duties and administrative safeguards

Adopt these controls for the pilot:

1. An actor cannot act on a Membership whose User ID is their own User ID.
2. An actor cannot approve their own student registration, staff invitation, Membership activation, role assignment, suspension appeal, reactivation or ending.
3. Assignment of elevated Membership-administration capabilities (Institution Administrator / Branch Administrator) requires two distinct authorized Institution Administrators: one initiator and one approver. Neither may be the target User.
4. Changes to an existing Institution Administrator's privileged access require an authorized second reviewer, except an immediate security suspension may be applied by one Institution Administrator and must be independently reviewed before reactivation.
5. The last active Institution Administrator cannot be suspended or ended through the normal workflow. A replacement must first be active and verified; the invariant is enforced transactionally to prevent concurrent requests from removing all administrative control.
6. Branches are not required to retain a Branch Administrator at all times; Institution Administrators retain the approved Organization-level administration path.
7. No default break-glass or Platform support bypass exists. Recovery of a locked-out first/last administrator is an out-of-band, institution-approved security procedure and remains a deployment prerequisite.
8. Lifecycle permissions are non-delegable in the pilot. Delegation remains limited to permissions explicitly marked delegable by a future approved permission catalogue.
9. The grantor may not grant or delegate a capability they do not hold and are not explicitly authorized to grant.
10. Permission changes and high-risk Membership transitions require reauthentication/MFA step-up where the final session policy requires it. Until AUTH-OPEN-01/02/14 are approved, no exact step-up implementation is claimed.

The last-active-administrator check must count only a verified, active User + active Organization Membership + approved effective administrative permission. A role display label is insufficient.

## 8. Required reason and audit policy

Every state transition records actor, target, exact scope, previous/new state, source/approval reference, effective timestamp, request/correlation ID and reason code.

Recommended controlled reason codes:

| Transition | Required reason codes (candidate controlled vocabulary) |
|---|---|
| pending → ended | rejected, withdrawn, invitation_expired, invitation_revoked, eligibility_failed, identity_conflict, other |
| active → suspended | security_review, eligibility_hold, employment_or_enrollment_hold, administrative_review, other |
| suspended → active | review_cleared, eligibility_restored, administrative_correction, other |
| pending/active/suspended → ended | relationship_ended, transfer_replaced, eligibility_ended, policy_decision, identity_conflict, other |

For other, a concise explanation is mandatory. For activation, store the evidence/source category (approved registration, verified admission record, or accepted staff invitation) and approver/workflow actor.

The following are prohibited from general audit metadata:
- passwords, hashes, raw session credentials, token/CSRF values, contact verification codes;
- biometric images, embeddings or raw biometric payloads;
- unrestricted sensitive disciplinary, health or personal narratives.

Store only the minimum reason code and a restricted reference to evidence where required. Any detailed HR/legal evidence belongs in a separately access-controlled system.

Membership state change, Session revocation and mandatory audit persistence are atomic. Notification delivery is post-commit through the approved outbox pattern; notification failure does not roll back a valid state transition and must not report that an unsaved action succeeded.

## 9. Transaction, concurrency and authorization checks

Use the common identity lock order proposed in HUD-BE-04.42/04.45:

**User → Membership → Session (stable Session ID order).**

For each command:
1. Extract the authenticated Session from the approved credential boundary.
2. Resolve the server-side actor and exactly one selected Membership.
3. Begin one UnitOfWork on one database connection.
4. Lock/re-read the actor User and Membership, then target User/Membership in deterministic order where distinct.
5. Re-check actor account/session state, target Membership state, exact scope and active Organization/Branch state after locks.
6. Resolve the operation permission from the approved policy; do not trust the role name or request body.
7. Verify the requested transition is in the state machine and that all self-action, separation-of-duty, last-admin and target-category conditions pass.
8. Apply the Membership state change and required Session revocations.
9. Write mandatory audit evidence in the same transaction.
10. Commit; publish notifications only after commit.

A stale state/version, lost authority, expired invitation, invalid scope, duplicate active relationship or failed audit write must fail closed. Concurrent requests must yield one deterministic winner or a conflict; they must not bypass the last-admin or uniqueness invariant.

The authorization decision must not rely on a cached positive Membership state after suspension/ending. A protected request must validate current authority at the server boundary under the agreed revocation freshness model. Long-lived permission caches remain disabled until their invalidation/version contract is approved and tested.

## 10. UI and interface traceability

These are existing design surfaces, not confirmation that their APIs exist:

| Action | Existing design surface | Actor boundary | Required UI outcomes |
|---|---|---|---|
| Search/read Membership | HUD-03.17 USER-01 /institution/users and Membership detail | Institution Admin; Branch Admin exact branch subset | Empty, filtered, denied, out-of-scope and historical states |
| Issue/invite staff | HUD-03.17 USER-01; HUD-03.1 FL-03 | Institution Admin in Organization; Branch Admin in own Branch | Eligibility, role-template restriction, invite expiry/revocation, confirmation |
| Review Student registration | HUD-03.6 registration flow / HUD-03.15 requests review design | Institution Admin only | Pending, approve, reject, identity conflict, duplicate-account hold |
| Activate Membership | Selected Membership detail under HUD-03.17; verified admission/invitation flow | Institution Admin; Branch Admin staff-only subset; constrained system workflow | State/version conflict, ineligible target, verified evidence, success after commit |
| Suspend/reactivate/end | Selected Membership detail under HUD-03.17 | Institution Admin; Branch Admin staff-only exact-Branch subset | Mandatory reason, impact on Sessions, confirmation, irreversible ending warning |
| Assign/change role | HUD-03.18 ROLE-03 | Separate role/permission authority only | Draft matrix remains disabled; no elevated-role self-service |
| Review audit history | HUD-03.12 audit/security event screens | Separate audit-read permission and exact scope | Actor, reason, timestamp, previous/new state; no secret exposure |

No new route, API operationId, IF identifier or OpenAPI annotation is introduced. Existing route patterns are not treated as authorization. Every UI action must map to an approved backend operation and negative/positive tests before implementation.

## 11. Executable acceptance and security test obligations

| Test ID | Scenario | Expected result |
|---|---|---|
| MLA-01 | Institution Admin issues a Membership in own Organization | Allowed only with explicit issue capability |
| MLA-02 | Institution Admin issues a Branch Membership in own Organization | Allowed; Branch must belong to same Organization |
| MLA-03 | Institution Admin targets a foreign Organization | Denied without existence disclosure |
| MLA-04 | Branch Admin issues a staff Membership in exact Branch | Allowed only with branch-scoped capability |
| MLA-05 | Branch Admin targets Organization scope | Denied |
| MLA-06 | Branch Admin targets sibling/foreign Branch | Denied |
| MLA-07 | Branch Admin attempts Student admission approval | Denied |
| MLA-08 | Doctor or Supervisor attempts any Membership lifecycle operation | Denied |
| MLA-09 | Student attempts self-activation/suspension/reactivation/ending | Denied |
| MLA-10 | Platform Admin calls tenant Membership lifecycle operation through Platform context | Denied; separate Platform resolver |
| MLA-11 | Request changes actor/target/scope/role through browser payload or forged headers | Server ignores untrusted identity/scope and re-resolves |
| MLA-12 | Actor attempts to administer own Membership | Denied |
| MLA-13 | Actor attempts to approve own registration/invitation/activation | Denied |
| MLA-14 | User has multiple Memberships but selected context is not target-authorized | Denied; no permission union |
| MLA-15 | Staff invitation is issued by a Branch Admin for another Branch | Denied |
| MLA-16 | Staff invitation accepted after expiry/revocation or reuse | Denied |
| MLA-17 | Inviter loses the relevant authority before invitation acceptance | Invitation cannot activate; requires reissue by an authorized inviter |
| MLA-18 | Student self-registration is reviewed by Branch Admin | Denied |
| MLA-19 | Valid preloaded admission record + verified phone + proven identity ownership | Constrained server workflow may create/activate and audit Membership |
| MLA-20 | Student self-registration approved by Institution Admin | Membership becomes active only after identity and admission checks complete |
| MLA-21 | Pending/active/suspended/ended timestamps are inconsistent | Database check rejects invalid row |
| MLA-22 | Any forbidden state transition is requested | Deterministic conflict; no data change |
| MLA-23 | Suspension/end races with Session context selection | No stale Session remains usable |
| MLA-24 | Audit persistence fails during transition | Membership and Session changes roll back |
| MLA-25 | Notification fails after successful commit | State remains committed; outbox retries; no false success |
| MLA-26 | Attempt to suspend/end the last active Institution Administrator | Denied unless replacement is active first |
| MLA-27 | Two concurrent attempts to remove two administrators | Transactional guard prevents zero active administrators |
| MLA-28 | Elevated admin authority is assigned by one actor without required second approver | Denied |
| MLA-29 | Same person initiates and approves elevated authority | Denied |
| MLA-30 | Attempt to delegate Membership lifecycle permission | Denied in pilot |
| MLA-31 | Membership state change is used to infer a role/permission | No privilege change occurs |
| MLA-32 | other reason is supplied without explanation | Denied |
| MLA-33 | Audit record contains secret/biometric/raw contact material | Test fails; sensitive data must be excluded |
| MLA-34 | User is ended and later rejoins | New Membership ID; old row remains immutable history |
| MLA-35 | Suspended Membership is reactivated | Old Sessions remain revoked; new authentication/context selection required |
| MLA-36 | Branch membership transfer changes branch_id in place | Denied; old row ends and new row is created |

These are new design acceptance cases, not tests already run. They must be incorporated into the canonical test catalogue/RTM with approved IDs before implementation; the MLA-* identifiers are proposal-local.

## 12. Decisions settled by this engineering baseline

| Decision | Pilot engineering baseline | Remaining external dependency |
|---|---|---|
| Who manages Organization Memberships? | Institution Administrator only, within own Organization | Institution must appoint/confirm authorized office holders |
| Who manages Branch Memberships? | Institution Administrator across own Organization; Branch Administrator inside exact Branch for staff only | Institution confirms branch delegation practice |
| Who approves Student registration? | Institution Administrator only | Institution confirms registrar/admissions authority |
| Can Doctor/Supervisor manage Memberships? | No | None for pilot |
| Can Student activate or end own Membership? | No; request submission is separate | Self-service removal remains unapproved |
| Can Platform Administrator manage tenant Memberships? | No, not through ordinary Platform privilege | Separate audited support access is deferred |
| Does activation grant a role? | No | Role-to-permission policy remains separate |
| Are lifecycle permissions delegable? | No, not in pilot | Reconsider only under approved delegation catalogue |
| Can an actor manage their own Membership? | No | Recovery/exit handled outside this lifecycle operation |
| Are elevated admin privileges self-service? | No; two-person approval for assignment | First-admin bootstrap must be institution/security approved |
| Can the last Institution Admin be suspended/ended? | Not until a replacement is active; atomic invariant | Out-of-band recovery procedure required if already locked out |
| What happens to Sessions on suspend/end? | Revoke atomically | PostgreSQL/API proof required |
| Does notification failure undo transition? | No; post-commit outbox | Reliable outbox implementation/test required |
| Are role permission grants active now? | No; HUD-03.18 remains Draft | Formal permission catalogue and approval required |

## 13. Decisions that must remain open — not safe to invent

The following cannot be settled by an engineering recommendation alone:

1. The names/offices of real individuals authorized by the College of Human Development / University of Omdurman Islamic to hold Institution Administrator or Branch Administrator authority.
2. Whether the institution's bylaws delegate Student admission review to another office/person outside the Institution Administrator role. Until confirmed, only the designated Institution Administrator is allowed.
3. The institution's legally authoritative source for admission, enrollment, employment and termination status.
4. The initial/first Institution Administrator appointment and locked-out recovery procedure.
5. The final role-to-permission map, formal permission identifiers, permission combination/deny rules and delegation policy (AUTH-OPEN-12).
6. Session MFA/step-up requirements for sensitive lifecycle actions (AUTH-OPEN-01/02/14).
7. Legal/Privacy rules for retaining reasons, evidence references, and audit data.

These items remain blockers to enabling the relevant production permissions, not reasons to weaken the fail-closed defaults.

## 14. Gate status and next sequence

| Work item | Status |
|---|---|
| Membership state machine and uniqueness semantics | Accepted logical pilot baseline in HUD-BE-04.44 v0.2 |
| Technical Membership authority allocation | Defined in this engineering baseline |
| Institutional confirmation of actual office-holders/delegation | OPEN |
| Formal permission catalogue and role mapping | OPEN; HUD-03.18 matrix remains non-operational |
| UI/API traceability and test obligations | Specified; canonical IF/API mapping and tests pending |
| Pre-tenant bootstrap security approval | OPEN |
| Global audit/security/privacy approval | OPEN |
| Credential/contact/session policy dependencies | OPEN |
| Final physical schema approval (Gate B) | OPEN |
| ORM / Alembic | NOT AUTHORIZED |
| PostgreSQL identity/bootstrap integration | NOT STARTED |
| Database privileges/RLS | Later gate; NOT STARTED |

Recommended next order:
1. Obtain institution confirmation of authority holders and admissions source.
2. Formalize the permission catalogue and role-to-permission mapping without changing the accepted scope rules.
3. Close the global audit and pre-tenant bootstrap security reviews.
4. Freeze the canonical physical schema and lock/transaction contract.
5. Only then implement ORM/Alembic and execute the PostgreSQL tests using a direct hudoorak_app LOGIN.
6. Review database grants/RLS after the identity layer passes; do not combine that change with the Membership design PR.

## 15. Explicit non-actions

This document does not activate any permission. It does not create API operations, modify OpenAPI, alter Figma, create database objects, change local or remote databases, add ORM/migrations, change roles/passwords/grants/RLS, or merge a pull request.


## 14. Permission catalogue linkage — 2026-12-15

The lifecycle authority matrix in this document defines **who may perform Membership lifecycle actions**. It does not itself define the full action-level permission catalogue or the remaining role capabilities.

The detailed action-level catalogue and five-role mapping are now specified in:
- `docs/security/HUD-SEC-02-permission-catalogue-and-five-role-mapping-v0.1.md`
- `docs/security/hudoorak-permission-catalogue-v0.1.json`

HUD-SEC-02 preserves the boundaries established here:
- Institution Administrator administers the Organization-owned Membership registry and its child Branch Membership records only through an Organization-scoped membership command.
- Branch Administrator administers eligible non-privileged staff Memberships in the exact Branch and does not decide Student admission or assign roles.
- Doctor, Supervisor and Student have no Membership lifecycle administration capability.
- Platform Administrator remains on a separate Platform principal path.
- Membership lifecycle and role assignment remain separate; activation does not grant a role.
- All state changes remain subject to exact selected Membership, reason, audit, transactional Session revocation and institutional approval.

The accepted model permits up to two active RoleAssignments on one Membership, only when the exact resultant role set matches an institution-operations and security-approved versioned allowlist. The current approved list is empty; Doctor + Supervisor is only a candidate. Branch Administrator + Supervisor is prohibited, Branch Administrator + Doctor is deferred, Student+staff on the same Membership is prohibited, and Platform remains separate. Permission union is restricted to one selected Membership, each permission retains its resource predicate, and assignment provenance/revocation is mandatory. No direct permission grants or delegation are enabled. AUTH-OPEN-12 and Gate B GB-12/GB-13 remain open. No permission was enabled by this update.


## 15. Owner decision — multiple roles per Membership (2026-12-15)

The project owner accepted the **multiple active roles per single Membership** model.

This updates the earlier conservative one-role-per-Membership proposal. The accepted model permits multiple RoleAssignments only when:
- all assignments reference the same User and exact Membership;
- the complete resulting role-ID set exactly matches an approved, versioned combination allowlist;
- the combination has received institution operations and security approval;
- multi-role assignment has two distinct authorized Institution Administrator approvals, neither being the target;
- each role's permission scope and resource relationship remain independently enforced;
- permission union occurs only among active role assignments on the one selected Membership, never across other Memberships;
- each permission decision retains assignment-level provenance so revocation is attributable and precise;
- unlisted, incompatible, pending, revoked, expired or Draft combinations fail closed.

The current allowlist of approved combinations is empty. Doctor + Supervisor is recorded as the first candidate for institutional review, not as a permitted or operational role combination. Branch Administrator + Supervisor is prohibited for separation of duties; Branch Administrator + Doctor is deferred; Institution Administrator + Branch Administrator and Student + any staff/administrator combination on the same Membership are prohibited. Platform remains a separate principal. A maximum of two active assignments is permitted in the design; larger role sets are denied.

This decision approves the composition architecture, not canonical permission IDs, specific office-holder authority or runtime grants. AUTH-OPEN-12 and Gate B GB-13 remain open. No ORM, database schema, migration, API, grant, RLS or runtime policy was changed.


## 16. RoleAssignment lifecycle and scope safeguards — 2026-12-15

HUD-SEC-02 v0.3 supplements the Membership lifecycle with a separate RoleAssignment lifecycle:
- `pending → active | revoked | expired`
- `active → suspended | revoked | expired`
- `suspended → active` only after fresh approval/revalidation, or `revoked | expired`
- `revoked` and `expired` are terminal; a later grant uses a new Assignment ID.

Membership suspension suspends active RoleAssignments in the same transaction. Membership ending revokes all pending/active/suspended RoleAssignments terminally. Membership reactivation does not reactivate those assignments automatically.

Role templates declare compatible Membership scopes independently from permission resource scopes. Institution Administrator is Organization-only; Branch Administrator, Doctor and Supervisor are Branch-only; Student may be Organization- or Branch-bound only when the verified Student affiliation matches. The permission-level SELF/ASSIGNED_RESOURCE scope cannot widen the Membership boundary.

All role-composition and RoleAssignment updates remain draft design only; no persistence or runtime authorization is enabled.
