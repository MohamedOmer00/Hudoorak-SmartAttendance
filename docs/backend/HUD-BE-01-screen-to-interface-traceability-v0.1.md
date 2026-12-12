# HUD-BE-01 — Screen-to-Interface Traceability Matrix

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Purpose | Attendance and academic operations platform for multiple educational institutions; the first pilot is the Human Development College, Omdurman Islamic University, Al-Arda campus |
| Phase | Backend Specification — Phase 1: Traceability |
| Version | 0.1 |
| Status | DRAFT — submitted for product/engineering review |
| Date | 2026-12-12 |
| Requirements baseline | HUD-SRS-001 v1.0 / Hudoorak_HUD01_Requirements_Baseline_v1.00.xlsx |
| Screen baseline | HUD-03.2 v2.0 and HUD-03.6 through HUD-03.22 |
| Backend architecture | Modular Monolith; Python + FastAPI |
| Repository | https://github.com/MohamedOmer00/Hudoorak-SmartAttendance |

## 1. Purpose and boundary

This matrix links the visible user actions in the accepted screen baseline to a logical backend interface and the existing approved business rule(s).

The matrix deliberately uses stable logical interface IDs (IF-...). HTTP method, URL path, request/response schema, status codes, paging envelope, idempotency header, versioning rules, and state-machine payloads are not defined in Phase 1. Those belong to Phase 2 and must not be inferred from UI route names.

REQ-IDs are traceability IDs for this backend workstream. They do not replace, rename, or renumber the canonical HUD-FR-* requirements in the approved SRS v1.0. A REQ may trace to several HUD-FR requirements and one logical interface may serve more than one screen.

## 2. Source and traceability rules

1. HUD-SRS-001 v1.0 and the 259-row Master Register are the canonical requirement baseline. Existing HUD-FR IDs remain unchanged.
2. HUD-03 screen routes and Figma frames identify the user journey and visible action; they do not authorize a backend request.
3. The backend is authoritative for authentication, active membership, permission, tenant/branch scope, data validation, and state transitions.
4. A hidden button or a route guard is not an authorization control.
5. A design screen that displays sample data does not imply a real API, database record, or completed operation.
6. A UI action that cannot yet be tied to an approved permission key, data model, or operational policy remains linked to an open question. No permission key, table, state, or HTTP contract is silently invented.
7. [ASSUMPTION] IF-IDs identify logical use cases/operations for traceability only. They are not proposed HTTP paths, methods, or production endpoints.

## 3. Phase 1 traceability matrix

### 3.1 Authentication, identity, onboarding, and personal security

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-001 | Sign in — /auth/sign-in | Submit email or phone and password | IF-AUTH-001 AuthenticateAccount | A single global User identity; generic failure must not disclose account existence; authentication policy and rate limits remain security-controlled. HUD-FR-AUTH-001, HUD-FR-AUTH-002, HUD-FR-AUTH-003, HUD-FR-AUTH-006, HUD-FR-AUTH-013; HUD-FR-SEC-003..010 |
| REQ-002 | MFA — /auth/mfa | Verify the configured second factor or recovery code | IF-AUTH-002 VerifySecondFactor | Do not establish the protected session until required MFA is satisfied. Exact enforcement by role/category and recovery rules remain open. HUD-FR-AUTH-007, HUD-FR-AUTH-008, HUD-FR-AUTH-012; HUD-FR-SEC-006, HUD-FR-SEC-007, HUD-FR-SEC-010 |
| REQ-003 | Membership context / app entry | Load eligible memberships and select/switch active institution/branch context | IF-AUTH-003 ResolveActiveMembership | A User may have multiple memberships; only active, verified and authorized context may be selected. Server validates membership and scope on every protected request. HUD-FR-AUTH-002; HUD-FR-TEN-007 |
| REQ-004 | Forgot password — /auth/forgot-password | Request account-recovery instructions | IF-AUTH-004 RequestAccountRecovery | Response must not reveal whether the account exists. Verification channel and token lifecycle are not fully specified. HUD-FR-AUTH-005, 006 |
| REQ-005 | Reset password — /auth/reset-password | Complete a password reset using a verified recovery flow | IF-AUTH-005 CompleteAccountRecovery | Recovery must verify the claimant and prevent reuse/replay; token format, expiry, storage, and confirmation rules are open. HUD-FR-AUTH-005, 012 |
| REQ-006 | Contact verification — /auth/verify-contact | Verify email or phone ownership | IF-AUTH-006 VerifyContactChannel | Student phone is required and verified; student email may be absent; staff/admin email and phone are required and verified. OTP provider, expiry, retries and limits are open. HUD-FR-AUTH-004 |
| REQ-007 | Preloaded student registration — /register/student | Find eligible admission record and link it to a verified unified account | IF-IDENTITY-001 ResolveAdmissionAndLinkStudent | Do not create duplicate User records to bypass ambiguous identity; ownership must be verified before linking. HUD-FR-USER-001, 004; HUD-FR-TEN-008, 009, 010 |
| REQ-008 | Student self-registration — /register/student | Submit a student registration request | IF-IDENTITY-002 SubmitStudentRegistration | Request stays pending until authorized institution review; phone verification is required; existing account ownership is verified before linking. HUD-FR-USER-002, 004 |
| REQ-009 | Registration review | Approve/reject a pending student registration request | IF-IDENTITY-003 ReviewStudentRegistration | Only authorized institution staff may review; approval resolves identity before membership activation; rejection must retain a safe reason and audit. HUD-FR-USER-002, 004; HUD-FR-AUD-002 | 
| REQ-010 | Staff invitation — /institution/users/invitations/new | Create an invitation with role and institution/branch scope | IF-IDENTITY-004 CreateStaffInvitation | Staff onboarding is invitation-only; inviter cannot grant a role/scope beyond their own authority. Invitation expiry, resend and token format remain open. HUD-FR-USER-003; HUD-FR-SEC-006; HUD-FR-AUD-003 |
| REQ-011 | Invitation acceptance — /invite/:token | Validate and accept an invitation | IF-IDENTITY-005 AcceptStaffInvitation | Token must be valid, unexpired, not revoked and not previously consumed; invitee proves contact ownership; backend revalidates role and scope. HUD-FR-USER-003; HUD-FR-AUTH-004, 013 |
| REQ-012 | Unified profile — /app/profile | Read current account profile and active membership summary | IF-USER-001 ReadUserProfile | Account identity is separate from memberships and Student record; show only current user's permitted data. HUD-FR-AUTH-001, 002; HUD-FR-USER-004 |
| REQ-013 | Unified profile — /app/profile | Update permitted profile/contact fields | IF-USER-002 UpdateUserProfile | Contact changes require verification of the new contact; account updates must not silently alter academic identity or merge accounts. HUD-FR-AUTH-004; HUD-FR-USER-004, 005; HUD-FR-AUD-002 |
| REQ-014 | Active sessions — /app/security/sessions | List current user's active sessions/devices | IF-AUTH-007 ListActiveSessions | Only the authenticated account owner may inspect its sessions; session fields and disclosure are security-classified. Exact TTL/idle rules remain open. HUD-FR-AUTH-010, 013 |
| REQ-015 | Active sessions — /app/security/sessions | Revoke one session or all other sessions | IF-AUTH-008 RevokeSessions | Revocation takes effect according to a centrally approved session policy; exact propagation/cache invalidation is open. HUD-FR-AUTH-011, 013; HUD-FR-AUD-001 |
| REQ-016 | Account security — /app/security | Change password or manage configured MFA/recovery methods | IF-AUTH-009 ManageAccountSecurity | Sensitive changes require the approved re-authentication/MFA policy; details are not decided by the UI. HUD-FR-AUTH-007, 008, 012, 013 |

### 3.2 Platform, institution, branch, membership, and authorization administration

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-017 | Platform organization directory — /platform/organizations | List/search institutions and open institution details | IF-ORG-001 ListOrganizations | Platform-scoped operation; platform administration does not imply automatic access to academic, attendance, or biometric records. HUD-FR-ORG-001, 002; HUD-FR-SEC-026 |
| REQ-018 | Create/edit institution — /platform/organizations/new, /platform/organizations/:organizationId | Create or update institution profile/status | IF-ORG-002 ManageOrganization | Institution identity is independently scoped; deactivation preserves history; mutation requires explicit authority and audit. HUD-FR-ORG-001, 002, 005; HUD-FR-AUD-002 |
| REQ-019 | Branch management — /institution/branches | List/search branches in active institution | IF-ORG-003 ListBranches | Branch results are restricted to the active institution; client-supplied organization IDs are untrusted; database queries must enforce the same tenant isolation as the API. HUD-FR-ORG-003; HUD-FR-TEN-001, HUD-FR-TEN-002, HUD-FR-TEN-003, HUD-FR-TEN-006 |
| REQ-020 | Branch create/detail — /institution/branches/new, /institution/branches/:branchId | Create/update/deactivate a branch | IF-ORG-004 ManageBranch | A branch belongs to one institution; deactivation preserves historical records; branch scope cannot escape the institution. HUD-FR-ORG-003, 005, 006; HUD-FR-TEN-001, 006 |
| REQ-021 | Users and memberships — /institution/users and membership detail | List users and inspect a selected membership/scope | IF-MEM-001 ListAndReadMemberships | User, Membership, Role and Student remain separate; access is bounded by the active institution/branch. HUD-FR-AUTH-001, 002; HUD-FR-TEN-007; HUD-FR-LIFE-002 |
| REQ-022 | Role catalogue — /institution/access-control/roles | Read available institutional role templates | IF-RBAC-001 ListRoleTemplates | Role labels do not themselves imply permission grants; formal role and permission catalogue still needs approval. HUD-FR-SEC-006; HUD-FR-AUD-003 |
| REQ-023 | Permission matrix — /institution/access-control/matrix | Review the role-to-permission matrix | IF-RBAC-002 ReadPermissionMatrix | Current matrix is a Draft design artefact only; it must not be used as an authoritative authorization policy until the permission catalogue is approved. HUD-FR-SEC-006; HUD-FR-AUD-003 |
| REQ-024 | Membership access assignment — /institution/users/:userId/memberships/:membershipId/permissions | Assign an approved role/scope to an existing membership | IF-RBAC-003 AssignMembershipRole | Caller cannot grant permissions beyond their own authority; scope and effective permissions are server-derived; elevated role approvals remain open. HUD-FR-SEC-006, 026; HUD-FR-AUD-003 |
| REQ-025 | Permission delegation — /institution/access-control/delegations | Request, review, approve, list or revoke a scoped delegation | IF-RBAC-004 ManagePermissionDelegation | Delegation cannot exceed grantor permission/scope, does not create a new role, and revocation must be audited. Delegable keys, expiry, approval and deny semantics remain open. HUD-FR-SEC-006; HUD-FR-AUD-003 |

### 3.3 Academic structure, courses, rooms, and schedules

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-026 | Academic structure — /institution/academic | Read/create/update academic years, terms, faculties, departments, specializations, levels, groups | IF-ACA-001 ManageAcademicStructure | Every entity belongs to the active institution/branch scope as specified by the approved model; preserve student academic history. HUD-FR-ACA-001, 002, 003, 006, 007; HUD-FR-TEN-001 |
| REQ-027 | Courses and subjects — /institution/courses | Manage subjects and assignments to departments/doctors | IF-ACA-002 ManageCoursesAndAssignments | Validate relationships and instructor assignment within the active institution; do not infer a separate global employee identity from a course assignment. HUD-FR-ACA-004, 005 |
| REQ-028 | Room directory/details — /institution/rooms, /institution/rooms/:roomId | Search/list rooms, view details and derived availability | IF-ROOM-001 ListAndReadRooms | Room belongs to one institution and one branch; availability is derived from schedule reservations and operational status, not independently asserted by the client. HUD-FR-ACA-008, 009, 010 |
| REQ-029 | Room create/edit — /institution/rooms/new, /institution/rooms/:roomId/edit | Create/update/deactivate room and facilities | IF-ROOM-002 ManageRoom | Capacity must be positive; uniqueness baseline is branch-wide; branch ownership is validated; status/history changes must not delete historical schedules. Capacity exceptions, equipment catalogue and maintenance approval remain open. HUD-FR-ACA-008, 009, 010; HUD-FR-AUD-002 |
| REQ-030 | Timetable planner — /institution/schedules | Read scheduled sessions and timetable filters | IF-LECT-001 ListSchedules | Results respect institution/branch scope, date range and caller's permissions. HUD-FR-LECT-001, 003; HUD-FR-SRCH-003, 006, 007 |
| REQ-031 | Timetable planner — /institution/schedules | Create, reschedule, change room/doctor, or cancel a session | IF-LECT-002 ManageScheduleSession | Validate room/doctor/group conflicts, room capacity and status; cancellation stores reason/actor/time and must not create absence. HUD-FR-LECT-001..005; HUD-FR-ACA-009, 010; HUD-FR-AUD-002 |
| REQ-032 | Doctor schedule — /doctor/my-schedule | Read lectures assigned to the current doctor | IF-LECT-003 ListAssignedDoctorSchedule | Only assigned/authorized lecture scope is returned; doctor cannot access another doctor's roster by changing a URL identifier. HUD-FR-LECT-001; HUD-FR-SEC-006; HUD-FR-TEN-002 |

### 3.4 Gate attendance, lecture attendance, exceptions, and manual verification

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-033 | Gate monitoring — /supervisor/gate | Read current gate summary and unresolved entry/exit exceptions | IF-ATT-001 ReadGateOperationalSummary | Occupancy derives from confirmed gate event state; missing exit remains unresolved and no assumed timestamp is generated. HUD-FR-ATT-003, 004, 008, 009, 042 |
| REQ-034 | Gate event history — /supervisor/gate/events | Search/filter historical gate events | IF-ATT-002 ListGateEvents | Filter by date, branch, attendance point, event type, device and state within caller scope; event time is distinct from server receive time. HUD-FR-ATT-003, 033, 034; HUD-FR-SRCH-004, 006, 007 |
| REQ-035 | Approved device / gate event processing | Submit an institution entry/exit event from an approved attendance device | IF-ATT-003 RecordGateEvent | Only approved device and compatible point/operation may submit; multiple daily cycles are allowed; exit requires an open entry; duplicates and invalid sequences are rejected or escalated. HUD-FR-ATT-003..009, 046; HUD-FR-DEV-001, 007, 008, 012, 013 |
| REQ-036 | Manual verification — /supervisor/manual-verification | Look up a student and validate card/student-number evidence/current gate state before action | IF-ATT-004 VerifyManualAttendanceCandidate | This is a verification/preview operation, not a committed attendance event; it must not expose records outside supervisor scope. HUD-FR-FACE-019; HUD-FR-ATT-025, 028, 043; HUD-FR-SEC-006 |
| REQ-037 | Manual verification — /supervisor/manual-verification | Commit a permitted institution entry/exit manually with reason | IF-ATT-005 RecordManualGateEvent | Requires explicit backend permission, approved identity evidence, reason, actor, timestamp, correct gate state transition and audit record. HUD-FR-ATT-025..028, 043; HUD-FR-FACE-019; HUD-FR-AUD-004 |
| REQ-038 | Doctor lecture attendance — /doctor/lectures/:lectureId/attendance | Read assigned lecture context, roster and attendance states | IF-ATT-006 ReadLectureAttendance | Only assigned/authorized doctor scope; the final absence state waits for lecture end/closure and relevant pending sync review. HUD-FR-ATT-001, 002, 017..020, 041 |
| REQ-039 | Approved camera/device lecture point | Submit/process a lecture attendance event | IF-ATT-007 RecordLectureAttendance | No lecture checkout; first valid event is retained; duplicate events are blocked at DB and synchronization boundaries; the 30-minute boundary is inclusive for Present, later is Late. HUD-FR-ATT-002, HUD-FR-ATT-010, HUD-FR-ATT-011, HUD-FR-ATT-012, HUD-FR-ATT-013, HUD-FR-ATT-014, HUD-FR-ATT-015, HUD-FR-ATT-016, HUD-FR-ATT-029, HUD-FR-ATT-030, HUD-FR-ATT-031, HUD-FR-ATT-032, HUD-FR-ATT-033, HUD-FR-ATT-034, HUD-FR-ATT-035, HUD-FR-ATT-036, HUD-FR-ATT-046 |
| REQ-040 | Doctor lecture attendance — /doctor/lectures/:lectureId/close | Confirm lecture completion | IF-ATT-008 CloseLecture | Closure finalizes lecture workflow only after required checks; it does not create a student checkout event; cancelled lectures must not create absences. HUD-FR-ATT-018, 019, 038; HUD-FR-LECT-004, 005 |
| REQ-041 | Student attendance — /student/attendance | Read the authenticated student's own gate and lecture attendance history | IF-ATT-009 ReadOwnAttendance | Student sees only their own records; daily institution gate events and per-lecture records are separate; missing exit is shown without a fabricated time. HUD-FR-ATT-001, 002, 008, 041 |
| REQ-042 | Supervisor exceptions — /supervisor/exceptions | List missing exit, invalid sequence, duplicate, timing and synchronization exceptions | IF-ATT-010 ListAttendanceExceptions | Cases needing human review remain unfinalized until handled by an authorized person; exact exception-state catalogue remains open where not accepted. HUD-FR-ATT-007, 020, 035..037, 042, 043 |
| REQ-043 | Supervisor exceptions / attendance correction | Resolve exception or correct/cancel a record | IF-ATT-011 ResolveAttendanceException | Requires permission, reason, old/new values, actor/time, preservation of original evidence and audit trail; student cannot alter own attendance. HUD-FR-ATT-024..028, 037, 043, 047; HUD-FR-AUD-004 |

### 3.5 Devices, cameras, and synchronization

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-044 | Device registry — /institution/devices; registration — /branch/devices/register | List devices and submit a device-registration request | IF-DEV-001 ListAndRequestDeviceRegistration | Each device has a unique identity and institution/branch/location/point association; unapproved devices cannot record or sync attendance. HUD-FR-DEV-001..007 |
| REQ-045 | Device registry — /institution/devices | Approve, suspend or revoke an attendance device | IF-DEV-002 ManageDeviceApproval | Approval/revocation is an authorized audited action; device authentication and offline credential validity are not decided by screen design. HUD-FR-DEV-007..011; HUD-FR-AUD-006 |
| REQ-046 | Camera management — /branch/cameras | Read and update camera-to-device/attendance-point associations | IF-DEV-003 ManageCameraConfiguration | Support built-in/USB and multiple cameras; a camera may serve only an approved point and compatible event types. HUD-FR-DEV-003..006, 012, 013 |
| REQ-047 | Synchronization monitoring — /supervisor/synchronization | Read sync status, pending event counts and conflicts | IF-SYNC-001 ReadSynchronizationStatus | Sync state is separate from attendance state; no absence finalization while relevant events remain pending. HUD-FR-OFF-006, 007; HUD-FR-SYNC-006, 007 |
| REQ-048 | Trusted device sync client | Submit a batch of offline events for idempotent server processing | IF-SYNC-002 IngestSynchronizationBatch | Preserve unique event ID, event time, receive time, device/source and local sequence; same ID/same payload returns prior result, same ID/different payload is conflict; no loss or duplicates on retry. HUD-FR-OFF-001..005; HUD-FR-SYNC-001..005 |
| REQ-049 | Synchronization monitoring / exceptions | Review and resolve conflicting or suspicious sync events | IF-SYNC-003 ResolveSynchronizationConflict | Apply only an approved conflict policy; clock drift limit remains deferred; conflict decision and outcome are auditable. HUD-FR-SYNC-005..008; HUD-FR-ATT-021, 035..037 |

### 3.6 Biometric consent, enrollment, and withdrawal

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-050 | Biometric settings/notice — /student/biometric-consent, /notice | Read notice version, current consent and enrollment status | IF-BIO-001 ReadBiometricConsentState | Face is optional and separate from login/account creation; show the notice and rights before asking for consent. HUD-FR-FACE-001, 014; HUD-FR-PRV-001 |
| REQ-051 | Consent disclosure — /student/biometric-consent/notice | Explicitly grant consent for the stated purpose/version | IF-BIO-002 GrantBiometricConsent | Consent starts unchecked in UI; capture/processing must not start before affirmative recorded consent. Decline leaves manual attendance available. HUD-FR-FACE-001, 002, 014, 015; HUD-FR-PRV-001 |
| REQ-052 | Face preparation/capture — /student/biometric-consent/enroll/capture | Submit an authorized capture sample for quality/liveness evaluation | IF-BIO-003 EvaluateFaceCapture | Camera permission, quality and liveness are distinct; failed/inconclusive checks do not enroll a template; no production threshold is assumed. HUD-FR-FACE-003..006, 011, 017, 018 |
| REQ-053 | Face enrollment result — /student/biometric-consent/enroll/result | Commit/store protected template after successful checks and retrieve authoritative enrollment result | IF-BIO-004 CompleteFaceEnrollment | Store a protected embedding associated with active consent; temporary raw capture is deleted after embedding operation; success shown only after service confirmation. HUD-FR-FACE-007..011, 014 |
| REQ-054 | Consent settings/withdrawal — /student/biometric-consent/withdraw/confirm | Withdraw consent and immediately disable face verification/start template invalidation/deletion | IF-BIO-005 WithdrawBiometricConsent | Stop biometric use immediately; retain consent/action audit evidence without retaining the deleted embedding; account and attendance history remain. HUD-FR-FACE-012..015; HUD-FR-AUD-005 |
| REQ-055 | Withdrawal status — /student/biometric-consent/withdraw/status | Read pending/confirmed/unconfirmed deletion status and reconcile outcome | IF-BIO-006 ReadBiometricDeletionStatus | Never display deletion success before service confirmation; a pending or failed deletion does not re-enable face matching. Backup/replica deletion proof remains open. HUD-FR-FACE-012..015; HUD-FR-PRV-004; DEC-003 |

### 3.7 Reports, audit, events, notifications, and announcements

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-056 | Attendance analytics — /institution/reports/attendance | Query scoped attendance summaries and trends | IF-REP-001 ReadAttendanceAnalytics | Metrics must derive from eligible source records; attendance percentage formula is deferred and must not be inferred from mock charts. HUD-FR-REP-001, 003, 004; HUD-FR-KPI-001..009; DEC-008 |
| REQ-057 | Report preview — /institution/reports/attendance/preview | Query filtered detail preview and totals | IF-REP-002 PreviewAttendanceReport | Backend revalidates date range, category, branch and field disclosure; report totals reconcile to source records and current scope. HUD-FR-REP-001..004, 006; HUD-FR-SRCH-004, 006 |
| REQ-058 | Export center — /institution/reports/exports | Create PDF/Excel export job | IF-REP-003 CreateExportJob | Create an auditable job; do not return unrestricted permanent file URLs; enforce scope and retention policy. HUD-FR-REP-005..007; HUD-FR-TEN-005; HUD-FR-PRV-005 |
| REQ-059 | Export center — /institution/reports/exports | Read job status and download while authorized/valid | IF-REP-004 ReadExportJobAndDownload | States include processing/completed/expired/failed; download link is temporary and permission-scoped; link expiry and file retention values remain open. HUD-FR-REP-005..007; HUD-FR-SEC-017, 018 |
| REQ-060 | Institution audit — /institution/audit | List scoped audit events | IF-AUD-001 ListAuditEvents | Audit event query is permission-limited and tenant-scoped; audit records cannot be edited/deleted by ordinary users. HUD-FR-AUD-001..006; HUD-FR-ACT-001..003 |
| REQ-061 | Audit event detail — /institution/audit/:eventId | Read a selected audit event and allowed before/after/actor metadata | IF-AUD-002 ReadAuditEvent | Do not expose passwords, session secrets, raw face images, embeddings, or unrelated personal data. HUD-FR-AUD-001..006; HUD-FR-SEC-010, 019; HUD-FR-PRV-005 |
| REQ-062 | Platform security events — /platform/audit | List/filter platform security events | IF-AUD-003 ListSecurityEvents | Platform security visibility is not automatic access to institution attendance or biometric payloads; event disclosure must remain scoped and minimized. HUD-FR-SEC-019, 020, 026; HUD-FR-AUD-006 |
| REQ-063 | Notification center — /student/notifications | List notifications and mark permitted items read | IF-NOT-001 ListAndAcknowledgeNotifications | Deliver only to intended audience; prevent duplicate notification records; delivery outcome is separate from attendance outcome. HUD-FR-NOT-001, 004..007, 009, 010 |
| REQ-064 | Account/institution preferences | Read/update notification preferences | IF-NOT-002 ManageNotificationPreferences | Honor user preferences while retaining mandatory security notices; channel/provider and retries are open. HUD-FR-NOT-002, 003, 008 |
| REQ-065 | Announcement management/composer | Create, target, publish, update or deactivate an announcement | IF-ANN-001 ManageAnnouncement | Only authorized publishers; audience may be institution/branch/department/group/lecture; start/end and history are retained. HUD-FR-ANN-001..005; HUD-FR-AUD-002 |

### 3.8 Student excuses, support, language, and settings

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-066 | Student requests/excuses — /student/requests, /student/excuses | Read the authenticated student's own requests and current statuses | IF-EXC-001 ListOwnExcuses | Student may access only own requests/records; submission does not equal approval. HUD-FR-ATT-022..024; HUD-FR-SEC-006 |
| REQ-067 | Submit excuse — /student/excuses/new | Submit an excuse linked to an eligible attendance/lecture record and optional supporting file | IF-EXC-002 SubmitAttendanceExcuse | Validate ownership and eligible attendance state; file type/size/scanning/storage restrictions apply; original attendance status remains preserved. HUD-FR-ATT-022, 024; HUD-FR-SEC-014..018 |
| REQ-068 | Excuse review queue — /institution/attendance/excuses | List and inspect pending excuses in reviewer scope | IF-EXC-003 ListExcuseReviewQueue | Only explicitly authorized reviewers may see the queue and supporting evidence. HUD-FR-ATT-023, 043; HUD-FR-SEC-006 |
| REQ-069 | Excuse review detail — reviewer action | Approve/reject with reason and record the adjudication | IF-EXC-004 DecideAttendanceExcuse | Approval is separate from submission; any resulting attendance correction uses the authorized correction path and preserves original state/audit history. HUD-FR-ATT-023..027; HUD-FR-AUD-004 |
| REQ-070 | Help center — /app/help | Search/read approved help articles | IF-SUP-001 SearchHelpContent | Return only published help content; search behavior and localization follow approved content rules. No dedicated content catalogue/API contract is currently documented. |
| REQ-071 | New support request — /app/help/new | Create a support ticket with category/priority/description and optional approved attachment | IF-SUP-002 CreateSupportTicket | Ticket owner is the authenticated user; attachments use approved file controls; secrets and biometric samples must not be requested or attached. HUD-FR-SUP-001, 002, 005; HUD-FR-SEC-014..018 |
| REQ-072 | Ticket detail — /app/help/tickets/:ticketId | Read own ticket and authorized conversation; add a reply | IF-SUP-003 ReadAndReplyToOwnTicket | Users see only their own tickets; each reply/action is attributed and scoped. HUD-FR-SUP-003, 004, 005 |
| REQ-073 | Support queue/detail — /platform/support | List, assign, update status and reply to support tickets | IF-SUP-004 ManageSupportQueue | Requires an explicit support grant and purpose-limited scope; support access does not imply access to attendance/biometric data. HUD-FR-SUP-003..005; HUD-FR-SEC-026 |
| REQ-074 | Language preferences — /app/settings/language | Read and update current user's language/direction preference | IF-SET-001 ManageLanguagePreference | Arabic/English and RTL/LTR must be supported; mixed-direction fields need explicit rendering behavior. HUD-FR-SET-001 |
| REQ-075 | Institution settings — /institution/settings | Read/update institution profile and permitted settings | IF-SET-002 ManageInstitutionSettings | Configuration precedence is Platform → Institution → Branch → Lecture; higher-scope constraints cannot be weakened by lower scope. HUD-FR-ORG-002, 006; HUD-FR-SET-001, 003 |
| REQ-076 | Attendance/privacy policies — /institution/settings/policies | Read approved attendance/privacy rules; update only those explicitly editable by authority | IF-SET-003 ManageInstitutionPolicies | 30-minute inclusive grace period and no lecture checkout are fixed accepted rules; retention duration is unapproved and must not be exposed as editable numeric setting. HUD-FR-ATT-013..019, 038; HUD-FR-FACE-001, 012..014; HUD-FR-PRV-001, 004; HUD-FR-SET-003 |
| REQ-077 | Branch settings — /branch/settings | Read/update permitted branch-local settings | IF-SET-004 ManageBranchSettings | Branch can override only settings allowed by higher-scope policy; exact override catalogue and per-setting permissions remain open. HUD-FR-ORG-006; HUD-FR-SET-002, 003 |

### 3.9 Platform health, deferred subscriptions, and uncovered requirements

| REQ ID | Screen / route | User action | Logical interface ID | Business rule / canonical source |
|---|---|---|---|---|
| REQ-078 | Platform system health — /platform/system-health | Read API/database/AI/synchronization/device/notification health indicators | IF-OPS-001 ReadSystemHealth | Health data must be server-derived; distinguish app liveness, DB readiness, AI capability and downstream health. Existing /api/health combines DB and AI; separate probes are not implemented yet. HUD-FR-BCP-007; HUD-FR-AUD-006 |
| REQ-079 | Platform subscriptions — /platform/subscriptions | Review/manage plans and institution subscriptions | IF-PLATFORM-001 ManageSubscriptions | Commercial subscription management is advanced/deferred outside the first MVP baseline; HUD-03.22 screen uses illustrative values only. No MVP implementation interface is authorized until scope and billing decisions are approved. |
| REQ-080 | Shared 403/404/maintenance states | Display forbidden/not-found/maintenance state | N/A — shared routing/error middleware contract | These are shared response/rendering states, not separate business actions. HTTP error envelope and safe resource-disclosure behavior are specified in Phase 2; do not expose cross-tenant resource existence. HUD-FR-TEN-002, 006; HUD-FR-SEC-010 |
| REQ-081 | No dedicated screen currently mapped | Import Excel/CSV, preview validation errors, commit valid rows and re-import corrected failures | IF-DATA-001..003 (logical only; screen GAP) | Requirements exist, but a dedicated import workflow/screen is not identified in the reviewed HUD-03 screen inventory. Do not implement a user-facing import flow until a screen and detailed import contract are accepted. HUD-FR-DATA-001..006 |
| REQ-082 | Cross-screen list search/filter controls | Search students/employees/lectures/subjects and filter records | IF-SRCH-001 SearchWithinAuthorizedResource | Search must respect Arabic/English input, authorization scope, filters and pagination; search is a capability embedded in multiple list screens rather than a separate route. HUD-FR-SRCH-001..009 |

## 4. Traceability coverage review

### 4.1 Screen actions

- Every documented business action in the included screen journeys has a logical IF-ID in the matrix.
- Shared navigation, loading states, empty states, 401/403/404/409/422/429/5xx and maintenance presentation are cross-cutting response/UI behavior, not separate business endpoints. Their common response model is deferred to Phase 2.
- The student-registration reviewer decision is an action required by the SRS; the reviewed screen inventory does not identify a dedicated institution reviewer screen. REQ-009 is therefore a UI gap rather than permission to infer a screen.
- The Excel/CSV import functions exist in the requirements but have no dedicated screen in the reviewed HUD-03 inventory; REQ-081 is marked SCREEN GAP.
- Subscription management exists as a HUD-03.22 design reference but remains advanced/deferred outside the pilot MVP; REQ-079 is not approved for MVP implementation.
- Help content search/read has a logical interface mapping, but no content-management source/schema or published-content contract was found.

### 4.2 Canonical requirement ID preservation

The matrix preserves the HUD-FR-* IDs from the approved Master Register. The Master Register states 259 requirements and 0 implemented/tested evidence in the workbook; its current test links are semantic and the test cases remain unexecuted. The REQ IDs above are supplemental workstream identifiers only.

### 4.3 Interface-to-test coverage at this phase

Phase 1 assigns logical interface IDs but does not define test cases or endpoint schemas. The mapping of each IF-ID to contract/unit/integration tests is a mandatory output of Phase 3. No interface is considered implemented or tested merely because a screen exists.

## 5. Initial security/deferred-decision-to-interface map

This is an impact map, not a security decision. The items below remain unresolved or need implementation-level detail. The interface IDs are references to the matrix above.

| Security / decision ID | Deferred subject; not resolved here | Affected logical interfaces | Required hook to preserve in Phase 2 |
|---|---|---|---|
| SEC-TBD-01 / DEC-006 | Session lifetime, idle timeout, renewal, cookie/session revocation and MFA enforcement details | IF-AUTH-001..009; IF-USER-001, 002; all authenticated interfaces | Identity/session context; x-authn-policy: TBD; no invented TTL |
| SEC-TBD-02 | Approved permission catalogue, role mapping, scope inheritance/deny, delegation and elevated-role approval | IF-RBAC-001..004 and every institution/branch/lecture protected interface | x-authz: TBD; active membership/scope context; effective-permission evaluator hook |
| SEC-TBD-03 | Tenant isolation enforcement details across repositories, queries, exports and files | All IF-ORG, IF-MEM, IF-ACA, IF-ROOM, IF-LECT, IF-ATT, IF-DEV, IF-SYNC, IF-REP, IF-SUP, IF-SET | Tenant context hook; server-derived organization/branch scope; do not trust caller-supplied IDs |
| SEC-TBD-04 / DEC-002 | Offline device credential lifecycle and maximum validity/revocation behavior | IF-DEV-001..003; IF-ATT-003, 007; IF-SYNC-002, 003 | Device authentication context; credential status/expiry hook: TBD |
| SEC-TBD-05 / DEC-003 | Evidence of biometric template deletion from backups/replicas and recovery sets | IF-BIO-005, 006; backup/recovery operations | Deletion workflow/audit correlation hook; primary/backup deletion proof remains TBD |
| SEC-TBD-06 / DEC-004 | Face quality, liveness, FAR/FRR, model acceptance and retry/lockout thresholds | IF-BIO-003, 004; IF-ATT-007 | Biometric engine policy/model-version hook; do not set production threshold here |
| SEC-TBD-07 / DEC-007 | Maximum device clock drift and handling of untrusted event timestamps | IF-ATT-003, 007; IF-SYNC-002, 003 | Clock-trust evaluation and conflict status hook: TBD |
| SEC-TBD-08 | Data classification, retention duration by category, legal/operational hold and deletion schedules | IF-BIO-001..006; IF-REP-003, 004; IF-EXC-002; IF-SUP-002..004; IF-AUD-001..003; IF-SET-002..004 | Data-classification and retention-policy reference; hold/deletion status hook |
| SEC-TBD-09 | Encryption at rest, key separation/rotation/revocation, biometric cryptographic storage and backup key lifecycle | IF-BIO-003..006; IF-EXC-002; IF-SUP-002; IF-REP-003, 004; all persistent sensitive writes | Crypto/key-provider port and data-classification label: TBD; no claim of encrypted storage in this matrix |
| SEC-TBD-10 | Audit event schema, immutability, access, append-only guarantee, and before/after retention | IF-ORG-002, 004; IF-RBAC-003, 004; IF-ATT-005, 011; IF-DEV-002; IF-BIO-002, 004, 005; IF-REP-003; IF-EXC-004; IF-SUP-002..004; IF-SET-002..004 | x-audit-event: TBD / application audit port; no sensitive payload in audit |
| SEC-TBD-11 | Rate-limit values, CSRF/CORS/session transport details, security headers and generic error disclosure | IF-AUTH-001..009; all state-changing interfaces; file/download interfaces | x-authn-policy, x-rate-limit-policy, CSRF and error-sanitization hooks: TBD |
| SEC-TBD-12 | Idempotency contract details: key scope, retention, payload hashing, replay response and conflict status | IF-ATT-003, 007; IF-SYNC-002, 003; other retriable writes | Idempotency hook: TBD; preserve event ID semantics from HUD-02.3; HTTP header/payload contract is Phase 2 |
| SEC-TBD-13 / DEC-009 | Final SLA and operational service objectives | IF-OPS-001; IF-REP-003, 004; sync and background processing | Service-health/availability instrumentation hook; SLA values remain uncontracted |
| SEC-TBD-14 / DEC-010 | Future cloud provider and later cloud deployment | IF-OPS-001 and future infrastructure-dependent services | Keep provider-neutral service boundaries; current pilot deployment is on-premises per ADR-HUD-002-003 |
| SEC-TBD-15 / DEC-011..014 | Original decision subjects/texts not available in the recovered source | Unknown until original text is recovered; do not infer affected interfaces | Keep these decision records unresolved; add affected interfaces only after the original text is restored |
| SEC-TBD-16 / DEC-005 | Exact early-departure definition | IF-ATT-003, 005, 007, 008, 009; IF-REP-001, 002 | Keep status/event representation separable; do not calculate or emit an early-departure result until the approved business definition is supplied |
| SEC-TBD-17 / DEC-008 | Student attendance-percentage formula | IF-REP-001, 002; KPI values in IF-OPS/report queries | Keep KPI calculation behind a named policy/formula hook; do not invent numerator, denominator, excused/late treatment or exclusion rules |
| SEC-TBD-18 / DEC-009 | Final service-level objectives and operational commitments | IF-OPS-001; IF-SYNC-001..003; IF-REP-003, 004 | Treat current availability/recovery targets as design targets only; expose observed health/lag separately from contractual SLA compliance |


### Resolved deployment clarification

The older SRS v1.0 summary lists DEC-001 (Cloud/On-Premises/Hybrid) as deferred. The later accepted ADR-HUD-002-003 resolves the first pilot deployment as on-premises at Al-Arda campus, with off-site encrypted backup; cloud-hosted multi-institution deployment remains a later target. Therefore DEC-001 is not an open question for the first pilot deployment shape, but future cloud topology/provider remains deferred under DEC-010. This matrix does not reopen that accepted ADR.

## 6. Missing inputs and open questions before Phase 2

The following inputs are missing, incomplete, or deliberately undecided. They do not block this traceability draft, but they block final endpoint schemas or production-readiness claims.

| Open ID | Missing input / conflict | Why it matters | Required resolution stage |
|---|---|---|---|
| OPEN-001 | Final ERD/data dictionary for User, Membership, Role, Permission, Employee, Student, academic entities, attendance events, devices, exports, tickets and audit | Cannot safely define request/response resource schemas, foreign-key rules or state transitions from the five existing ORM models alone | Before or alongside Phase 2; approve the data model first |
| OPEN-002 | Existing database models cover only Organization, Branch, Student, BiometricConsent and FaceEmbedding | Current backend schema is a prototype subset; it is not the accepted product domain model | Phase 2 interface/schema design must distinguish existing implementation from target contract |
| OPEN-003 | Formal API contract is absent: methods, paths, status codes, request/response schemas, common errors, versioning and content types | UI routes are not backend paths; route naming must not be inferred | Phase 2 |
| OPEN-004 | Common paging, sorting, filtering and pagination continuation convention | Some list/search requirements reference pagination, but response envelope and bounds are not specified | Phase 2 |
| OPEN-005 | Idempotency key format, scope, expiry, replay behavior and same-key/different-payload error contract | Needed for attendance and offline synchronization correctness | Phase 2; security/architecture review |
| OPEN-006 | Concurrency/optimistic update behavior for attendance, role assignment, exceptions, room scheduling and policy changes | Avoid overwrites and conflicting transitions; no approved ETag/version contract found | Phase 2 |
| OPEN-007 | Formal stable permission catalogue and approved role-to-permission mapping | HUD-03.18 explicitly says the matrix is Draft; API authorization cannot be safely specified per operation without the policy | Security decision approval before final API authorization rules |
| OPEN-008 | Detailed User/Membership lifecycle, membership selection and account-recovery evidence rules | UI and SRS define high-level behavior, not all failure/review states | Phase 2 |
| OPEN-009 | Student registration reviewer queue screen and workflow detail | SRS requires authorized review, but no dedicated reviewer screen is in current screen inventory | UX gap decision before implementation of review workflow |
| OPEN-010 | Excel/CSV import screens and workflow | HUD-FR-DATA-001..006 exist, but no dedicated import UI appears in the reviewed screen catalogue | UX gap decision before implementation |
| OPEN-011 | Biometric capture payload contract, liveness method, threshold, retry/lockout, model versioning and failure reconciliation | HUD-FR-FACE-018 forbids using an experimental threshold in production; DEC-004 remains open | Security/biometric design before Phase 2 finalization of IF-BIO-003/004 |
| OPEN-012 | Technical proof of template deletion across primary storage, temporary data, replicas and backups | DEC-003 remains open; deletion endpoint cannot promise a final state until the process is defined | Security/privacy decision before IF-BIO-005/006 production approval |
| OPEN-013 | Exact data classification and retention period by category, including legal/operational holds | Retention is not approved and affects tickets, reports, audit, files, exports and biometric data | Privacy/legal review before retention/deletion API states |
| OPEN-014 | Credential/session design: cookie settings, CSRF token strategy, session TTL/idle timeout, MFA coverage, rate limits, account lockout and recovery token policy | Frontend ADR specifies target HttpOnly/Secure/SameSite cookies + CSRF, but exact backend implementation is assigned to identity/security work; DEC-006 remains open | Phase 2 security contract; no production approval before closure |
| OPEN-015 | Device identity, credential provisioning/rotation/revocation and offline authorization lifetime | Device registration is designed, but secure device authentication is not specified; DEC-002 remains open | Device/security design before IF-DEV/IF-SYNC implementation |
| OPEN-016 | Device clock drift maximum and conflict precedence rules | Event-time processing is accepted, but drift bound and full tie-break/conflict policy are open; DEC-007 remains open | Attendance/synchronization design before final state transitions |
| OPEN-017 | Exact early departure definition and attendance percentage formula | DEC-005 and DEC-008 affect attendance state and KPIs; do not calculate or expose guessed values | Phase 2 business rule resolution before affected APIs |
| OPEN-018 | Audit schema, immutability enforcement, event access policy and sensitive field allowlist | Screen designs require audit, but audit data contract and write guarantees are not approved | Security/data model stage before mutation APIs |
| OPEN-019 | Notification providers, delivery guarantees, retries and channel availability | HUD-03 screens show notifications, but provider and delivery contract remain open | Phase 2 or later integration decision |
| OPEN-020 | Support content/help-article source, moderation and publication lifecycle | Help center has no source data model/content API in the retrieved baseline | Product/data decision before IF-SUP-001 |
| OPEN-021 | Subscription plans, billing, entitlements and provider | Subscription management is beyond first MVP; HUD-03.22 values are illustrative | Deferred; no MVP subscription endpoints |
| OPEN-022 | DEC-011..014 original text | The recovered requirements workbook explicitly leaves them unknown | Recover source before attaching these decisions to interface IDs |
| OPEN-023 | Explicit final schema for room status/equipment/capacity exceptions/cross-department sharing | HUD-03.19 lists these as open; they affect IF-ROOM-001/002 and scheduling validation | Phase 2 or separate domain decision |
| OPEN-024 | Upload formats, size limits, malware scanning, private storage and temporary download policy for excuses/tickets/reports | High-level requirements exist, but exact constraints and lifecycle are not specified | Phase 2 contract and file-security decision |

## 7. Interface and test readiness gate

Phase 1 exit checks:

| Check | Result | Explanation |
|---|---|---|
| Every documented business UI action mapped to a logical interface | PASS with explicit gaps | REQ-001..082 map actions; REQ-009, REQ-081 and REQ-079 have identified workflow/screen/deferred boundaries |
| Every interface has an HTTP method/path and concrete schema | NOT IN PHASE 1 | Deliberately deferred to Phase 2; no URL/method invented |
| Every interface has request/response contract tests | NOT YET | Phase 3 creates Given/When/Then and contract/unit/integration test mapping |
| Every deferred security decision linked to affected interface IDs | INITIAL MAP COMPLETE | SEC-TBD-01..15 map known decisions; DEC-011..014 remain unknown until source recovery |
| Every HUD-FR requirement has a REQ/IF mapping | PARTIAL / TO VERIFY | Screen-mapped items are linked; requirements with no screen (data import, some global admin and content workflows) are called out as gaps rather than silently marked covered |
| Production readiness | NOT APPROVED | Authentication, authorization, tenant boundary enforcement, data classification, encryption/key management, audit and biometric controls still have open implementation details |

## 8. Phase 1 deliverable and stop point

This document is the Phase 1 traceability draft only. It does not establish HTTP routes, OpenAPI schemas, database tables, production authorization, or implementation.

**Stop for review here.** Phase 2 (OpenAPI 3.1) must not begin until this traceability matrix is accepted or its rows/questions are amended. Once accepted, Phase 2 can assign the definitive HTTP method/path, request/response model, common error shape, pagination, idempotency contract and state transitions without changing the canonical HUD-FR requirement IDs.
