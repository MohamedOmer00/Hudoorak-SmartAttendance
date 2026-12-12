# HUD-03.21 — Biometric Consent, Face Enrollment, Liveness and Withdrawal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.21 |
| Version | 1.0 |
| Status | ACCEPTED — journey design baseline; biometric engine thresholds remain deferred |
| Date | 2026-12-12 |
| Related flow | HUD-03.1 FL-04 — Optional Biometric Enrollment and Consent Withdrawal |
| Related policy | HUD-03.20 — Institution and Branch Settings |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |

## 1. Purpose and design boundary

This specification completes the student-facing face-recognition journey: consent disclosure, camera permission, capture preparation, image quality and liveness checks, enrollment result, failure and retry, manual alternative, consent settings, withdrawal, and deletion outcomes.

Face verification is optional and independent from account creation and ordinary sign-in. Refusing, failing, or withdrawing consent must never block the student's non-biometric attendance route.

This is a static UI design baseline. It does not implement camera access, face recognition, liveness detection, consent persistence, storage deletion, or backend endpoints.

## 2. Figma screen inventory

All mobile screens are 390×844 and use Arabic RTL. The desktop status screen is 1440×960.

| Screen | Figma frame | Design role |
|---|---|---|
| Face Consent Disclosure | 73:1404 | Explain purpose, processing, rights, and collect explicit consent |
| Face Enrollment Preparation | 73:1433 | Explain camera permission and preparation before capture |
| Face Capture and Liveness | 73:1459 | Preview area and separate camera, quality, and liveness status |
| Face Enrollment Result | 73:1486 | Show successful enrollment only after confirmed service result |
| Face Enrollment Failure and Retry | 73:1513 | Explain failure, confirm no template was enrolled, and offer retry/manual path |
| Manual Attendance Alternative | 73:1539 | Explain the authorized staff-assisted non-biometric path |
| Biometric Settings and Consent Status | 73:1562 | Show current consent and enrollment status, purpose, and withdrawal entry |
| Consent Withdrawal Confirmation | 73:1587 | Explain consequences and require explicit confirmation |
| Biometric Template Deletion Result | 73:1612 | Show confirmed deletion only after service confirmation |
| Biometric Consent & Enrollment Status — Desktop | 73:1636 | Desktop version of status, privacy, and withdrawal information |
| Camera Permission Denied | 74:1544 | Explain camera denial and offer re-permission or manual attendance |
| Biometric Withdrawal Pending | 74:1566 | Show an accepted withdrawal request while deletion is being confirmed |
| Biometric Deletion Confirmation Failed | 74:1583 | Show an unconfirmed deletion state and safe support/manual fallback |

## 3. Consent journey

### 3.1 Before asking for consent

The disclosure screen explains, in understandable language:
- the purpose: face verification for attendance at approved attendance points;
- the type of processing: a face sample is checked for quality and liveness and converted into a protected biometric template;
- the student's choice: participation is optional;
- the alternative: an authorized supervisor can verify the student through the university card or student number;
- the right to decline or withdraw later;
- the fact that refusal does not block account access or manual attendance.

The consent checkbox starts unchecked. The primary action remains disabled until the user explicitly checks it. The decline action immediately offers the manual path; it must not be visually subordinated or hidden.

Consent must be recorded as an affirmative user action tied to the exact privacy-notice version shown. The exact persistence schema and the complete legal copy remain implementation/legal-review work.

### 3.2 Permission and capture

- Request camera permission only after the user has consented and explicitly starts enrollment.
- No camera stream or sample capture starts merely because the consent page is opened.
- If permission is denied/unavailable, show the dedicated denial state and a clear way to return to device/browser permissions.
- The user may cancel the process.
- Give practical guidance on lighting, device position, and visible face framing.
- Keep camera permission, image quality, and liveness as distinct status concepts; permission alone is not proof of a successful capture.

## 4. Quality, liveness, and enrollment

1. Capture a sample only after the consent and permission gates pass.
2. Run the approved image-quality and liveness checks.
3. A failed quality/liveness result must not create or activate a face template.
4. A successful sample may be converted to a protected face embedding.
5. Temporary capture material must be deleted after the embedding operation, consistent with FL-04.
6. The protected embedding is associated with the active consent record.
7. Enrollment is complete only after the service confirms the protected template is stored and the enrollment event is recorded.

The UI does not invent an algorithm, motion challenge, frame count, image-quality score, liveness technique, confidence threshold, or recognition model threshold. Those remain biometric-engine/security decisions.

## 5. Failure and retry behavior

The failure screen communicates:
- the check did not complete;
- no biometric template was enrolled;
- the student may correct capture conditions and retry;
- the student may instead use the manual alternative;
- account creation, login, and access to non-biometric attendance are unaffected.

Network failure, timeout, service unavailable, and inconclusive results must not be displayed as successful enrollment. The implementation must reconcile an uncertain operation with the service before offering a retry that could create duplicate templates or consent actions.

## 6. Manual attendance alternative

The manual alternative is a staff-assisted process, not a student self-check-in button.

- Student presents the university card or provides the student number.
- An authorized supervisor verifies the identity against the institution's record.
- The staff member records the required reason and attendance operation.
- The system records the actor, scope, time, outcome, and evidence reference in the audit trail.
- Authorization and institution/branch scope are checked server-side.
- No unapproved staff role gains manual-verification permission merely because the page is visible.

This path remains available when the student declines consent, camera permission is unavailable, enrollment fails, or consent is withdrawn.

## 7. Withdrawal and deletion lifecycle

Withdrawal is a deliberate, separate action with an explicit confirmation.

After confirmation:
1. Mark the active consent as withdrawn.
2. Immediately disable face verification for the affected user/template.
3. Invalidate the associated template and initiate its deletion.
4. Retain consent and withdrawal audit evidence only; do not retain the deleted embedding in general-purpose or audit logs.
5. Preserve the account, membership, attendance history, and other non-biometric records.
6. Continue to offer manual attendance.

The UI distinguishes three possible service outcomes:

| State | User-facing behavior |
|---|---|
| Pending | A withdrawal request was accepted, face verification is disabled, and deletion confirmation is pending |
| Confirmed | Show “deleted” only after the service confirms template invalidation/deletion |
| Not confirmed / error | Do not report success; keep face verification disabled, preserve the request reference, offer support escalation, and continue manual attendance |

A deletion timeout or uncertain result is not permission to reactivate face recognition. The implementation must reconcile deletion state before any later enrollment is accepted.

## 8. Privacy and audit invariants

- Do not include raw face images, camera frames, embeddings, or biometric payloads in general-purpose logs or support tickets.
- Do not expose biometric templates in student, supervisor, institution administrator, or platform support screens.
- Store consent evidence separately from the biometric template, with a reference that allows the service to invalidate/delete the correct template when consent is withdrawn.
- Keep only the consent/action evidence required by the approved audit and retention policy.
- Detailed retention durations are not approved; the UI explicitly marks them as pending and does not invent a numeric value.
- Any support access must be purpose-limited, explicitly granted, least-privilege, and audited.
- The backend is authoritative for consent, enrollment state, deletion state, authorization, and tenant scope.

## 9. Acceptance criteria

| ID | Criterion |
|---|---|
| HUD-BIO-01 | Consent explanation is shown before any camera permission request or capture |
| HUD-BIO-02 | Consent starts unchecked and the primary consent action is disabled until affirmative selection |
| HUD-BIO-03 | Decline leaves manual attendance available and does not block account use |
| HUD-BIO-04 | Camera permission denial has a safe recovery and manual fallback |
| HUD-BIO-05 | Camera, image quality, and liveness statuses are distinct |
| HUD-BIO-06 | No template is enrolled unless quality/liveness pass and the service confirms enrollment |
| HUD-BIO-07 | Temporary capture material is deleted after the embedding operation |
| HUD-BIO-08 | Enrollment success is not shown before service confirmation |
| HUD-BIO-09 | Enrollment failure does not create a template and offers retry/manual path |
| HUD-BIO-10 | Manual attendance requires authorized staff, approved identity evidence, a reason, and audit |
| HUD-BIO-11 | Withdrawal requires explicit confirmation |
| HUD-BIO-12 | Withdrawal disables face verification and initiates immediate invalidation/deletion |
| HUD-BIO-13 | Consent and action evidence remain without retaining the deleted template |
| HUD-BIO-14 | Pending, confirmed, and unconfirmed deletion states are distinguished |
| HUD-BIO-15 | Deletion error never re-enables face verification automatically |
| HUD-BIO-16 | Account, membership, and attendance history remain intact after withdrawal |
| HUD-BIO-17 | No raw biometric material is displayed in general-purpose screens/logs |
| HUD-BIO-18 | Mobile and desktop status/consent experiences are represented in RTL |

## 10. Visual and structural verification evidence

- 13 new frames were created for the biometric journey.
- 12 are mobile frames; one is a desktop status/consent view.
- The new frames use editable native Figma nodes and existing local Card, Alert, Badge, and Button component instances.
- No biometric images, camera samples, or template payloads were placed in the Figma file.
- The full-page structural audit found no empty/placeholder text, no image-filled nodes, and no nested-boundary violations in the current 89-frame screen page.
- Selected screenshots of consent, capture/liveness, withdrawal, and HUD-03.20 settings were rendered and reviewed before the Figma screenshot quota was reached.
- Later screenshot calls for every remaining new frame were blocked by the Figma Starter-plan MCP call limit; those frames therefore have structural verification but not an individually confirmed visual screenshot in this review.

## 11. Deferred decisions and non-goals

- Exact quality thresholds, liveness method, model acceptance threshold, and retry/lockout limits.
- Exact category-specific retention intervals and legal notice wording.
- Detailed camera capture processing architecture and storage encryption/key lifecycle.
- Backend consent APIs, template deletion jobs, status reconciliation, and audit implementation.
- React implementation, live camera behavior, and interactive prototype wiring.
- Final legal approval of the consent/privacy notice.

## 12. Completion boundary

HUD-03.21 is accepted as a complete biometric user-journey design baseline, subject to the deferred biometric-engine/security/legal decisions above. It does not claim camera, AI, storage, consent, deletion, or attendance code has been implemented or tested.
