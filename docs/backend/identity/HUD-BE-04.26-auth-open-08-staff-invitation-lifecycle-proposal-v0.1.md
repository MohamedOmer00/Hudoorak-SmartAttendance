# HUD-BE-04.26 — AUTH-OPEN-08 Staff Invitation Lifecycle Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-06 / AUTH-OPEN-08 |
| Version | 0.1 |
| Status | SECURITY / INSTITUTION DESIGN RECOMMENDATION — ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related contracts | `createStaffInvitation` / `acceptStaffInvitation` |
| Related decisions | AUTH-OPEN-02/04/05/07/08/11/12/14 |
| Implementation boundary | No invitation token service, provider, ORM model, route or permission implemented |

## 1. Purpose and accepted direction

The accepted product rule is that staff onboarding is invitation-only. A staff member does not self-register directly into an active Employee or Membership.

The accepted identity contract has:
- `createStaffInvitation` — an authorized staff inviter requests an invitation;
- `acceptStaffInvitation` — the invitee accepts after proving control of the invitation and meeting account/contact requirements.

AUTH-OPEN-08 remains open for token expiry, resend/rotation, cancellation, inviter revalidation, invitee binding, delivery channel and audit behavior.

## 2. Recommended invitation state model

Candidate states:

- `PENDING`: invitation exists and its current token verifier is active.
- `ACCEPTED`: invitation has been consumed and the requested onboarding transition completed.
- `EXPIRED`: the expiry time passed; token is no longer valid.
- `REVOKED`: inviter/authorized administrator cancelled the invitation.
- `SUPERSEDED`: a resend or replacement invitation invalidated the earlier invitation version.

State transitions should be one-way. A new invitation is created when an expired/revoked/superseded invitation is replaced; a consumed invitation is never reopened.

## 3. Token design and storage

Recommended:
- generate an opaque invitation secret with at least 256 bits of cryptographically secure randomness;
- store only a one-way keyed verifier/digest, not the raw secret;
- bind the verifier to invitation ID, intended invitee binding and purpose;
- token is single-use and invalidated immediately on acceptance, cancellation, expiry or supersession;
- never place the token in logs, analytics, audit metadata, referrer-visible resources or support tickets;
- avoid putting any personal data or role/permission grant into the token itself;
- use a generic acceptance failure response for missing, invalid, expired, revoked, superseded or wrong-invitee tokens where enumeration protection is required.

The token is not an authenticator by itself. It proves possession of the invitation link/secret, not identity, employment, institutional authority or MFA completion.

## 4. Invitee binding

An invitation must be bound to exactly one intended invitee identity:
- for a known existing User: bind to that immutable User ID and require the same authenticated User to accept;
- for a not-yet-registered invitee: bind to the intended canonical recipient contact and require the same verified contact to be controlled at acceptance;
- do not bind by display name, employee name, student number, national identifier or fuzzy contact similarity;
- a contact collision or an existing account that cannot prove ownership must enter the approved account recovery/manual identity-review process;
- the invitation cannot be transferred to another User or contact by editing a display field.

The accepted staff contact policy still applies: verified phone and email are both required before staff activation. The invited delivery contact is not automatically treated as both verified channels.

## 5. Expiry, resend and cancellation recommendations

### 5.1 Expiry

Candidate pilot default for review: **7 calendar days** from invitation creation or the latest explicitly authorized resend. This gives staff a practical acceptance window while limiting the period in which a leaked invitation can be reused.

This is a candidate policy, not an approved duration. The institution may require a shorter period for privileged or temporary staff. The exact expiry must be configurable only within a security-approved range; no unbounded expiry is permitted.

### 5.2 Resend

Recommendation:
- resend is an explicit authorized action, not a passive retry that repeats the same token;
- every resend creates a new token secret and verifier and immediately marks the prior token version SUPERSEDED;
- resend is rate-limited under AUTH-OPEN-05;
- resend revalidates inviter authority and invitation state;
- a replacement may extend the expiry only under the approved resend policy; default candidate is a new 7-day period from the successful resend;
- sending retries for the same issuance use the outbox/provider idempotency key and must not rotate the token repeatedly.

### 5.3 Cancellation/revocation

- an authorized inviter/administrator may revoke a pending invitation only within the inviter's current organization/branch scope and approved permission;
- cancellation invalidates the token immediately;
- if inviter authority or Membership scope has been withdrawn, the invitation may not be resent or amended by that actor;
- expired, accepted, revoked or superseded invitations cannot be accepted;
- cancellation and its audit evidence commit atomically.

## 6. Authority and role-request boundary

At creation and acceptance:
- resolve actor and scope from trusted server-side IdentityContext/Membership, not request-body actor, organization or branch fields;
- verify inviter's current permission for invitation creation within the requested scope;
- store a requested role-template reference only as a request/intent if the accepted API schema includes it;
- do not grant any Role or Permission merely because it was named in the invitation;
- role assignment remains separately governed by AUTH-OPEN-12 and the approved invitation role workflow;
- on acceptance, revalidate inviter authority/current institution policy or an explicit approved delegation record; do not honor a stale invitation created by an actor who no longer had authority;
- self-invitation/self-approval of privileged access is prohibited unless a separately approved narrow process explicitly allows it.

The current `x-authz: TBD` and `x-required-permission: TBD` declarations remain fail-closed. This proposal creates no invitation permission.

## 7. Acceptance transaction

Recommended acceptance flow:
1. Resolve invitation by opaque ID and verifier without revealing existence to an unauthorized caller.
2. Validate state=PENDING, not expired, not revoked/superseded/accepted, and token verifier matches.
3. Resolve or establish the User identity through the accepted account/contact-ownership process; no automatic User merge.
4. Ensure both required staff contacts are verified under the accepted policy.
5. Revalidate institution membership scope, inviter authority/delegation and current role-assignment policy.
6. Create/link the minimal Employee record and requested Membership only after all required proof/authority gates pass.
7. Mark invitation ACCEPTED and invalidate the token.
8. Write audit evidence atomically with the Employee/Membership and invitation state changes.
9. Commit; if the audit, identity or Membership write fails, roll back the complete activation.
10. External notification delivery uses the approved transactional outbox; it is not part of the DB transaction.

No real Employee/Membership activation is authorized until AUTH-OPEN-11 and AUTH-OPEN-12 are approved and implemented.

## 8. Delivery and notification boundary

- Send invitation through an approved verified email or SMS provider behind ContactVerificationPort/notification ports.
- Do not expose a raw token in the provider callback, log, telemetry or audit.
- If the outbox must carry the invitation URL/secret, encrypt the payload at rest, restrict access, expire it and delete/redact it after delivery.
- Delivery success does not mean invitee accepted.
- Provider outage leaves the invitation pending but does not activate User/Employee/Membership.
- Resend, failure and cancellation are audited with non-secret metadata.
- No provider is selected by this proposal; AUTH-OPEN-04 and the provider/privacy review remain open.

## 9. Traceability to existing operations and screens

| Action | Existing operation | Requirements/security | Screen |
|---|---|---|---|
| Create staff invitation | `createStaffInvitation` / IF-IDENTITY-004 | REQ-010; AUTH-OPEN-02/04/05/07/08/11/12/14 | HUD-03.17 staff invitation administration |
| Accept staff invitation | `acceptStaffInvitation` / IF-IDENTITY-005 | REQ-011; AUTH-OPEN-02/04/05/07/08/11/12/14 | HUD-03.6 invitation acceptance |
| Resend invitation | Existing operation requires explicit contract confirmation; no additional operation is invented here | AUTH-OPEN-05/08/12 | HUD-03.17 proposal UI |
| Revoke/cancel invitation | Current contract may need a reviewed extension; no new operation or IF ID is created by this proposal | AUTH-OPEN-08/12 | HUD-03.17 proposal UI |
| Accept and create Employee/Membership | Existing `acceptStaffInvitation` boundary | AUTH-OPEN-07/11/12 and audit/session gates | HUD-03.6 acceptance |

If resend/revoke are not expressible in the accepted 34-operation contract, an approved API change with canonical REQ/IF mapping is required before implementation. Do not silently add verbs or operation IDs.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| INV-T01 | Invitation token is high-entropy and only its verifier is stored |
| INV-T02 | Invitation is bound to exact User or intended canonical recipient contact |
| INV-T03 | Invitation cannot be accepted by a different User/contact |
| INV-T04 | Expired, revoked, superseded or accepted token cannot be reused |
| INV-T05 | Resend rotates token and immediately invalidates the prior token |
| INV-T06 | Outbox retry for one issuance does not create multiple token rotations |
| INV-T07 | Resend revalidates inviter authority and is rate-limited |
| INV-T08 | Cancellation immediately invalidates the token |
| INV-T09 | Inviter scope/authority loss prevents resend/amend/acceptance under stale policy |
| INV-T10 | Request-body actor/organization/branch/role cannot self-assert authority |
| INV-T11 | Invitation cannot grant Role/Permission without the approved role-assignment flow |
| INV-T12 | Staff activation requires both verified phone and email |
| INV-T13 | Invitation acceptance creates at most one current Employee/Membership under approved cardinality |
| INV-T14 | Invitation acceptance and audit/Employee/Membership changes are atomic |
| INV-T15 | Audit failure rolls back acceptance and does not leave an active Employee/Membership |
| INV-T16 | Delivery failure leaves invitation pending and does not activate access |
| INV-T17 | Responses do not enumerate invitation/account existence to unauthorized callers |
| INV-T18 | Token, secret URL, provider credentials and raw contact are absent from logs/audit |
| INV-T19 | Self-invitation/self-approval privilege escalation is denied unless an explicit approved exception exists |
| INV-T20 | Resend/cancel/accept races result in one valid terminal invitation state |

These are proposal-local obligations, not canonical AC IDs and not executed.

## 11. Institution/security decisions still required

| Decision | Authority | Effect |
|---|---|---|
| Invitation expiry duration | Institution product owner + security owner | AUTH-OPEN-08 |
| Resend count/cooldown/token rotation/expiry reset | Security/operations; AUTH-OPEN-05/08 | Blocks final retry policy |
| Cancellation authority | Institution HR/Registrar + AUTH-OPEN-12 | Blocks revoke interface and permission |
| Invitee binding for new/existing User | Product/security; AUTH-OPEN-07/15 | Blocks account linking and transfer rules |
| Role requested in invitation and final grant authority | Security/product; AUTH-OPEN-12 | Blocks effective staff authorization |
| Current inviter authority on acceptance | Security/architecture; AUTH-OPEN-12 | Blocks acceptance activation |
| Provider and delivery/outbox policy | Product/ICTC/security/legal; AUTH-OPEN-04 | Blocks live invitation delivery |
| Employee record/rehire lifecycle | Institution HR/Registrar; AUTH-OPEN-11 | Blocks Employee activation |

## 12. Review conclusion

**RECOMMEND SINGLE-USE, RECIPIENT-BOUND, EXPIRING STAFF INVITATIONS WITH TOKEN ROTATION ON RESEND, IMMEDIATE REVOCATION, AND AUTHORITY REVALIDATION.**

The 7-day expiry is a candidate pilot default, not an approved policy. Existing invitation APIs remain the contract boundary; any missing resend/revoke operations require formal contract change control. AUTH-OPEN-08 remains OPEN and no invitation runtime, provider, permission, model or route is implemented.
