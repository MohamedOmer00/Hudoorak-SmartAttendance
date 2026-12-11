# HUD-03.15 — Student Requests and Attendance Excuse Review Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.15 |
| Version | 1.0 |
| Status | ACCEPTED — student requests and excuse-review screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.3 |
| Related requirements | HUD-01 — Attendance, Excuses, Manual Corrections, Audit and Least Privilege |
| Related attendance design | HUD-03.8 — Attendance, Gate and Lecture Operations Screens |
| Related audit design | HUD-03.12 — Audit, Security Events and Change Detail Screens |
| Related file privacy | HUD-02.5 — Runtime and Deployment Architecture; file-management/security tasks |

## 1. Purpose and scope

This work item designs:
- A student's request and excuse center.
- A form for submitting an absence or late-arrival excuse linked to an eligible attendance record or lecture.
- A review queue and decision panel for an institution user who has an explicit excuse-review permission.

The design preserves the approved product rules:
- Students can submit an excuse and follow its status, but cannot directly change an attendance record.
- An excuse submission is not an approval.
- Only a user with an explicit, scoped review grant may decide an excuse.
- Any approved change to the final attendance classification must use the authorized attendance correction workflow and produce an audit record.
- No new default system role is created by these screens.

These are static Figma designs. They do not persist requests, validate evidence, make decisions, or change attendance data in the running system.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Audience | Figma frame |
|---|---|---|---|---|
| REQ-01 | Student Requests and Excuses | `/student/requests` | Student | `50:857` |
| REQ-02 | Submit Attendance Excuse | `/student/excuses/new` | Student | `50:940` |
| REQ-03 | Excuse Review Queue | `/institution/attendance/excuses` | User with an explicit institution excuse-review grant | `50:1029` |

The routes are recorded in HUD-03.2 — Screen Inventory and Navigation Sitemap v1.3. The reviewer route is capability-based; its presence does not authorize every institution administrator, branch administrator, or supervisor to approve excuses.

## 3. REQ-01 — Student Requests and Excuses

### 3.1 Purpose

Give a student one place to review requests and excuses submitted under their own account and see their current processing state.

### 3.2 Filters

The screen provides quick filters for:
- All requests.
- Excuses.
- Other requests.

### 3.3 Request list

Each row shows:
- Request/excuse identifier.
- Short title or subject.
- Related course/lecture/category.
- Submission date.
- Current state.

The sample list demonstrates:
- An excuse awaiting review.
- A general attendance question that has been answered.
- An approved late-arrival excuse.
- A profile/contact-information request under processing.

The sample identifiers, names, and values are mock UI data only.

### 3.4 New request entry

The right-side actions direct the student to:
- Submit an absence excuse.
- Follow an existing request.

A visible reminder states that submitting an excuse does not automatically change attendance status. Approval requires a review by an authorized user and an auditable decision.

The student can access only their own request records. A modified request ID or URL parameter cannot expose another student's data.

## 4. REQ-02 — Submit Attendance Excuse

### 4.1 Purpose

Allow a student to submit a structured excuse associated with an eligible attendance record or lecture.

### 4.2 Form fields

The screen represents:
- Attendance record or lecture selector.
- Excuse type: absence or late arrival.
- Reason category, such as health-related, emergency, or other.
- A concise explanation and relevant date/context.
- Optional supporting document.
- Optional additional note.

The selected attendance record must belong to the authenticated student and be eligible for an excuse request under the institution's policy. The client cannot submit another student's record ID and gain access to it.

### 4.3 Optional supporting document

The form includes an optional attachment area. It communicates that supporting material should be submitted only when needed.

The attachment UI is a design placeholder, not a working uploader. The following details are intentionally not fixed by this work item and must be defined in the file-management/security policy before implementation:
- Allowed file formats.
- Maximum file size and number of files.
- Malware scanning and quarantine behavior.
- Protected storage and access rules.
- Retention/deletion schedule.
- Whether a particular excuse category requires evidence.

The attachment preview in the reviewer screen is a safe placeholder. It does not expose a real document or student image.

### 4.4 Submission behavior

The screen supports:
- Save as draft.
- Submit excuse.

After successful submission, the system must create a unique reference and show the request in the student's list. The client must not report success until the backend confirms persistence.

The request remains pending until reviewed. Submission alone must not mark attendance as excused, overwrite an original event, or create an automatic correction.

### 4.5 Important policy notice

The form states:

- The attendance record remains unchanged while the request is pending.
- A decision is made by a user with explicit review authorization.
- If the decision results in a change to final attendance classification, that change must be executed through the approved attendance correction workflow.
- The correction must record the responsible actor, reason, timestamp, and audit evidence.

This prevents the excuse form from becoming an untracked attendance-edit mechanism.

## 5. REQ-03 — Excuse Review Queue

### 5.1 Purpose

Provide an authorized institutional reviewer with a scoped list of excuse requests and a selected-request review panel.

### 5.2 Filters

The screen includes:
- Request state.
- Branch or date period.
- Student number or request identifier.

All filters are limited to the reviewer's granted institution/branch scope. A search by student number or request ID must not reveal whether an out-of-scope record exists.

### 5.3 Queue summary

Illustrative indicators show:
- New requests.
- Requests under review.
- Requests waiting for additional student information.

These values are sample UI metrics and are not real queue counts.

### 5.4 Review list

Each queue row displays:
- Excuse identifier.
- Student name and student number.
- Related lecture/course.
- Event date/time context.
- Current review state.

The selected request panel includes:
- Request reference and state.
- Student identity as permitted for the review task.
- Related lecture and date.
- A summary of the reason supplied by the student.
- Optional safe attachment-preview entry.
- Explicit reviewer-scope warning.
- Decision actions.

### 5.5 Decision actions

The selected-request panel distinguishes three actions:
- **Request information** — return the request for additional information without approving or rejecting it.
- **Approve excuse** — record an approval decision and pass any required attendance-classification change to the authorized correction workflow.
- **Reject excuse** — record a rejection decision.

Every approval or rejection requires a documented decision reason. The screen displays this requirement. The eventual backend must prevent a final decision from being committed without the required reason and reviewer permission.

The decision action must re-check that:
- The reviewer's grant is active.
- The request belongs to the reviewer's institution/branch scope.
- The request is still in a state that allows the requested action.
- The selected attendance record is the record associated with the request.
- The decision reason is present and valid.

A second reviewer or escalation requirement, where applicable, belongs to institutional policy and is not assumed by this design.

## 6. Permission model and reviewer identity

This work item intentionally avoids inventing a new global role.

The reviewer header says “authorized staff member” because permission is the controlling factor, not a job title. The final authorization model must:
- Grant a distinct permission for excuse review/decision.
- Scope the permission to the institution and permitted branches.
- Separate listing/viewing from approving, rejecting, and requesting information if the permission matrix requires different grants.
- Deny direct URL access and API actions when the grant is absent or revoked.
- Record the reviewer identity, membership, decision, reason, time, and target request in the audit record.

An institution administrator, branch administrator, supervisor, doctor, or other staff member does not receive excuse-approval rights merely from the name of their role. Only an explicit permission grant can authorize the action.

## 7. Privacy, evidence and audit invariants

1. A student can access only their own requests and submitted attachments.
2. A reviewer can view only requests within the active authorized scope.
3. Supporting documents are optional unless an approved policy explicitly requires evidence for a defined request category.
4. Do not request or store passwords, verification codes, session tokens, biometric images, face embeddings, or unrelated student data in an excuse.
5. The reviewer sees the minimum student/attendance context necessary to decide the request.
6. A rejected or approved decision must have a documented reason.
7. An approved excuse must not silently overwrite the original attendance event.
8. Any resulting attendance change must follow the authorized correction workflow and must be auditable.
9. Request status, excuse approval, and attendance classification are separate states and must not be inferred from one another.
10. File access, retention, and deletion must follow the approved file-security and privacy policy.
11. The system must not reveal whether out-of-scope students or attendance records exist.
12. Repeated submissions and retries must be controlled to avoid duplicate requests for the same event unless the policy permits a new submission after a prior decision.

## 8. Reusable component and design-system integration

The three screens reuse Hudoorak components:
- Input for attendance-record selection, reason, and reviewer filters.
- Badge for pending, in-review, approved, rejected, and information-requested states.
- Card for request actions and queue summary.
- Alert for policy, privacy, and reviewer-scope guidance.
- Primary/Secondary buttons for submission and permitted decisions.
- Right-side navigation for the student and institution reviewer context.

The frames use HUD-03.4 semantic color and typography foundations. No flattened screenshots or rasterized interface elements were used.

## 9. Visual and structural validation

All three screens were rendered and visually reviewed.

| Check | Student Requests | Submit Excuse | Excuse Review Queue |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 82 | 87 | 105 |
| Frames | 17 | 22 | 23 |
| Component instances | 19 | 16 | 21 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

Corrections made during review:
- The excuse submission panel initially clipped its final warning and actions. The long warning component was replaced with a compact policy note that preserves the rule that pending submission does not alter attendance. The final Save Draft and Submit actions now fit inside the form.
- The review panel originally showed request-information and approval actions but lacked an explicit rejection action. A Danger button for rejection was added.
- A visible note was added stating that each approval or rejection requires a documented decision reason.
- The review panel height was increased to 500 px; its bottom remains at 842 px within the 888 px workspace.

The final structural audit confirms all three frames have the shared header, main workspace, and sidebar; all image-filled-node counts are zero; and all checked direct-child bounds pass.

## 10. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-EXC-01 | Student can view own requests and excuses | REQ-01 |
| HUD-EXC-02 | Student can distinguish pending, answered, approved, and processing states | REQ-01 |
| HUD-EXC-03 | Excuse is linked to an eligible attendance record or lecture | REQ-02 |
| HUD-EXC-04 | Absence and late-arrival excuse types are distinct | REQ-02 |
| HUD-EXC-05 | Supporting document is optional in the design | REQ-02 |
| HUD-EXC-06 | Submission does not directly change attendance | REQ-02 |
| HUD-EXC-07 | Review queue is scoped by explicit permission and institution/branch | REQ-03 |
| HUD-EXC-08 | Reviewer can request more information, approve, or reject | REQ-03 |
| HUD-EXC-09 | Approval and rejection require a documented reason | REQ-03 |
| HUD-EXC-10 | Approved attendance changes remain in the separate correction/audit workflow | This specification |
| HUD-EXC-11 | No new default global reviewer role is created | This specification |
| HUD-EXC-12 | All three frames pass structural checks | Figma audit |
| HUD-EXC-13 | All final screens are visually reviewed | Figma screenshots |
| HUD-EXC-14 | No flattened screenshots are used | Figma image-node audit |

These are screen-design acceptance criteria. They do not mean excuse submission, file upload, review permissions, decision persistence, or attendance correction have been implemented or tested in the running application.

## 11. Completion status and boundaries

HUD-03.15 — Student Requests and Attendance Excuse Review Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 frames, 56 reusable component instances, no flattened images, and zero direct-child overflow findings. The excuse form and reviewer decision panel were corrected and re-rendered after visual review.

The designs do not implement request APIs, attachment upload/storage, reviewer grants, evidence scanning, decision persistence, attendance correction, or audit integration. These remain engineering work for the requests, file-management, authorization, attendance-correction, audit, and frontend phases.
