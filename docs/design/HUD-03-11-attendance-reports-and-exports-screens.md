# HUD-03.11 — Attendance Reporting and Export Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.11 |
| Version | 1.0 |
| Status | ACCEPTED — reporting and export screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap v1.1 |
| Related design foundations | HUD-03.4 — Design System Foundations |
| Related components | HUD-03.5 — Core Components Library |
| Related attendance design | HUD-03.8 — Attendance, Gate and Lecture Operations Screens |
| Related runtime architecture | HUD-02.5 — Runtime and Deployment Architecture |

## 1. Purpose and scope

This work item defines the institution-level attendance analytics, detailed report preview, and export-job management screens.

It covers:
- Selecting a reporting period, branch, and attendance category.
- Reviewing attendance summaries and trends.
- Previewing detailed attendance records before export.
- Generating PDF and Excel export jobs.
- Tracking export processing, completion, failure, and expiry.
- Presenting secure-download and audit requirements to the user.

The screens use the existing Hudoorak desktop shell, semantic design tokens, typography, and reusable components. They are design assets only; they do not query production data, generate files, or authorize downloads.

## 2. Screen inventory and routes

| Screen ID | Screen | Route | Role | Figma frame |
|---|---|---|---|---|
| REP-01 | Attendance Analytics | `/institution/reports/attendance` | Institution administrator | `42:509` |
| REP-02 | Attendance Report Preview | `/institution/reports/attendance/preview` | Institution administrator | `42:623` |
| REP-03 | Report Export Center | `/institution/reports/exports` | Institution administrator | `42:722` |

The routes were added to HUD-03.2 — Screen Inventory and Navigation Sitemap v1.1. They are child routes of the existing institution reports workspace and do not create a separate reporting application.

## 3. REP-01 — Attendance Analytics

### 3.1 Purpose

Provide a high-level view of attendance performance for an institution across a selected period and authorized branches.

### 3.2 Filters

The screen contains:
- Reporting date range.
- Branch selector limited to branches visible to the current membership.
- Attendance category selector for institution daily attendance and lecture attendance.

The selected filters define the scope of all subsequent metrics, charts, and report requests. The backend must validate each submitted filter and cannot rely on client-supplied branch identifiers.

### 3.3 Summary indicators

The screen presents:
- Attendance rate.
- Late-arrival count/rate.
- Combined absence and excused count/rate.

The illustrative dataset is arithmetically consistent:

| Attendance state | Count | Approximate share |
|---|---:|---:|
| Present | 742 | 87.3% |
| Late | 77 | 9.1% |
| Absent | 21 | 2.5% |
| Excused | 10 | 1.2% |
| **Total** | **850** | **100% before display rounding** |

The displayed percentages may sum to 100.1% due to one-decimal rounding. The counts reconcile exactly to 850.

### 3.4 Trend visualization

An editable bar chart shows illustrative daily attendance values for a seven-day view. The chart is explicitly labelled as sample data in the Figma design.

The eventual application must:
- Use server-derived values.
- Reflect the currently selected date range and scope.
- Identify missing or incomplete data rather than interpreting missing measurements as zero.
- Provide accessible text summaries or tabular equivalents for the trend.
- Avoid communicating attendance states by color alone.

### 3.5 Attendance-state breakdown

The breakdown lists Present, Late, Absent, and Excused separately with labels and counts. This distinction is necessary because an excused absence is not equivalent to an unexcused absence.

A visible policy reminder states that final absence must not be calculated before the lecture has ended and relevant pending synchronization events have been processed.

## 4. REP-02 — Attendance Report Preview

### 4.1 Purpose

Allow an authorized institution administrator to inspect the selected report scope and representative record details before creating an export.

### 4.2 Preview content

The screen includes:
- A notice that names and values displayed in the design are illustrative.
- The selected period and branch context.
- Summary totals.
- A detailed tabular preview with student name, student number, record type, event time, and attendance status.
- A record-count indicator and a route to the full permitted result set.
- PDF and Excel export actions.

The sample table displays five illustrative rows out of a sample total of 850. These are mock records and do not represent real student or attendance data.

### 4.3 Export actions

The PDF and Excel actions initiate a controlled export request. They must not directly construct a file in the browser from records the client has already fetched.

Before creating an export, the backend must:
1. Revalidate the user's session and active membership.
2. Revalidate report permissions and organization/branch scope.
3. Apply the selected date and attendance filters.
4. Apply the approved field-level data disclosure rules.
5. Record the export request and its creator.
6. Return a job identifier and status, not an unrestricted permanent file URL.

## 5. REP-03 — Report Export Center

### 5.1 Purpose

Provide an auditable view of export requests and their availability.

### 5.2 Export request fields

The creation panel includes:
- Report type.
- File format (PDF or Excel).
- Reporting period.
- Data scope, limited to authorized branches.

### 5.3 Export job states

The illustrative job history demonstrates four distinct states:

| State | Meaning | Permitted next action |
|---|---|---|
| Completed | File generation succeeded | Authorized user may download while the link is valid |
| Processing | Export job is still running | View status; do not treat it as downloadable |
| Expired | Download availability has ended | Request a new export if still authorized |
| Failed | Export job did not complete successfully | Review safe failure information and retry if permitted |

The example IDs and job states in Figma are visual placeholders, not live export jobs.

### 5.4 Secure-download requirements

The Figma screen communicates that:
- Export download links are temporary.
- Links must not be shared with unauthorized users.
- The export operation is audited.
- Exporter identity, data scope, request time, completion state, and expiry must be recorded.

The implementation must also:
- Authenticate and authorize every download request.
- Use short-lived, non-guessable download grants or an equivalent protected delivery mechanism.
- Prevent cross-institution or cross-branch downloads.
- Avoid logging signed download URLs or credentials.
- Apply retention and deletion rules to generated files and temporary exports.
- Ensure expired or revoked grants cannot be reused.
- Record download attempts and important failures in the appropriate audit/security event stream.

## 6. Reusable components and design-system integration

The three screens use existing Figma component sets:
- Card for headline report indicators.
- Input for report filters.
- Badge for attendance and export states.
- Alert for scope, sample-data, and secure-download guidance.
- Primary/Secondary buttons for export and navigation actions.
- NavigationItem for the institution administrator workspace.

The screens use the HUD-03.4 Light semantic color collection and the paired Arabic/Latin text styles. No full-screen raster or screenshot was used as a design layer.

## 7. Visual and structural validation

All three screens were rendered and visually reviewed.

| Check | Attendance Analytics | Report Preview | Export Center |
|---|---:|---:|---:|
| Frame size | 1440×960 | 1440×960 | 1440×960 |
| Descendant nodes | 110 | 96 | 92 |
| Frames | 26 | 16 | 20 |
| Text nodes | 59 | 61 | 53 |
| Component instances | 18 | 19 | 19 |
| Image-filled nodes | 0 | 0 | 0 |
| Direct-child overflow findings | 0 | 0 | 0 |

### 7.1 Defects corrected

- The analytics breakdown initially extended a warning panel below its available height. The unnecessary alert was removed; the four attendance statuses remain visible.
- The preview summary initially used an alert component taller than its container. It was replaced with a short disclaimer line.
- The preview table initially clipped the final row/footer and pushed export actions beyond the workspace. The table rows and panel dimensions were reduced, and the preview/actions were reflowed. The final screenshot confirms that all five rows, the footer, and both export actions are visible.
- The sample counts were reconciled so that Present + Late + Absent + Excused equals the total of 850.

### 7.2 Layout verification

The final structural check confirmed:
- All three frames retain the shared header, main workspace, and right-side navigation.
- All three frames retain 1440×960 dimensions.
- All content frames remain within their parent bounds.
- The detailed report table's title, context, header, five rows, and footer fit within the table panel.
- Export buttons remain visible below the report preview.
- No image-filled or flattened screenshot nodes are present.

## 8. Data, privacy, and authorization invariants

1. Report data is always scoped by the authenticated user's current institution and branch permissions.
2. A user cannot expand a report scope by changing a URL, query parameter, or browser-side filter.
3. Students must not appear in reports outside the viewer's authorized scope.
4. Exported fields must follow least-privilege and data-minimization rules.
5. Sensitive justifications, biometric material, raw face images, and embeddings are not part of ordinary attendance exports.
6. The report must distinguish Present, Late, Absent, and Excused.
7. Final absence must respect lecture closure and synchronization-pending rules.
8. Export creation and download are auditable events.
9. Generated export files and access grants must expire and be deleted according to the approved retention policy.
10. The client must never assume an export succeeded until the backend reports a completed job.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-REP-01 | Institution attendance report filters are represented | REP-01 |
| HUD-REP-02 | Attendance metrics reconcile to the illustrative total | Count arithmetic: 850 |
| HUD-REP-03 | Present, Late, Absent, and Excused remain distinct | Status breakdown |
| HUD-REP-04 | Attendance trends are labelled as sample data | REP-01 |
| HUD-REP-05 | Preview shows report scope and representative detail rows | REP-02 |
| HUD-REP-06 | Preview provides PDF and Excel actions | REP-02 |
| HUD-REP-07 | Export center supports PDF/Excel report requests | REP-03 |
| HUD-REP-08 | Processing, Completed, Expired, and Failed states are distinct | REP-03 |
| HUD-REP-09 | Temporary download and audit guidance is visible | REP-03 |
| HUD-REP-10 | Report filters and downloads remain server-authorized | This specification |
| HUD-REP-11 | No biometric data is exposed in ordinary exports | This specification |
| HUD-REP-12 | Three Figma frames pass structural bounds checks | Figma audit |
| HUD-REP-13 | Three final screens are visually reviewed | Figma screenshots |
| HUD-REP-14 | No flattened screenshots are present in the frames | Figma image-node audit |

These are design acceptance criteria. They do not state that report queries, PDF/Excel generation, file storage, or access controls have been implemented or tested in the running application.

## 10. Completion status and boundaries

HUD-03.11 — Attendance Reporting and Export Screens is complete and accepted as a desktop Figma design baseline.

The Figma file contains three reviewed 1440×960 screens, 56 component instances, and no flattened images. The structural audit found no content overflow in the checked frames, and the sample attendance counts reconcile exactly.

The screens do not query production attendance records, calculate real attendance metrics, create PDF/Excel files, execute background export jobs, issue download grants, or delete expired files. Those behaviors remain implementation work for the reporting, file-management, authorization, and audit engineering phases.
