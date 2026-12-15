# HUD-BE-04.31 — AUTH-OPEN-02 MFA Enforcement Scope and Sensitive-Operation Catalogue Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-02 |
| Version | 0.1 |
| Status | SECURITY / PRODUCT DESIGN RECOMMENDATION — FORMAL ACCEPTANCE REQUIRED |
| Branch | feature/hudoorak-identity-domain-model-proposal |
| Related decisions | AUTH-OPEN-01/02/03/05/12/14/16 |
| Related proposals | HUD-BE-04.19, 04.21, 04.22, 04.27 |
| Implementation boundary | No MFA middleware, policy flag, factor, role mapping, route or runtime change implemented |

## 1. Purpose and accepted minimum

The accepted Hudoorak baseline requires MFA for institution/platform managers and for sensitive operations. AUTH-OPEN-02 remains open for additional account categories, the precise sensitive-operation catalogue, exceptions, enrollment timing, reset authority and step-up assurance.

This proposal recommends how to classify and enforce MFA without treating a displayed role name or job title as a security boundary.

## 2. Recommended enforcement principle

**Enforce MFA based on effective privilege and operation risk, not a displayed role label.**

Two layers are recommended:

1. Account/session MFA: any User holding an effective platform, institution or branch management capability must complete MFA when establishing a privileged session.
2. Operation step-up: an already authenticated User may need fresh MFA immediately before a particularly sensitive operation.

The policy decision should attach to an approved permission definition or operation classification. It must not be inferred from the words Manager, Supervisor, Doctor, Student or Admin shown in the interface.

The account and role catalogues are still unapproved. This proposal does not map any current job title or product role to a permission.

## 3. Candidate account/session categories

| Account / effective privilege | MFA at session establishment | Additional step-up |
|---|---|---|
| Platform administrator with effective platform privileges | Required | Required before platform security, identity, audit, grant, delegation and cross-institution operations |
| Institution administrator/manager with effective management privileges | Required | Required before user/staff management, role/delegation, sensitive export, security settings, audit/legal-hold operations |
| Branch manager or supervisor granted privileged branch administration | Required where the approved permission catalogue classifies the assignment as management/privileged | Required before device provisioning, manual attendance, correction, access control and sensitive branch-data operations |
| Doctor/lecturer with ordinary lecture-attendance capability only | Not automatically required solely because of the title | Required only if an approved operation is classified sensitive |
| Student self-service account | Not mandatory solely because it is a student account under the current minimum | Fresh authentication/step-up for sensitive account-security or high-risk personal-data operations under the final policy |
| User with active delegated privileged permissions | Required when the delegated permission is in the mandatory-MFA category | Step-up before any delegated operation classified sensitive |
| Reviewer/support account | No reviewer/support privilege is presumed | MFA required before approved actions changing identity, admission, access or contact ownership |

The institution and product owner must confirm which actual roles map to these privilege categories. No role-to-permission mapping is created here.

## 4. Candidate sensitive-operation catalogue

The following are candidates for mandatory fresh step-up. This is a risk classification proposal, not an authorization grant.

| Sensitive operation family | Existing contract/component surface | Proposed MFA behavior |
|---|---|---|
| Assign role to Membership | assignRoleToMembership / IF-RBAC-003 | Fresh step-up for requester and independent approver |
| Request/approve/revoke delegation | IF-RBAC-004 operations | Fresh step-up when an effective grant changes |
| Staff invitation creation or privileged management | createStaffInvitation / acceptStaffInvitation; any resend/cancel extension if approved | Fresh step-up for privileged inviter actions |
| Student registration decision | decideStudentRegistration / IF-IDENTITY-003 | Fresh step-up for authorized reviewer decisions |
| Student/User linking or supervised identity correction | claimPreloadedStudentAdmission and any separately approved reviewer/correction workflow | Fresh step-up for exception/reassignment actions |
| Contact ownership change/release | updateMyProfile and any separately approved release/recovery flow | Fresh step-up; stronger proof if old channel is inaccessible |
| MFA factor addition/removal/reset/recovery-code regeneration | startMfaEnrollment, verifyMfaEnrollment, removeMyMfaFactor, regenerateMyRecoveryCodes | Fresh step-up with an existing independent factor or approved supervised recovery |
| Password change/recovery | changeMyPassword / completePasswordRecovery | Reauthentication; MFA/step-up according to account and recovery policy |
| Revoke other sessions | revokeOtherMySessions | Fresh step-up for manager/privileged accounts |
| Bulk personal/student/attendance export | Existing or future approved report/export operations | Fresh step-up when classified as high sensitivity or high volume |
| Institution security/retention settings | Existing or future approved institution settings operations | Fresh step-up for changes to access, retention, privacy, identity or security policy |
| Gate device provisioning/credential rotation/revocation | Gate Attendance administration surface | Fresh step-up for trusted administrators |
| Manual gate attendance/correction/legal hold | Gate Attendance administration surface | Fresh step-up where official attendance or legal evidence is altered |
| Audit read/export and legal-hold placement/release | Existing/future approved audit/hold surface | Fresh step-up for privileged cross-scope or bulk access |

Before any candidate is enabled, it must map to an accepted canonical operation, REQ/IF, approved permission definition, UI action, audit event and test. This list creates no new API or permission.

## 5. Step-up freshness and binding

Recommended:
- Use an approved active factor under AUTH-OPEN-03.
- Candidate freshness window: five minutes from successful step-up.
- Bind the proof to the exact User, server-side session, selected Membership context and intended operation family.
- Re-evaluate authorization and resource scope after successful step-up.
- Step-up for one operation does not authorize another operation or another Membership context.
- Session renewal, Membership change, permission revocation, factor removal or relevant risk event invalidates the applicable step-up state.
- Client-side timestamps or flags are not proof of freshness.

Five minutes is a recommendation for Security Owner review, not an approved global timeout. Factor assurance and operation binding remain open under AUTH-OPEN-03.

## 6. Enrollment and exceptions

When a User receives a privileged management assignment:
- the assignment remains PENDING/non-effective until required MFA enrollment and other prerequisites are met;
- there is no temporary password-only manager access while enrollment is pending;
- the UI may guide the User through enrollment, but the UI state cannot activate privilege;
- enrollment deadlines must align with invitation expiry and staff onboarding policy.

No permanent MFA exemption for privileged accounts is recommended. Any exception must be explicit, narrow, time-limited, independently approved and audited. It cannot weaken the mandatory manager minimum or bypass a sensitive-operation step-up requirement.

Emergency/break-glass access is not enabled or defined here. It requires a separate design with narrow scope, rapid revocation, strong audit and retrospective review.

## 7. Failure behavior

- Missing, unavailable, expired, replayed or incorrectly bound MFA proof denies the sensitive operation.
- A missing MFA verifier/policy fails closed.
- There is no downgrade to password-only, email code or SMS unless the final approved factor policy explicitly permits the alternative for that account/operation.
- A failed step-up does not partially apply the underlying state change.
- Apply centralized AUTH-OPEN-05 rate limits and safe error responses.
- Audit security-relevant outcomes without recording factor secrets, OTPs or recovery codes.

## 8. Traceability

| Requirement / interface | Current operation / screen | MFA implication |
|---|---|---|
| REQ-001/002; IF-AUTH-001/002 | createAuthenticationSession / verifyMfaChallenge; HUD-03.6 | Manager/session MFA baseline |
| REQ-016; IF-AUTH-009 | Password/security operations; HUD-03.16 | Step-up for credential and factor-security changes |
| REQ-009; IF-IDENTITY-003 | Student reviewer decision; HUD-03-23 proposal | Step-up for authorized reviewer decisions |
| REQ-010/011; IF-IDENTITY-004/005 | Staff invitation; HUD-03.17 / HUD-03.6 | Step-up for privileged invitation administration |
| REQ-022/023; IF-RBAC-001/002 | Role templates / Draft permission matrix; HUD-03.18 | Read metadata only; no grant effect |
| REQ-024; IF-RBAC-003 | Role assignment; HUD-03.18 | Fresh step-up for privileged request/approval |
| REQ-025; IF-RBAC-004 | Delegation request/decision/revoke | Fresh step-up for effective authority changes |
| Gate Attendance administrative operations | Device, manual attendance, correction and retention/hold surfaces | Step-up candidate for high-impact actions |

No canonical REQ/IF ID, operationId or permission key is invented.

## 9. Required test obligations

| Test ID | Required invariant |
|---|---|
| MFA-SCOPE-T01 | Platform administrator cannot establish a privileged session without MFA |
| MFA-SCOPE-T02 | Institution manager cannot establish a privileged session without MFA |
| MFA-SCOPE-T03 | Branch management MFA follows approved privilege classification, not UI title |
| MFA-SCOPE-T04 | Doctor/lecturer title alone does not create an MFA or permission grant |
| MFA-SCOPE-T05 | Student title alone does not create a manager privilege |
| MFA-SCOPE-T06 | Delegated privileged permissions enforce their approved MFA requirement |
| MFA-SCOPE-T07 | Sensitive-operation classification comes from server-side policy |
| MFA-SCOPE-T08 | Client-side hiding/showing cannot bypass server-side MFA |
| MFA-SCOPE-T09 | Step-up proof is bound to exact User, session and Membership context |
| MFA-SCOPE-T10 | Step-up for one operation cannot authorize another |
| MFA-SCOPE-T11 | Expired, replayed or wrong-factor proof is rejected |
| MFA-SCOPE-T12 | Permission and resource scope are rechecked after step-up |
| MFA-SCOPE-T13 | Unavailable verifier fails closed |
| MFA-SCOPE-T14 | Privileged assignment remains pending until MFA prerequisites pass |
| MFA-SCOPE-T15 | Support or invitation flows cannot create a permanent MFA bypass |
| MFA-SCOPE-T16 | Any approved exception is time-limited, independently approved and audited |
| MFA-SCOPE-T17 | Session/Membership/factor revocation invalidates relevant step-up state |
| MFA-SCOPE-T18 | Audit excludes factor proofs, TOTP secrets and recovery codes |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 10. Decisions and authorities still required

| Decision | Required authority | Effect |
|---|---|---|
| Which effective management capabilities require MFA at login | Security owner + product owner | AUTH-OPEN-02 |
| Additional mandatory account categories | Security owner + institutional product owners | AUTH-OPEN-02 |
| Final sensitive-operation catalogue | Security owner + product owner | AUTH-OPEN-02 |
| Step-up freshness and factor assurance | Security owner | AUTH-OPEN-02/03 |
| Enrollment deadline and non-enrollment behavior | Security + institution operations | AUTH-OPEN-02/03/08 |
| Exceptions and emergency access | Security + institutional governance | AUTH-OPEN-02/12 |
| Assignment/delegation approval authority | Security + product/institution owners | AUTH-OPEN-12 |
| Gate Attendance sensitive-operation classification | Security + attendance product owner | AUTH-OPEN-02/12 |

## 11. References

1. OWASP Cheat Sheet Series, **Multifactor Authentication Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html (reviewed 2026-12-14).
2. OWASP Cheat Sheet Series, **Authorization Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html (reviewed 2026-12-14).
3. NIST, **SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management**, July 2025 — https://pages.nist.gov/800-63-4/sp800-63b.html. No AAL is assigned by this proposal.

## 12. Review conclusion

**RECOMMEND MFA BASED ON EFFECTIVE MANAGEMENT PRIVILEGE AND OPERATION RISK, NOT DISPLAY ROLE NAME.**

The existing minimum remains manager MFA and sensitive-operation step-up. This proposal provides a candidate operation catalogue and a five-minute freshness window for review; no category, exemption or numeric window is approved. AUTH-OPEN-02 remains OPEN. No policy middleware, permission flag, factor, route or runtime behavior is implemented.
