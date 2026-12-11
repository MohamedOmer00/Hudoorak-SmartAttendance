# HUD-03.1 — Identity and Onboarding User Flow Specification

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.1 |
| Version | 1.0 |
| Status | ACCEPTED — flow design baseline |
| Date | 2026-12-11 |
| Related requirements | HUD-01 — Identity, Accounts, Memberships, Onboarding, Biometric Consent |
| Related architecture | ADR-HUD-002-001, ADR-HUD-002-002, ADR-HUD-002-003 |
| Related interaction design | HUD-02.3 — Data Flow & Component Interaction |

## 1. Purpose and boundaries

This specification defines the user journeys for signing in, selecting an active membership, registering students, inviting staff, and optionally enrolling or withdrawing face recognition consent.

It defines user-facing and authorization decision points. It does not define the database schema, detailed UI screens, production API implementation, or the internal cryptographic/session design. Those belong to their designated engineering tasks.

The first institution pilot is the Human Development College, Omdurman Islamic University, Al-Arda campus. The flows are designed for later multi-institution operation.

## 2. Identity model constraints

- One person has one unified Hudoorak user account.
- A user account is separate from organization/branch memberships, roles, permissions, and the student record.
- A person may have multiple active or inactive memberships and must use an explicitly selected active context when required.
- Similar names or profile resemblance alone must never be treated as sufficient evidence to merge accounts.
- The backend is authoritative for identity resolution, membership validity, role scope, and authorization.
- Client-side route guards and hidden navigation items are usability controls, not security boundaries.

## 3. Flow inventory

The following diagrams are stored in the existing Hudoorak FigJam file and were visually reviewed.

| Flow ID | Diagram | Reviewed reference |
|---|---|---|
| FL-01 | Unified Login and Membership Selection | HUD-03.1 — Unified Login and Membership Selection (Reviewed v1.1) |
| FL-02 | Student Onboarding | HUD-03.1 — Student Onboarding (Reviewed v1.1) |
| FL-03 | Staff Invitation and Membership Activation | HUD-03.1 — Staff Invitation and Membership Activation (Reviewed v1.1) |
| FL-04 | Optional Biometric Enrollment and Consent Withdrawal | HUD-03.1 — Optional Biometric Enrollment and Consent Withdrawal (Reviewed v1.1) |

FigJam board: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

Earlier drafts of FL-01, FL-02, and FL-04 are marked SUPERSEDED. Use only the Reviewed v1.1 diagrams.

## 4. FL-01 — Unified login and membership selection

1. The user enters an email address or phone number and password.
2. The backend resolves the account and verifies credentials.
3. Authentication failures use a generic user-facing message and must not reveal whether an account exists.
4. MFA is completed when required by the account security policy.
5. The backend establishes a secure server-side session.
6. Active memberships are loaded.
7. If there is one active membership, it is selected as the candidate context. If there are multiple memberships, the user selects the organization and branch context.
8. The backend validates that the selected membership is active and that the user has the required permissions.
9. Only after successful validation is the active membership context established and the authorized dashboard loaded.

An inactive membership, revoked access, or unauthorized context must not be accepted because a browser sends its identifier.

## 5. FL-02 — Student onboarding

Two registration routes are supported.

### 5.1 Preloaded admission list

- Student provides the student number.
- The system finds and checks an eligible admission record.
- The required phone number is verified.
- The system checks whether a unified user account already exists.
- If no account exists, a new unified account can be created.
- If an account exists, ownership must be verified before linking. Failed or ambiguous ownership is held for authorized identity review; the system must not create a duplicate account merely to bypass an unresolved identity match.
- The verified student record is linked to the unified user and an institution membership is created and activated.

### 5.2 Self-registration with review

- Applicant submits student details and a required phone number.
- The phone number is verified.
- A pending registration request is created.
- Authorized institution staff reviews the request.
- Rejected requests return a safe reason/notification.
- Approved requests resolve the person against existing verified identities.
- If an existing account is found, ownership must be proven before linking.
- If no verified account exists, a unified account is created.
- Ambiguous or unverified matches are held for authorized identity review.
- The approved student record is linked and the institution membership is activated.

Student email is not mandatory where a student does not have one; the required verified phone remains part of the student registration path.

## 6. FL-03 — Staff invitation and membership activation

- Staff accounts are invitation-only; there is no open staff self-registration route.
- An authorized institution or branch administrator chooses the role and organization/branch scope.
- The backend validates that the inviter may grant the requested role within the requested scope.
- The system creates a one-time invitation with an expiry and sends it to the invited contact channel.
- On acceptance, the backend verifies that the token is valid, unexpired, not revoked, and not already used.
- The invitee proves ownership of the invited contact.
- An existing unified account may be linked only after account ownership verification. Otherwise, a new unified account is created.
- Account security and credentials are confirmed, MFA is enrolled according to account policy, and the scoped staff membership is activated.
- Invitation creation, validation, acceptance, and activation are auditable events.

The role/scope selected by an inviter is always checked by the backend; the invitation link itself does not confer authority.

## 7. FL-04 — Optional biometric enrollment and consent withdrawal

- Face enrollment is optional and independent of account creation and ordinary sign-in.
- The system explains biometric processing and rights before requesting explicit consent.
- Declining consent leaves the manual attendance option available.
- After consent, a face sample is captured and checked for image quality and liveness.
- A valid sample is converted into a face embedding.
- Temporary capture material is deleted after the embedding operation.
- The protected embedding is stored with a reference to the active consent record, and an enrollment audit event is recorded.
- On consent withdrawal, the system marks consent as withdrawn, invalidates and deletes the stored face embedding, and retains the consent/audit evidence only.
- Manual attendance remains available following withdrawal.

Images, embeddings, and raw biometric payloads must not be written to general-purpose logs.

## 8. Security and privacy invariants

1. Identity resolution and membership authorization are server-side.
2. No automatic user-account merge is permitted on name similarity or profile similarity alone.
3. Membership scope is checked on every protected backend operation, not only at login.
4. Invitation tokens are one-time, expiring, revocable, and validated server-side.
5. Staff access is only activated through a valid invitation and verified invitee contact.
6. Student self-registration remains pending until authorized review accepts it.
7. Biometric participation is optional and requires explicit recorded consent.
8. Biometric enrollment failure or consent refusal must not block the non-biometric attendance route.
9. Consent withdrawal triggers invalidation and deletion of the associated face embedding.
10. Audit records retain relevant consent/action evidence without retaining the deleted embedding.
11. Security-sensitive failures must not reveal account existence, hidden tenant records, or internal authorization detail to unauthorized clients.

## 9. Acceptance criteria

| ID | Acceptance criterion | Expected result |
|---|---|---|
| HUD-FLOW-01 | Sign in with valid email or phone and password | Account is authenticated |
| HUD-FLOW-02 | Invalid credentials | Generic failure; no account enumeration |
| HUD-FLOW-03 | MFA is required by account policy | Session is not established until MFA succeeds |
| HUD-FLOW-04 | User has multiple memberships | User selects a context and backend validates it |
| HUD-FLOW-05 | Selected membership is inactive or unauthorized | Context is denied server-side |
| HUD-FLOW-06 | Student uses preloaded admission record | Eligibility and phone verification are required |
| HUD-FLOW-07 | Existing user account is identified | Ownership is verified before linking; no similarity-only merge |
| HUD-FLOW-08 | Student self-registers | Request remains pending until authorized review |
| HUD-FLOW-09 | Staff account is created | A valid staff invitation is required |
| HUD-FLOW-10 | Invitation is expired, revoked, or already used | Acceptance is rejected |
| HUD-FLOW-11 | Inviter requests role/scope beyond authority | Backend rejects invitation creation |
| HUD-FLOW-12 | Student declines face enrollment | Manual attendance remains available |
| HUD-FLOW-13 | Face sample fails quality/liveness | Embedding is not enrolled; recapture or manual path is offered |
| HUD-FLOW-14 | Student withdraws face consent | Embedding is invalidated/deleted; consent/audit evidence remains |
| HUD-FLOW-15 | Unauthorized client attempts protected access | Backend denies the action regardless of frontend state |

These are design acceptance criteria, not evidence that production code or automated tests have already been implemented or passed.

## 10. Deferred implementation details

The following are not changed by this flow specification:
- Exact MFA enforcement policy by role/account category, except that MFA is required when the account policy says so.
- OTP delivery provider, delivery retries, and rate-limit thresholds.
- Exact invitation expiry duration and resend limits.
- Exact identity-review evidence and escalation workflow.
- Exact biometric quality thresholds, liveness method, and model acceptance threshold.
- Full screen layouts, responsive breakpoints for each journey, and final content copy.

These details must be resolved in the relevant authentication/security/biometric/UI tasks before implementation.

## 11. Completion status

HUD-03.1 — Identity and Onboarding User Flows is complete and accepted as a user-flow design baseline.

The four referenced diagrams have been visually inspected. Earlier flawed drafts are marked SUPERSEDED.

This approval covers flow design only. It does not mean login, registration, invitations, MFA, biometric consent, or frontend screens have been implemented or tested in the running system.
