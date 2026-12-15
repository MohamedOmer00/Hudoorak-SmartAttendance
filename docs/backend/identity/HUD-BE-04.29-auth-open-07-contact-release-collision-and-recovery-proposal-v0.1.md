# HUD-BE-04.29 — AUTH-OPEN-07 Contact Release, Collision and Recovery Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-04 / AUTH-OPEN-07 |
| Version | 0.1 |
| Status | SECURITY / PRIVACY DESIGN RECOMMENDATION — ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Related proposals | HUD-BE-04.8, HUD-BE-04.9, HUD-BE-04.25, HUD-BE-04.28 |
| Implementation boundary | No contact-release service, merge workflow, provider, schema or runtime behavior implemented |

## 1. Accepted contact ownership baseline

The owner-approved bounded decisions are:
- Phone canonicalization uses E.164; national-format input requires an explicitly selected region and the display value is preserved.
- Hudoorak email login/uniqueness is case-insensitive; the entered display value is preserved; plus-tags, dots and provider-specific aliases are not collapsed.
- A verified, non-retired phone/email is globally reserved to exactly one User regardless of whether that User is active, suspended or disabled.
- Account suspension/disablement does not release contact ownership.
- Contact equality, name similarity or a student number does not merge Users or prove Student ownership.

AUTH-OPEN-07 remains open for ownership proof, safe contact release/recovery, historical collision cleanup, transaction/race behavior, provider compatibility and operational policy.

## 2. Contact lifecycle states

Recommended contact lifecycle:

| State | Meaning | May sign in/recover? | Owns canonical value? |
|---|---|---|---|
| PENDING | Submitted but not verified | No | No global verified claim yet |
| VERIFIED_CURRENT | Ownership proved; not retired | Yes, if account policy permits | Yes, globally |
| RETIREMENT_PENDING | User requested replacement/retirement; process not complete | Existing verified contact remains usable only under approved account policy | Yes; no reassignment yet |
| RETIRED | Explicitly released through approved process | No | No longer holds the verified-current unique claim, subject to retention/tombstone policy |
| DISPUTED/REVIEW_HOLD | Collision, suspicious takeover or supervised review | No new ownership transfer while unresolved | Existing verified owner remains reserved until adjudication |

A disabled/suspended User may still own a VERIFIED_CURRENT contact. User account state does not automatically change UserContact state.

## 3. Ordinary contact replacement while the User retains account access

Recommended flow:
1. User authenticates to their existing account.
2. Require fresh reauthentication/step-up appropriate to the risk; the exact factor policy depends on AUTH-OPEN-02/03.
3. Submit the new phone/email as a PENDING contact.
4. Verify the new contact through the exact purpose-bound challenge for that User and channel.
5. Re-check the unique verified-contact constraint in the finalization transaction.
6. Mark the new contact VERIFIED_CURRENT and promote it according to the approved primary-contact rule.
7. Mark the prior contact RETIRED only if the User explicitly requested replacement and the approved notification/recovery safeguards are satisfied.
8. Write both contact state changes and mandatory audit evidence atomically.
9. Notify the prior channel of the requested/completed change and notify the new channel of completion, subject to the approved delivery policy.

Recommended security rule: verify the replacement contact before retiring the existing verified contact. If the new proof fails, the old verified contact remains unchanged.

The prior contact's global ownership is not released by simply adding a new pending value or changing the display field.

## 4. Safe retirement and release proof

The verified-contact claim may be released only by an explicit approved contact-retirement process. It must never be released because:
- User account becomes inactive, suspended, locked or disabled;
- a Membership or Employee relationship ends;
- a phone/email provider says a message bounced;
- a support operator edits a database field;
- another person verifies that they currently control the same number/address;
- a User with a similar name or student number claims the value;
- an account has not logged in for an arbitrary period.

### 4.1 Recommended release routes

**Route A — authenticated owner replacement**
- authenticated User proves control of the current account;
- fresh step-up is completed;
- replacement contact is verified;
- old contact retirement is explicitly requested;
- prior-channel notification and approved recovery safeguards are performed;
- old contact transitions to RETIRED atomically with the approved new-contact state.

**Route B — supervised account recovery when the owner has lost the old channel**
- the requester does not get the verified contact merely by proving current access to that channel;
- the requester must first recover the existing User account through a separate approved identity-recovery process;
- evidence may include an independently enrolled MFA factor, current account password plus approved step-up, or a supervised institutional identity process where applicable;
- after the account is securely recovered, Route A is used to replace the contact;
- for privileged accounts, require the approved independent reviewer/dual-control process; do not allow a help-desk operator to transfer the contact based on a phone call or document image alone.

**Route C — institution-approved correction of a legacy/historical collision**
- use only for a documented data-quality error or legally authorized correction;
- identify the authoritative owner and scope;
- preserve the existing User/contact history and audit;
- require accountable data/security approval and a two-sided correction record;
- never use ordinary contact change as an account-merge shortcut.

No unverified or externally supplied assertion is enough to release an existing contact.

## 5. Contact collision behavior

A collision occurs when:
- a new verification claim matches a VERIFIED_CURRENT contact owned by another User;
- historical imports create duplicate verified-contact claims;
- two simultaneous users attempt to verify the same canonical value;
- an old phone number is recycled and the new holder attempts to use it.

Recommended behavior:
1. The database unique index arbitrates concurrent claims; an application pre-check is not sufficient.
2. Only one User can own a given verified/non-retired canonical contact at a time.
3. A losing claim gets a generic conflict outcome. It must not reveal the owner, account status, institution, number of matching accounts or whether the value is used for login/recovery.
4. The losing contact remains PENDING or transitions to DISPUTED/REVIEW_HOLD; it does not become sign-in/recovery-capable.
5. No automatic User merge, contact transfer, Student link, Membership activation or Employee activation occurs.
6. Support receives a protected case correlation ID and the minimum evidence needed; raw contacts and secrets are excluded from ordinary audit logs.
7. The existing owner may release the contact only through Route A/B/C.
8. A recycled phone number does not automatically transfer the old Hudoorak account or its contact ownership to the new telecom subscriber.

This avoids an account-takeover path where control of a recycled number alone lets a new holder seize the former owner's User account.

## 6. Historical collision cleanup

Before enabling the global unique index on real legacy account data:
- run a read-only inventory for duplicate canonical phone/email values among existing records;
- distinguish verified/current, pending/unverified, retired and malformed values;
- use the approved phone/E.164 and Hudoorak email canonicalization rules;
- do not merge Users based on matching data;
- do not select a winner by lowest ID, earliest row, active status or recent login alone;
- quarantine collisions and have an accountable product/data/security owner decide each affected case;
- preserve original contact display values and audit evidence under the approved retention policy;
- after adjudication, enforce the unique constraint in a migration with concurrency-safe finalization.

No real contact data may be exported to ordinary logs or a public report. The cleanup must be performed using a protected, access-controlled process.

## 7. Abandoned accounts, recycled numbers and retention

The project must distinguish three different concepts:
- **Account state:** whether the User may authenticate.
- **Contact ownership:** which User owns a verified contact value.
- **Data retention/deletion:** how long Hudoorak retains a contact record or tombstone.

An abandoned/disabled account does not automatically free its phone/email. However, never-reused contacts forever may make recycled-number adoption impossible. The project therefore needs a formal retention and safe-release policy before defining any automatic release.

Recommended interim pilot rule:
- no automatic release based on inactivity, account suspension or account disablement;
- no automatic transfer on provider delivery failure;
- contact release occurs only after an authenticated owner-driven replacement or supervised recovery/correction process;
- any automatic release after a legally approved deletion/retention event must be specified separately, with proof, notice, hold and tombstone safeguards;
- no retention duration is invented here.

A global unique index should protect VERIFIED_CURRENT non-retired contacts. If a later retention policy permits erasure, the database must preserve whatever minimal tombstone/reference is legally allowed to prevent accidental reassignment or duplicate identity until the release is formally approved. The exact tombstone design and lawful retention basis remain open.

## 8. Notification and incident controls

For a normal authenticated contact change, recommend:
- notify the old verified channel that a change was requested;
- send a completion notice after success;
- notify the new contact after verification;
- include no password, OTP, recovery token, session secret or sensitive student record detail;
- notify through the transactional outbox after the state change commits, while recording delivery failure.

For suspicious contact takeover signals:
- apply AUTH-OPEN-05 account/contact/source rate limits;
- require fresh MFA/step-up under AUTH-OPEN-02/03;
- invalidate/rotate sessions according to AUTH-OPEN-01/14/16;
- create a protected security incident/case with minimal metadata;
- suspend the contact change or place it under review only through an approved policy; do not invent an automatic lockout or risk threshold.

## 9. Database and transaction requirements

The existing HUD-BE-04.10 candidate unique index remains:

- Unique channel + canonical_value for contacts whose verified_at is not NULL and retired_at is NULL.
- The predicate must not depend on User account_state.
- A primary contact must be verified and non-retired.
- Global uniqueness is enforced at the database layer so concurrent verification cannot result in two owners.

The verification/release transaction should include:
- lock/re-check of the Contact and User ownership state;
- one-time challenge consumption, if proof is challenge-based;
- contact state change;
- unique-claim result;
- required audit event;
- any local identity-link state change, if part of the approved workflow.

If a mandatory audit or uniqueness check fails, roll back the state change. External notifications remain outbox work after commit. Never hold a long database transaction open while waiting for SMS/email delivery.

## 10. Traceability to current interfaces

| Action | Existing interface | Requirement/security | Screen/workflow |
|---|---|---|---|
| Add/verify contact | startContactVerification / confirmContactVerification — IF-IDENTITY-001 | REQ-006; AUTH-OPEN-04/05/07/15 | HUD-03.6 / HUD-03.16 |
| Update own profile/contact | updateMyProfile — IF-USER-002 | REQ-013; AUTH-OPEN-07/14/15/16 | HUD-03.16 |
| Recover account | requestPasswordRecovery / completePasswordRecovery | REQ-004/005; AUTH-OPEN-01/03/04/05/07/15/16 | HUD-03.6 |
| Claim preloaded Student | claimPreloadedStudentAdmission — IF-IDENTITY-002 | REQ-007; AUTH-OPEN-07/10/15 | HUD-03.6 |
| Review student claim | decideStudentRegistration — IF-IDENTITY-003 | REQ-009; AUTH-OPEN-09/10/12/15 | Reviewer proposal |
| Supervised contact/account correction | No general account-merge or contact-transfer interface currently approved | AUTH-OPEN-07/09/12/15 | Requires separate authorized support/reviewer workflow |

No new operationId, IF ID, permission key or account-merge route is created.

## 11. Required test obligations

| Test ID | Required invariant |
|---|---|
| CONTACT-REL-T01 | Verified non-retired contact remains reserved when User is suspended, disabled or locked |
| CONTACT-REL-T02 | Contact is not released by Membership/Employee ending |
| CONTACT-REL-T03 | Contact replacement requires authenticated account proof and approved step-up |
| CONTACT-REL-T04 | Replacement contact must be verified before prior contact is retired |
| CONTACT-REL-T05 | A failed replacement leaves the prior verified contact unchanged |
| CONTACT-REL-T06 | New claimant cannot claim an existing verified contact through channel control alone |
| CONTACT-REL-T07 | Contact collision response does not reveal the other User or institution |
| CONTACT-REL-T08 | Concurrent verification allows exactly one global owner |
| CONTACT-REL-T09 | Recycled phone number does not transfer the old User account to the new subscriber |
| CONTACT-REL-T10 | Contact release requires explicit authorized workflow and audit |
| CONTACT-REL-T11 | Supervised recovery has independent evidence and approved separation of duties |
| CONTACT-REL-T12 | No account merge or Student reassignment is performed during ordinary contact change |
| CONTACT-REL-T13 | Historical duplicate cleanup does not choose a winner automatically |
| CONTACT-REL-T14 | Unique index remains global across User account states |
| CONTACT-REL-T15 | Contact-retirement/release transaction rolls back on audit failure |
| CONTACT-REL-T16 | Notification failures are represented accurately and do not reveal account existence |
| CONTACT-REL-T17 | Raw contacts, proofs, OTPs and session secrets are absent from audit/log output |
| CONTACT-REL-T18 | Any retention/tombstone rule preserves legal hold and approved release constraints |

These are proposal-local tests, not canonical AC IDs and not executed.

## 12. Decisions and accountable authorities still required

| Decision | Authority | Effect |
|---|---|---|
| Old-channel proof/notification and release conditions | Security owner + product owner | AUTH-OPEN-07/15 |
| Lost-old-channel recovery and supervised review | Security + institution management | AUTH-OPEN-07/09/12/15 |
| Historical collision resolution authority | Product/data owner + security owner | Blocks real-data unique-index migration |
| Recycled phone and contact retention/tombstone policy | Legal/privacy + product/security | Blocks any automated release/erasure rule |
| Notification provider/failure policy | Product/ICTC/legal | AUTH-OPEN-04/15 |
| Global audit scope and retention | Security/audit/legal | AUD-ERD-01/02 |
| Exact Student admission ownership proof | Registrar/data owner | AUTH-OPEN-10 |

## 13. Review conclusion

**RECOMMEND NO AUTOMATIC CONTACT TRANSFER, OWNER-VERIFIED REPLACEMENT, SUPERVISED RECOVERY FOR LOST CHANNELS, GENERIC COLLISION RESPONSES AND DATABASE-ENFORCED GLOBAL OWNERSHIP.**

This preserves the accepted global contact uniqueness rule without pretending that account inactivity or a recycled phone number provides identity proof. AUTH-OPEN-07 remains OPEN pending security, privacy and product approval; no contact-release adapter, cleanup migration, retention rule, permission or runtime behavior is implemented.
