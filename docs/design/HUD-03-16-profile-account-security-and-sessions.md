# HUD-03.16 — Unified Profile, Account Security and Active Session Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.16 |
| Version | 1.0 |
| Status | ACCEPTED — profile and account-security screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.4 |
| Related identity flows | HUD-03.1 — Identity and Onboarding User Flows |
| Related architecture | ADR-HUD-002-002 — Web Frontend Architecture; ADR-HUD-002-003 — Runtime and Deployment Baseline |
| Related audit design | HUD-03.12 — Audit, Security Events and Change Detail Screens |
| Related design system | HUD-03.4 — Design System Foundations |

## 1. Purpose and scope

This work item defines three shared account screens:
- Unified user profile and membership context.
- Account security overview and credential/MFA controls.
- Active-session inventory and session revocation controls.

The screens apply to a unified Hudoorak user account independently of whether the current membership represents a student, doctor, supervisor, branch administrator, or institution/platform administrator. The content and permitted actions remain sensitive to the active membership and the user's granted permissions.

This work item builds on the approved identity separation:
- A person has one unified user account.
- Memberships and roles are linked to the account separately.
- A student record is not the same thing as the login account.
- Switching organization/branch context is a server-validated operation.

The screens are static Figma assets. They do not update account data, change passwords, enroll MFA, verify contact channels, or terminate sessions in the running system.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Audience | Figma frame |
|---|---|---|---|---|
| PROF-01 | Unified User Profile | `/app/profile` | Authenticated user | `52:945` |
| SEC-01 | Account Security Overview | `/app/security` | Authenticated user | `52:1010` |
| SEC-02 | Active Sessions Management | `/app/security/sessions` | Authenticated user | `52:1090` |

The routes are recorded in HUD-03.2 — Screen Inventory and Navigation Sitemap v1.4.

## 3. PROF-01 — Unified User Profile

### 3.1 Purpose

Provide a shared place for the user to review personal contact details, display preferences, and the memberships associated with the unified account.

### 3.2 Profile fields

The screen represents:
- Full name.
- Phone number.
- Email address, where available.
- Interface language preference.

The profile screen distinguishes login/contact identity from institution-specific student/employee records. It does not expose a full edit form for a student's academic identity or an employee's employment record.

### 3.3 Contact verification

- Changing the phone number requires a fresh ownership-verification process.
- Adding or changing an email address requires the relevant verification flow before it can be treated as verified.
- A student may not have an email address; the profile design therefore allows the email field to remain unprovided.
- A display-language change does not change account identity, role, or permissions.

The Figma example phone and email values are placeholders and are not real contact records.

### 3.4 Unified account and memberships

The right-hand panel shows:
- A unified account identifier.
- An example active institutional membership.
- The role/branch context associated with that membership.
- A link to account security.

Changing the active membership must be validated by the backend and restricted to memberships that are active and available to the user. A browser-supplied membership ID must never be trusted by itself.

## 4. SEC-01 — Account Security Overview

### 4.1 Purpose

Provide a clear view of the account's key security controls and safe entry points to password, MFA, contact-verification, and session-management operations.

### 4.2 Security status

The screen shows illustrative statuses for:
- Multi-factor authentication (MFA) through an authenticator app.
- Verified phone number.
- Email address, if present and verified.

The sample status values are not fetched from a live account.

### 4.3 Password update

The screen includes:
- Current password.
- New password.
- Confirm new password.
- Update password action.

Implementation requirements:
- Password input controls must use secure masked input behavior.
- Password values must not be displayed in logs, audit-event payloads, analytics, or error messages.
- The backend must enforce the approved password policy and verify the current credential before replacing it.
- Password storage remains subject to the approved Argon2id password-hashing decision.
- Password updates must trigger the approved session/security policy. The implementation must decide and test whether other sessions are revoked immediately or whether the user is prompted to revoke them.

The design does not display or store any actual password value.

### 4.4 MFA and authenticator enrollment

The screen shows whether MFA is enabled and indicates that authenticator enrollment is completed through a separate protected challenge.

Important constraints:
- Do not reveal the MFA shared secret in a general account-security page.
- Do not display recovery codes in ordinary profile or audit screens.
- Enrollment secrets and recovery codes, where used, must be shown only through the dedicated one-time secure flow and must never be written to ordinary logs.
- Recovery-code regeneration or MFA reset must require the approved re-authentication and audit process.

The current screen indicates status and provides a safe explanation; it does not expose a QR code, shared secret, or recovery code.

### 4.5 Contact channels and account notices

The screen distinguishes verified phone, unverified/unprovided email, and MFA status. It also provides guidance to review recent account-security notices without exposing authentication secrets.

The support team must never request a user's password, verification code, session token, or session file.

## 5. SEC-02 — Active Sessions Management

### 5.1 Purpose

Let an authenticated user review sessions associated with their own unified account and revoke sessions they no longer recognize.

### 5.2 Session summary

The illustrative screen shows:
- Three active sessions.
- One current session.
- Two other sessions.

These are mock UI values, not an actual account/session query.

### 5.3 Session list fields

Each session row shows:
- A device/browser description.
- A safe platform descriptor.
- A coarse or generic device context where appropriate.
- Last activity time.
- Current/active status.

The design intentionally does not display:
- Session tokens or cookies.
- Refresh tokens.
- Passwords or authentication secrets.
- Full raw credential values.
- Exact user location as proof of device identity.

Device or location information is a descriptive signal only. It must not be treated as proof that the device is trusted.

### 5.4 Session actions

The right-hand panel explains:
- The current session remains active unless the user signs out of it.
- A selected other session may be terminated after confirmation.
- The user may terminate other sessions.

A session-revocation operation must be performed by the backend and must prevent the revoked session from continuing to use protected operations. The UI must not show success until the server confirms the revocation.

When revoking the current session, the interface must guide the user through a safe sign-out/redirect rather than leaving the user on a page that appears authenticated after the session is gone.

### 5.5 Audit behavior

Important session-management actions must create the appropriate security/audit evidence, such as:
- Session termination requested.
- Session termination confirmed or failed.
- Current-session sign-out.
- Security policy action following a password/MFA change.

Audit records must identify the actor and target session safely without storing the session secret itself.

## 6. Security, privacy and authorization invariants

1. Profile data belongs to the unified user account; membership and student/employee details remain separate domain records.
2. The backend verifies ownership before allowing a user to update their own profile or contact details.
3. Contact changes require the approved verification challenge before becoming verified.
4. A student email may remain unprovided when no email is available.
5. Membership switching must validate active membership and permissions server-side.
6. Password inputs must be masked and password values must never be logged.
7. Password storage follows the approved Argon2id design.
8. MFA secrets and recovery codes must not appear in normal profile, security, session, or audit views.
9. A user can list or revoke only sessions owned by their unified account.
10. A user cannot revoke or inspect another user's sessions by changing an ID or URL.
11. Session identifiers, cookies, refresh tokens, and other bearer credentials must never be rendered or written to ordinary audit logs.
12. Session revocation, password updates, MFA changes, and contact verification remain auditable security actions.
13. Device labels and approximate location signals do not establish device trust by themselves.
14. Support personnel must not request passwords, MFA values, or session files.
15. Any sensitive action must require the corresponding backend permission and any required re-authentication challenge.

## 7. Reusable component and design-system integration

The three screens reuse:
- Input for profile/contact fields and password-change controls.
- Badge for MFA, verification, and session states.
- Card for membership/session summary.
- Alert for account-security and privacy guidance.
- Primary, Secondary, and Danger buttons for updates and session actions.
- NavigationItem for shared authenticated navigation.

The screens use the HUD-03.4 semantic color and typography foundations. No flattened images or rasterized UI were used.

## 8. Visual and structural validation

All three screens were rendered and visually reviewed.

| Check | Unified Profile | Account Security | Active Sessions |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 64 | 79 | 74 |
| Frames | 12 | 17 | 15 |
| Component instances | 14 | 17 | 15 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

One layout issue was corrected:
- The Active Sessions panel initially extended 16 px beyond the main workspace. The panel and its two columns were resized from 680 px to 664 px. The final screenshot confirms that all session rows, security guidance, and termination action remain visible.

The final structural audit passed for all three 1440×960 frames, confirmed the shared header/main/sidebar, found no flattened images, and reported zero direct-child overflow findings.

The text audit did not find literal session secrets, MFA shared secrets, or credential values in the designed frames.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-PROF-01 | Unified profile presents personal contact and language preferences | PROF-01 |
| HUD-PROF-02 | Email may remain unprovided where unavailable | PROF-01 |
| HUD-PROF-03 | Phone/email change is linked to verification | PROF-01 and this specification |
| HUD-PROF-04 | Unified user account is distinguished from institution membership | PROF-01 |
| HUD-SEC-01 | Account security overview shows MFA/contact status | SEC-01 |
| HUD-SEC-02 | Password change requires current/new/confirm inputs | SEC-01 |
| HUD-SEC-03 | MFA secrets and recovery codes are not exposed in ordinary UI | SEC-01 |
| HUD-SEC-04 | Active session count and session list are represented | SEC-02 |
| HUD-SEC-05 | User can terminate other sessions through a confirmed action | SEC-02 |
| HUD-SEC-06 | Session revocation is ownership-checked server-side | This specification |
| HUD-SEC-07 | Session/password/MFA actions are auditable without logging secrets | This specification |
| HUD-SEC-08 | All three Figma frames pass structural checks | Figma audit |
| HUD-SEC-09 | All final screens are visually reviewed | Figma screenshots |
| HUD-SEC-10 | No flattened images or literal credential secrets appear in the frames | Figma audit |

These are screen-design acceptance criteria. They do not mean that profile APIs, contact verification, password updates, MFA enrollment, or session revocation have been implemented and tested.

## 10. Completion status and boundaries

HUD-03.16 — Unified Profile, Account Security and Active Session Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 frames, 46 reusable component instances, no flattened images, and zero direct-child overflow findings.

The screens do not implement profile persistence, phone/email verification, password hashing or update, MFA enrollment/recovery, active-session queries, session revocation, or audit-event storage. These remain engineering work for the identity, authorization, session-management, audit, and frontend phases.
