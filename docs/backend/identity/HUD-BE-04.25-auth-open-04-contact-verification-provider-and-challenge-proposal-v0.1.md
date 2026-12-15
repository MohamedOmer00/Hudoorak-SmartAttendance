# HUD-BE-04.25 — AUTH-OPEN-04 Contact Verification Provider and Challenge Lifecycle Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-06 / AUTH-OPEN-04 |
| Version | 0.1 |
| Status | PROVIDER-NEUTRAL SECURITY DESIGN — PROVIDER / COST / POLICY ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related policies | HUD-BE-04.8/04.9 contact model; HUD-BE-04.23 rate limits |
| Related decisions | AUTH-OPEN-04/05/07/08/10/15 |
| Implementation boundary | No SMS/email provider, credential, challenge adapter or endpoint change implemented |

## 1. Purpose and accepted contact policy

The accepted product baseline states:
- Student phone verification is required.
- Student email may be absent.
- Staff and institutional/platform administrators must have verified phone and email.
- Only verified, non-retired contacts may be used as sign-in or recovery identifiers.
- Phone canonicalization uses E.164 with explicit region selection; email is case-insensitive for Hudoorak login/uniqueness while preserving display form.
- Contact equality does not merge accounts and does not prove ownership of an admission record.

AUTH-OPEN-04 remains open for provider/fallback, challenge lifetime, retry/resend, delivery failure, anti-enumeration, cost/availability monitoring and provider-secret handling.

## 2. Provider-neutral architecture recommendation

Keep provider selection behind the accepted `ContactVerificationPort` boundary. Application/domain logic must not depend on one SMS vendor or email delivery SDK.

The first pilot should support:
- one approved email-delivery provider or institution-controlled mail gateway;
- one approved SMS provider or institution-controlled SMS gateway;
- provider health and delivery observability;
- an explicit fallback plan that does not weaken identity proof.

Do not select a provider from public marketing claims alone. Before selection, compare:
- Sudan coverage and local carrier reachability;
- email deliverability and domain authentication support;
- delivery latency and failure visibility;
- provider API authentication and secret rotation;
- data processing location, subcontractors and privacy terms;
- cost, service level, support and incident escalation;
- rate limits, throughput and bulk-send abuse protections;
- exportability and ability to change providers without rewriting domain logic.

An OIU-operated gateway may be considered only if ICTC confirms ownership, support, data-processing authority and a documented interface. Do not reuse credentials from the university student portal or automate public login pages.

## 3. Challenge data and purpose binding

A verification challenge should be bound to:
- an opaque challenge ID;
- the exact purpose (for example phone verification or email verification);
- the target User or pre-auth registration correlation;
- the exact Contact record/channel being verified;
- a server-generated creation and expiry time;
- a one-time secret verifier;
- attempt and resend metadata;
- delivery state and provider correlation reference;
- invalidated/consumed state.

The code must not be interchangeable between:
- phone and email verification;
- sign-in and recovery;
- password recovery and contact change;
- invitation acceptance and student admission claim;
- different Users, registrations, Memberships or sessions.

A challenge identifier is not an authentication credential. Knowing its ID must not reveal the code or account state.

## 4. One-time code properties

Recommended baseline for email/SMS contact ownership verification:
- generate an 8-digit numeric code using a cryptographically secure random generator;
- candidate validity period: 10 minutes from issuance;
- each code is single-use and purpose-bound;
- on successful verification, mark the challenge consumed and update contact verification state in one transaction;
- a resend invalidates the prior outstanding code before issuing the replacement;
- do not allow multiple simultaneously valid codes for the same subject/purpose/contact;
- do not log the raw code or include it in analytics, audit metadata, error details or provider diagnostics.

The 8-digit and 10-minute values are proposed product defaults for review, not accepted security thresholds. The exact attempt count, resend count, cooldown and source/account limits remain under AUTH-OPEN-05 and must be approved with the provider's operational constraints.

### 4.1 Safe verifier storage

Because a short numeric code has a small search space, a plain unsalted hash is vulnerable to offline enumeration if the challenge table is exposed.

Recommendation:
- store a keyed HMAC/verifier over the code plus challenge ID and purpose, using a dedicated secret managed outside the database;
- retain a key version identifier so key rotation can be managed;
- compare proofs using a maintained constant-time comparison path;
- keep key material out of SQL, logs, source control and provider payload metadata;
- expire and purge consumed/expired challenge payloads according to an approved short retention period;
- do not reuse password Argon2 hashes as the OTP verification mechanism.

The HMAC key-management and storage policy must be accepted with the wider secrets/key-management controls.

## 5. Challenge lifecycle

Candidate state flow:

```text
REQUESTED
  -> PENDING_DELIVERY
      -> DELIVERED
      -> DELIVERY_FAILED / RETRY_PENDING
  -> VERIFIED (single use)
  -> EXPIRED
  -> INVALIDATED (resend, contact change, cancellation)
  -> EXHAUSTED (approved attempt policy reached)
```

The provider delivery result is operational metadata, not ownership proof. A provider success response does not verify the contact; only successful user presentation of the correct bound challenge does.

Rules:
- issue a challenge only after applying AUTH-OPEN-05 rate-limit decisions;
- the verification API returns a generic response even where the account/contact does not exist or cannot be used;
- delivery retries use an idempotency/correlation key and do not create multiple simultaneously valid challenges;
- provider timeout is an unknown delivery outcome, not proof of failure or success; retry behavior must not disclose whether the contact is registered;
- a verification response must not contain the raw code or provider response;
- a code that is wrong, expired, previously used, wrong-purpose or bound to another subject fails the same generic verification outcome where required to avoid enumeration.

## 6. Resend, abuse and enumeration behavior

- Resend invalidates the prior active challenge and creates a new code.
- Rate limits apply independently to the account/registration, canonical contact digest, source IP and endpoint.
- Per-account/contact keys use a keyed pseudonymous digest; raw phone/email must not appear in rate-limit keys or metrics.
- No numeric account lockout/resend thresholds are selected here; AUTH-OPEN-05 owns them.
- Responses must not reveal if a phone/email is already attached to an account or whether a recovery request was accepted for a real account.
- Avoid timing differences between existing and non-existing contact paths where practical.
- A successful verification changes only the exact Contact row that was challenged; it must not merge Users, activate Memberships or resolve Student admission ownership.
- A failed delivery must not make the contact verified.

## 7. Contact change and primary-contact promotion

When a signed-in User changes phone or email:
1. Require the current authenticated session and approved step-up/re-authentication for sensitive contact changes.
2. Create a pending contact record with canonical and display values.
3. Keep the prior verified contact active and primary until the new contact is verified, unless the User explicitly retires it under the approved release policy.
4. Send the new contact's purpose-bound challenge.
5. After successful proof, atomically verify the new contact, promote it under the approved primary-contact rule, and audit the change.
6. Notify the prior verified contact through the approved contact-change notification process (AUTH-OPEN-15).
7. Do not release the old canonical contact automatically; its ownership remains reserved until a separate verified retirement/release process succeeds.

A failed or conflicting verified-uniqueness claim must not reveal another User or transfer that contact. It must enter the approved recovery/support route.

## 8. Transactional delivery and provider outage handling

External email/SMS delivery must not occur while a database transaction is held open.

Recommended pattern:
1. In one database transaction, persist the pending challenge state and an outbox delivery request with an opaque correlation ID.
2. Commit.
3. A worker sends the email/SMS through ContactVerificationPort.
4. The worker records delivery success/failure without logging the code or raw provider payload.
5. A retry reuses the same challenge only within the approved policy and idempotency rules; if a new code is generated, the older challenge is invalidated.
6. User verification consumes the challenge and updates the Contact record plus audit evidence atomically.

The outbox payload contains a sensitive delivery secret. If it must carry the raw one-time code to a worker, it must be encrypted at rest, access-restricted, short-lived and deleted/redacted once delivery is complete or expired. A provider API key or reusable credential is never stored in the outbox row.

Provider outage behavior:
- Do not mark the contact verified.
- Keep account/registration state pending; no Membership activation or admission claim occurs.
- Return a generic service-unavailable/delivery-pending result that does not reveal account existence.
- Alert operations with provider health metrics, not raw recipient values or codes.
- Do not fall back to an unapproved provider or portal login automation.

## 9. Student, staff and admission boundaries

| Scenario | Allowed contact rule | Must not be inferred |
|---|---|---|
| Student self-registration | Verified phone required; email optional | Email absence does not invalidate a student account |
| Student preloaded claim | Verify approved contact ownership linked to the exact authoritative admission record | Contact verification alone does not prove student record ownership |
| Staff invitation | Verified phone and email required before activation | Invitation or email verification alone does not establish employment authority |
| Manager account | Verified phone and email plus approved MFA policy | Email/SMS verification is not MFA |
| Contact change | Verify new contact while retaining old one until the accepted release flow | New contact similarity does not merge Users |
| Password recovery | Use only approved recovery channel and separate recovery proof | Ordinary contact verification is not a full MFA recovery procedure |

## 10. Traceability to accepted contracts and UI

| Action | Existing operation | Requirement/security | Screen |
|---|---|---|---|
| Start contact verification | `startContactVerification` / IF-IDENTITY-001 | REQ-006; AUTH-OPEN-04/05/07/15 | HUD-03.6 / HUD-03.16 |
| Confirm contact verification | `confirmContactVerification` / IF-IDENTITY-001 | REQ-006; AUTH-OPEN-04/05/07/15 | HUD-03.6 / HUD-03.16 |
| Claim preloaded admission | `claimPreloadedStudentAdmission` / IF-IDENTITY-002 | REQ-007; AUTH-OPEN-07/10/15 | HUD-03.6 |
| Student self-registration | `submitStudentRegistration` / IF-IDENTITY-003 | REQ-008/009; AUTH-OPEN-04/07/09/10 | HUD-03.6 and reviewer proposal |
| Staff invitation | `createStaffInvitation`, `acceptStaffInvitation` / IF-IDENTITY-004/005 | REQ-010/011; AUTH-OPEN-04/05/07/08/11/12 | HUD-03.17 / HUD-03.6 |
| Update verified contact | `updateMyProfile` / IF-USER-002 | REQ-013; AUTH-OPEN-04/07/15 | HUD-03.16 |
| Recovery delivery | `requestPasswordRecovery`, `completePasswordRecovery` | REQ-004/005; AUTH-OPEN-01/04/05/14/16 | HUD-03.6 |

No new operationId, IF ID, permission key or UI action is invented. Provider state/error behavior must map to the existing shared response envelopes after contract review.

## 11. Required test obligations

| Test ID | Required invariant |
|---|---|
| CONTACT-T01 | Phone challenge is bound to exact User/registration, Contact and PHONE_VERIFY purpose |
| CONTACT-T02 | Email challenge is bound to exact User/Contact and EMAIL_VERIFY purpose |
| CONTACT-T03 | Challenge for one purpose cannot verify another purpose |
| CONTACT-T04 | Code is generated using a cryptographically secure generator and meets approved length |
| CONTACT-T05 | Verifier is keyed and raw code is absent from database/log/audit output |
| CONTACT-T06 | Code expires server-side at the approved lifetime |
| CONTACT-T07 | Successful challenge is single-use; replay fails |
| CONTACT-T08 | Wrong code, expired, invalidated, wrong-purpose and cross-user proof cannot verify contact |
| CONTACT-T09 | Resend invalidates prior challenge before issuing a new one |
| CONTACT-T10 | Delivery retries are idempotent and do not create multiple valid codes |
| CONTACT-T11 | Provider success does not itself mark a Contact verified |
| CONTACT-T12 | Provider failure/timeout leaves contact unverified and account pending |
| CONTACT-T13 | Existing/non-existing contact initiation returns anti-enumerating response behavior |
| CONTACT-T14 | Rate limits apply to account/contact, source and endpoint buckets |
| CONTACT-T15 | Provider credentials and raw codes are absent from logs, metrics, outbox diagnostics and audit |
| CONTACT-T16 | New contact becomes primary only after successful ownership proof |
| CONTACT-T17 | Prior verified contact remains active until approved release/retirement |
| CONTACT-T18 | Verified canonical phone/email uniqueness race permits only one User owner |
| CONTACT-T19 | Student email remains optional while student phone verification remains required |
| CONTACT-T20 | Staff activation requires both verified phone and email under accepted policy |
| CONTACT-T21 | Provider outage cannot activate a Membership or resolve a Student admission record |
| CONTACT-T22 | Outbox/audit/contact state transaction rolls back or retries safely on database/audit failure |
| CONTACT-T23 | National identifier and unapproved student reference are not ingested into contact verification flow |
| CONTACT-T24 | Delivery/verification UI error states remain accessible and do not enumerate account/contact existence |

These are proposal-local tests, not canonical AC IDs and not executed.

## 12. Provider and institutional decisions still required

| Decision | Authority | Effect |
|---|---|---|
| SMS provider or institution-controlled gateway | Product owner + OIU ICTC + security/legal | Blocks real phone delivery integration |
| Email provider/gateway and sending domain | Product/operations + security/legal | Blocks real email delivery integration |
| Provider fallback and delivery SLA | Product/operations | Blocks production delivery policy |
| Challenge TTL/retry/resend/attempt numeric values | Security + operations, AUTH-OPEN-05 | Blocks final numeric challenge policy |
| Contact change and prior-channel notifications | Product/security, AUTH-OPEN-15 | Blocks safe contact replacement |
| Account recovery channel proof | Security, AUTH-OPEN-01/03/04/15/16 | Blocks real recovery integration |
| Data processing/retention and provider contract | Legal/privacy owner | Blocks real personal data transfer |
| Provider-secret/key management | Security/operations | Blocks credentials and secret configuration |

## 13. References

1. OWASP Cheat Sheet Series, **Authentication Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html (reviewed 2026-12-14). It discusses generic responses, login throttling, account lockout denial-of-service risk and recovery behavior.
2. OWASP Cheat Sheet Series, **Multifactor Authentication Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html (reviewed 2026-12-14). Contact verification codes do not substitute for an independent MFA factor.
3. OWASP Cheat Sheet Series, **Credential Stuffing Prevention Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.html (reviewed 2026-12-14).

## 14. Review conclusion

**RECOMMEND PROVIDER-NEUTRAL, PURPOSE-BOUND, ONE-TIME CONTACT CHALLENGES WITH KEYED VERIFIERS, TRANSACTIONAL DELIVERY OUTBOX AND ANTI-ENUMERATION.**

The provider and numeric retry/cooldown policy remain institution/security decisions. The accepted Student/Staff contact requirements remain unchanged. AUTH-OPEN-04 remains OPEN, and no provider integration, credential, challenge adapter, route or production data processing is implemented.
