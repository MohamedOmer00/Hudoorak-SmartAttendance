# HUD-03.6 — Authentication and Registration Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.6 |
| Version | 1.0 |
| Status | ACCEPTED — Figma screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related flows | HUD-03.1 — Identity and Onboarding User Flows |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related foundations | HUD-03.4 — Design System Foundations v1.1 |
| Related components | HUD-03.5 — Core Components Library |

## 1. Purpose and scope

This work item establishes the first high-fidelity Figma screens for authentication, account recovery, contact verification, student registration, staff invitation acceptance, MFA, and registration progress.

The screens reuse the local components and design tokens from HUD-03.4 and HUD-03.5. Arabic is the primary visual direction and RTL is used for the Arabic screens. Both desktop and mobile layouts are represented where they are most important to the journey.

This is a Figma design deliverable. It does not claim that authentication, account registration, OTP delivery, MFA, invitations, password recovery, or backend APIs have been implemented.

## 2. Figma organization

Figma file: https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7

The Figma Starter plan attached to the file permits three pages. The existing three-page limit was reached by Cover, Foundations, and Components. Therefore HUD-03.6 screens were placed as named frames on the existing `Components & Screens` page instead of creating a fourth page. The component source sets remain on this page and the screens use instances of those components.

Main screen group:
- `Authentication — HUD-03.6` — ID `24:50`.

The group contains the Desktop and Mobile sign-in layouts. Additional screens are separate frames on the same page for easy inspection and future prototyping.

## 3. Screen inventory

There are 11 screen frames in the HUD-03.6 baseline.

| ID | Screen | Figma frame ID | Layout |
|---|---|---|---|
| AUTH-01 | Sign in | `24:54` | Desktop, RTL |
| AUTH-02 | Sign in | `24:89` | Mobile, RTL |
| AUTH-03 | Student registration — preloaded admission and self-registration paths | `26:68` | Desktop, RTL |
| AUTH-04 | MFA verification | `26:114` | Desktop, RTL |
| AUTH-05 | Password recovery request | `27:106` | Desktop, RTL |
| AUTH-06 | Staff invitation acceptance | `27:124` | Desktop, RTL |
| AUTH-07 | Student registration status | `27:147` | Desktop, RTL |
| AUTH-08 | Contact/phone verification | `28:122` | Desktop, RTL |
| AUTH-09 | Student self-registration | `28:140` | Mobile, RTL |
| AUTH-10 | Reset password | `30:148` | Desktop, RTL |
| AUTH-11 | Staff account security setup | `30:169` | Desktop, RTL |

All 11 expected frame IDs were re-read from the Figma file. No required screen frame was missing.

## 4. Screen behavior and design notes

### 4.1 Sign in — Desktop and Mobile

Routes:
- `/auth/sign-in`

The sign-in screen contains:
- Email address or phone number.
- Password.
- Primary sign-in action.
- Password recovery entry.
- Student registration entry.
- A clear note that staff accounts are activated through institutional invitation only.
- Language choice for Arabic/English.

The Desktop layout pairs a brand panel with a focused form card. The Mobile layout uses a compact brand header and a single-column form.

The password field is masked in the visual example. Its helper text reflects the accepted minimum password-length policy. Authentication errors must be generic and must not disclose whether a user account exists.

### 4.2 Student registration — Desktop

Route:
- `/register/student`

Two paths are presented together:

**Preloaded admission record**
- Enter student number.
- Verify required phone number.
- Resolve an existing unified user account when present.
- Verify ownership before linking an existing account.
- Never merge accounts based only on similar names.

**Self-registration**
- Enter full name.
- Enter required phone number.
- Enter email optionally.
- Submit a pending registration request.
- Show that an authorized institution employee must review and approve the request.

### 4.3 Student self-registration — Mobile

Route:
- `/register/student`

A single-column mobile form contains full name, student number when available, required phone number, and optional email. It explains that the institution reviews the request before activating the membership. The design uses a vertically scrollable mobile content canvas.

### 4.4 Contact verification

Route:
- `/auth/verify-contact`

The screen asks for a six-digit verification code and identifies the destination in masked form. It shows a resend cooldown and a safe path to correct the contact detail.

The code shown in the Figma example is a placeholder only. The implementation must use a short-lived, rate-limited verification challenge delivered through the approved provider, with attempt limits and audit events.

### 4.5 MFA verification

Route:
- `/auth/mfa`

The screen asks for the current six-digit code from the authenticator application. It also exposes a recovery-code route and warns users never to share the code with support staff.

The MFA screen is reached only from a valid pending authentication challenge. A successful password check alone does not establish the final authenticated session when MFA is required by policy.

### 4.6 Password recovery and reset

Routes:
- `/auth/forgot-password`
- `/auth/reset-password`

The recovery request screen accepts email or phone and explains that instructions will be sent when the contact is linked to an eligible account. The user-facing response must remain generic to prevent account enumeration.

The reset screen asks for a new password and confirmation. The backend must validate the short-lived recovery challenge, password policy, and one-time use before changing credentials.

### 4.7 Staff invitation acceptance

Route:
- `/invite/:token`

The invitation screen presents institution, branch, and requested role before acceptance. The invitee must verify ownership of the invited contact channel. The screen explicitly states that the invitation is temporary and single-use.

The role and scope displayed are informational until validated by the backend. An invitation token alone must not grant access.

### 4.8 Staff account security setup

This screen follows successful invitation validation and contact ownership verification. It captures the display name and password confirmation and explains that MFA enrollment may be required by institutional security policy before first sign-in.

The invitation's granted membership scope remains limited to the verified organization/branch and role. No employee self-registration route is introduced.

### 4.9 Student registration status

Route:
- `/register/student/status`

The screen shows:
- A pending status badge.
- A request reference placeholder.
- Phone verification completion.
- Institution review in progress.
- Approval decision pending.
- A message not to submit duplicate requests while review is active.

The request reference rendered in the design is example content, not a real request ID.

## 5. Component and design-system reuse

The screens reuse the HUD-03.5 local Figma component sets:
- `Input` for labeled fields, placeholders, and helper/error text.
- `Button/Primary` and `Button/Ghost` for main and supporting actions.
- `Alert` for security and process explanations.
- `Badge` for the pending registration state.

The screens use HUD-03.4 semantic colors, typography, spacing, and radius foundations. Arabic copy uses Noto Sans Arabic styles; Latin labels use Inter styles.

The library is local to the Figma file. This work does not publish it as a shared team library or create React components.

## 6. Security and privacy constraints represented in the screens

1. Email or phone can be used for sign-in.
2. Authentication failure copy must not disclose account existence.
3. Contact verification challenges are short-lived and rate-limited.
4. MFA is completed when required by the account policy.
5. Recovery responses are generic and must not enumerate accounts.
6. Password reset requires a valid, unexpired, one-time recovery challenge.
7. Staff registration is invitation-only.
8. Invitation tokens are one-time, expiring, revocable, and validated server-side.
9. Invitation role and branch scope are checked by the backend.
10. Existing user-account ownership is verified before linking a student or staff record.
11. Student self-registration remains pending until authorized review.
12. Passwords and verification codes are never logged or displayed in plaintext after submission.

## 7. Visual review and validation evidence

| Check | Result |
|---|---|
| Sign-in Desktop and Mobile | Rendered and visually reviewed |
| Student registration Desktop | Rendered and visually reviewed |
| Student registration Mobile | Rendered, corrected, and re-reviewed |
| Contact verification | Rendered and visually reviewed |
| MFA verification | Rendered and visually reviewed |
| Password recovery request | Rendered and visually reviewed |
| Reset password | Rendered and visually reviewed |
| Staff invitation acceptance | Rendered, placeholder text corrected, and re-reviewed |
| Staff account setup | Rendered and visually reviewed |
| Student registration status | Rendered and visually reviewed |
| RTL Arabic layout | Reviewed on the listed screens |
| Figma component reuse | Existing Input, Button, Badge, and Alert instances used |

The Mobile student-registration screen initially had text-contrast and introductory-text wrapping defects. These were repaired: the brand text now uses the semantic inverse text token, the introduction has sufficient height, and the mobile content canvas was extended to avoid overlap. The staff invitation contact placeholder was shortened so it remains within its input field.

The screens are static visual designs. No prototype wiring, API calls, form submission logic, authentication service, OTP delivery, or browser tests were executed.

## 8. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-AUTH-01 | Desktop and Mobile sign-in are designed | AUTH-01, AUTH-02 |
| HUD-AUTH-02 | Sign-in offers email or phone and password | AUTH-01, AUTH-02 |
| HUD-AUTH-03 | Student registration contains both accepted routes | AUTH-03 |
| HUD-AUTH-04 | Student self-registration has a mobile layout | AUTH-09 |
| HUD-AUTH-05 | Contact verification is represented | AUTH-08 |
| HUD-AUTH-06 | MFA authenticator challenge is represented | AUTH-04 |
| HUD-AUTH-07 | Password recovery avoids account-existence disclosure | AUTH-05 |
| HUD-AUTH-08 | Password reset and confirmation are represented | AUTH-10 |
| HUD-AUTH-09 | Staff invitation scope and contact verification are represented | AUTH-06 |
| HUD-AUTH-10 | Staff account security setup is represented | AUTH-11 |
| HUD-AUTH-11 | Student pending-review state is represented | AUTH-07 |
| HUD-AUTH-12 | Screens reuse approved HUD-03.5 components | Component-instance review |
| HUD-AUTH-13 | Screen frames were structurally and visually reviewed | Figma frame inventory and screenshots |
| HUD-AUTH-14 | Static design is not misrepresented as implemented behavior | This specification |

## 9. Completion status and boundaries

HUD-03.6 — Authentication and Registration Screens is complete and accepted as a Figma screen-design baseline.

The Figma file contains 11 screen frames and the authentication/registration visual states listed above. This does not mean the screens are wired to the backend, the forms are interactive, or account/security workflows are implemented.

The next design work can proceed to the remaining role workspace screens. Engineering implementation remains in its separate frontend/backend phases, with API contracts, server-side authorization, security controls, and automated tests required before production use.
