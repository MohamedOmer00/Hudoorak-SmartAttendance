# HUD-BE-04.28 — AUTH-OPEN-15 Account Linking and Contact-Change Notification Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-06 / AUTH-OPEN-15 |
| Version | 0.1 |
| Status | SECURITY / PRODUCT DESIGN RECOMMENDATION — ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Related decisions | AUTH-OPEN-04/05/07/09/10/12/14/15/16 |
| Related artifacts | HUD-BE-04.8, HUD-BE-04.19, HUD-BE-04.21, HUD-BE-04.25 |
| Implementation boundary | No account-linking service, notification provider, contact mutation, route or model implemented |

## 1. Purpose and existing policy

AUTH-OPEN-15 covers proof required to link a preloaded Student or existing User, reauthentication/step-up, notification to old and new contact channels, delivery failure handling, suspicious-change response and contact replacement cooldown/recovery.

The accepted Hudoorak contact baseline already states:
- phone canonicalization uses E.164 with explicit region selection for national-format input;
- email login/uniqueness is case-insensitive for Hudoorak, while display value is preserved;
- verified, non-retired contacts are globally reserved to one User irrespective of User account state;
- contact equality or display-name similarity does not merge Users;
- Students must verify phone; student email is optional;
- staff/administrative accounts require verified phone and email.

This proposal defines a safe process direction without creating automatic account linking or account merging.

## 2. Fundamental separation: contact proof is not identity proof

A verified phone/email proves control of that channel. It does not, by itself, prove:
- ownership of an academic admission record;
- employment with the institution;
- authority to appoint a reviewer;
- entitlement to an existing User account that the requester cannot authenticate into;
- permission to merge two existing User accounts.

For a preloaded Student claim, channel proof must be bound to the exact authoritative source record and satisfy AUTH-OPEN-10. A contact entered by the claimant and then verified only proves that they control the entered contact; it does not prove that the source record belongs to them.

Never merge or reassign Users or Student records by matching name, phone string, email alias, student number, national identifier or fuzzy similarity alone.

## 3. Existing-account contact change recommendation

For a signed-in User who wants to change a phone or email:

1. Require the current authenticated session.
2. Require fresh reauthentication/step-up under the approved AUTH-OPEN-02/03/14 policy when changing a sign-in or recovery identifier.
3. Create a new pending UserContact with channel, display value and canonical value; it is not a sign-in or recovery identifier while unverified.
4. Apply the approved AUTH-OPEN-05 throttling policy before issuing a challenge.
5. Verify the new channel using a purpose-bound AUTH-OPEN-04 challenge.
6. Re-check global verified-contact uniqueness in the database transaction that finalizes verification.
7. Keep the prior verified contact active and primary until the new contact is verified and the change is committed. Do not release the previous canonical value as a side effect.
8. Notify the prior verified channel that a contact change was requested and, after successful completion, that it was completed, subject to provider/policy availability.
9. Notify the new channel of successful verification/change.
10. Write the contact state transition and required audit evidence atomically.

A collision with another verified User's contact produces a generic conflict path. It must not disclose the other User, transfer the contact, merge accounts or let support “free” the number without the separate contact-release process.

### 3.1 If the old channel is unavailable

If the User cannot access the prior verified channel:
- do not silently bypass the old-channel notification/proof policy;
- route to a separately approved account-recovery/supervised identity-review process;
- require independent identity proof proportionate to the risk;
- record the reviewing authority, evidence reference, decision and timestamps without storing unnecessary personal documents in the identity audit log;
- preserve the old contact as reserved until the approved release/retirement process succeeds;
- revoke sessions or require fresh authentication if the risk assessment indicates possible account takeover.

No waiting period, support override or exception authority is assigned here. These are security and institutional policy decisions.

## 4. Linking a preloaded Student record to a User

Recommended flow:
1. Resolve the authenticated User from the server-side session.
2. Require reauthentication/step-up appropriate to account linking.
3. Resolve the candidate admission record within the institution's trusted source integration.
4. Confirm the exact source-record identity, eligible status and institution scope under AUTH-OPEN-10.
5. Prove ownership using a trusted contact already associated with that exact source record, or a supervised registrar-approved identity check.
6. Verify that the Student record is not already linked to a different User and that the User does not already have a conflicting Student identity within the institution.
7. If any record/contact/User is ambiguous or already linked, quarantine for authorized review. Do not merge or reassign automatically.
8. Create the StudentIdentityLink only after the proof and authority checks pass.
9. Commit the link and required audit evidence atomically.
10. Notify the prior verified channels or affected account as required by the approved policy.

A university student number alone is not proof of account ownership. A public student-number lookup page is not an approved identity source or verification service.

## 5. Linking an existing User or resolving duplicate accounts

Recommended default:
- do not merge two existing Users automatically;
- do not reassign a verified contact from one User to another because a person claims both accounts;
- require proof of control of the already authenticated account and proof of control of the channel being linked;
- if the person cannot authenticate to one of the accounts, use the approved supervised recovery process rather than an ordinary profile update;
- preserve both account histories and all membership/student/employee relationships until an explicit, formally approved account-merge design exists.

A contact collision should return a generic response and support a secure internal case reference. It must not tell an unauthenticated requester which account currently owns the number/email.

No general User-merge operation is defined or authorized by this proposal.

## 6. Notification policy recommendation

For a normal contact change:
- send a notification to the prior verified channel when a change is requested;
- send a completion notification to the prior channel after successful change;
- send a verification/completion notification to the new channel after proof;
- use only the minimum message content needed; never include the password, OTP, session ID, recovery proof or full sensitive record;
- notification delivery is not proof of contact ownership; successful challenge proof is.

If delivery to the prior channel fails:
- record a safe delivery-failure result;
- do not silently treat the notification as delivered;
- follow the approved recovery/exception policy;
- do not roll back a validly completed contact change solely because a post-commit notification provider is unavailable, unless the final accepted policy explicitly requires a pre-change notification acknowledgement;
- the system must distinguish “contact verified and changed” from “notification delivery pending/failed” without leaking information to unauthorized callers.

The exact timing and whether prior-channel notification must be delivered before completion are unresolved product/security decisions. The safer pilot recommendation is to attempt notification before and after the change, but do not make a failed message delivery itself an identity-proof mechanism.

## 7. Suspicious-change and session response

Treat the following as risk signals requiring the approved policy response:
- attempts to replace both phone and email in one session;
- repeated failed proofs or contact collisions;
- contact change shortly after password recovery or MFA reset;
- requests originating from a newly authenticated or anomalous session;
- simultaneous attempts to claim a preloaded Student identity and replace its contact;
- repeated changes across several accounts using the same device/network.

Recommended controls:
- apply AUTH-OPEN-05 layered rate limits;
- require fresh MFA/step-up for high-risk changes;
- generate an auditable security alert with minimal metadata;
- optionally place the change in a pending/review state if the approved risk policy requires;
- revoke or rotate sessions when the account-takeover risk is material;
- do not expose risk-scoring internals to an unauthenticated requester.

Numeric risk thresholds, hold periods and emergency recovery rules remain unselected.

## 8. Atomicity and audit requirements

For a contact change or Student link:
- state transition and required audit record commit in the same database transaction;
- uniqueness conflict or audit failure rolls back the contact/link state change;
- challenge consumption and contact verification cannot diverge into a verified contact with an unconsumed proof;
- notification delivery is a separate outbox action after commit;
- raw OTPs, proofs, full contact values and identity documents are excluded from audit metadata;
- global User/contact events require the approved AUD-ERD-01 PLATFORM audit scope; never fabricate an Organization for a global event.

## 9. Traceability to existing operations and screens

| Action | Existing operation | Requirement / security | Screen |
|---|---|---|---|
| Start/confirm contact proof | startContactVerification / confirmContactVerification — IF-IDENTITY-001 | REQ-006; AUTH-OPEN-04/05/07/15 | HUD-03.6 / HUD-03.16 |
| Claim preloaded Student | claimPreloadedStudentAdmission — IF-IDENTITY-002 | REQ-007; AUTH-OPEN-07/10/15 | HUD-03.6 |
| Submit Student self-registration | submitStudentRegistration — IF-IDENTITY-003 | REQ-008/009; AUTH-OPEN-09/10/15 | HUD-03.6 / reviewer proposal |
| Update profile/contact | updateMyProfile — IF-USER-002 | REQ-013; AUTH-OPEN-04/07/14/15 | HUD-03.16 |
| Request recovery | requestPasswordRecovery / completePasswordRecovery | REQ-004/005; AUTH-OPEN-01/04/05/14/15/16 | HUD-03.6 |
| Supervised collision/duplicate review | No fully approved general account-merge operation | AUTH-OPEN-09/10/12/15 | Authorized reviewer/support workflow requires separate approval |

No new operationId, logical IF identifier, permission key or general account-merge endpoint is created. If the accepted API does not express a necessary notification status or supervised recovery case, add it only through formal REQ/IF/OpenAPI change control.

## 10. Required test obligations

| Test ID | Required invariant |
|---|---|
| LINK-T01 | Contact change requires an authenticated User and approved step-up |
| LINK-T02 | New contact is pending and cannot sign in/recover before verification |
| LINK-T03 | Prior verified contact remains active until approved change completion |
| LINK-T04 | Contact change verifies the exact new Contact and purpose |
| LINK-T05 | Global unique verified-contact constraint prevents two Users owning the same canonical value |
| LINK-T06 | A contact collision does not reveal the existing User |
| LINK-T07 | A contact collision never merges or reassigns Users automatically |
| LINK-T08 | Prior/new channel notifications follow the approved delivery policy |
| LINK-T09 | Notification failure is recorded and never falsely reported as delivered |
| LINK-T10 | Provider outage does not mark a contact verified |
| LINK-T11 | Student claim requires the exact institution/source record and approved ownership evidence |
| LINK-T12 | Student number, display name or fuzzy similarity alone cannot prove Student ownership |
| LINK-T13 | Already-linked Student/User collision is quarantined; no reassignment occurs |
| LINK-T14 | Cross-institution Student/User linking is denied |
| LINK-T15 | Existing User linking requires proof of the authenticated account and new contact ownership |
| LINK-T16 | Support/reviewer cannot transfer a verified contact without approved supervised process |
| LINK-T17 | Audit failure rolls back contact/StudentLink state change |
| LINK-T18 | Contact verification proof is consumed atomically with contact verification |
| LINK-T19 | Contact change after password recovery/MFA reset follows the approved risk/step-up policy |
| LINK-T20 | Contact-change event audit contains no OTP, raw proof, session secret or unnecessary full contact value |
| LINK-T21 | Session revocation/rotation follows approved policy after high-risk contact changes |
| LINK-T22 | Account-not-found and contact-collision responses remain anti-enumerating |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 11. Remaining decisions and authorities

| Decision | Required authority | Effect |
|---|---|---|
| Old-channel notification must precede or follow change | Product/security owner | Determines contact-change sequence |
| Old channel unreachable / supervised recovery | Security + institution management | Blocks exceptional contact release/change |
| Proof for an existing User link | Security/product | Blocks account linking |
| Admission-source proof for Student claim | Registrar/data owner; AUTH-OPEN-10 | Blocks StudentIdentityLink creation |
| Contact release/retirement policy | Product/security; AUTH-OPEN-07 | Blocks reassigning a verified contact |
| Risk thresholds/holds | Security/operations; AUTH-OPEN-05 | Blocks automated suspicious-change response |
| Notification provider and data-processing terms | Product/ICTC/legal; AUTH-OPEN-04 | Blocks real notification channels |
| MFA step-up and session invalidation | Security; AUTH-OPEN-01/03/14/16 | Blocks production contact-change/account-linking flows |

## 12. Review conclusion

**RECOMMEND VERIFIED-CHANNEL OWNERSHIP, EXACT SOURCE-RECORD PROOF FOR STUDENT CLAIMS, NO AUTOMATIC USER MERGE, AND AUDITED CONTACT-CHANGE NOTIFICATIONS.**

Contact control is not the same as academic identity proof. A verified channel cannot override admission-source authority, account ownership, or a global uniqueness collision. AUTH-OPEN-15 remains OPEN; no account-linking service, contact mutation, notification provider, permission, route or runtime behavior is implemented.
