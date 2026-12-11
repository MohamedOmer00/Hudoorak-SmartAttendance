# HUD-03.10 — Device, Camera and Synchronization Management Screens

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.10 |
| Version | 1.0 |
| Status | ACCEPTED — device and synchronization screen-design baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Figma page | Components & Screens |
| Related architecture | HUD-02.3 — Data Flow and Component Interaction; HUD-02.5 — Runtime and Deployment Architecture |
| Related role dashboards | HUD-03.7 — Role-Based Workspace Dashboards |
| Related attendance screens | HUD-03.8 — Attendance, Gate and Lecture Operations Screens |
| Related components | HUD-03.5 — Core Components Library |

## 1. Purpose and scope

This work item designs the main screens for managing attendance devices, registering a new device for approval, configuring camera sources, and monitoring offline synchronization.

The design reflects these product constraints:
- Devices must be explicitly approved before they can submit attendance events.
- Each device is scoped to an institution, a branch, and an approved attendance point.
- A branch may have multiple cameras.
- Built-in and USB cameras are supported device/source types.
- Offline events retain their original event time and are synchronized later.
- Duplicate and conflicting synchronization events must be distinguished.
- A partial-batch failure must not discard otherwise valid events in the batch.

These are static Figma design assets. They do not provision devices, open cameras, process event queues, execute synchronization, or write attendance records.

## 2. Screen inventory

| Screen ID | Screen | Figma frame ID | Role | Dimensions |
|---|---|---|---|---:|
| DEV-01 | Device Registry | `36:404` | Institution administrator | 1440×960 |
| DEV-02 | Device Registration Request | `36:484` | Branch administrator | 1440×960 |
| DEV-03 | Synchronization Monitoring | `36:548` | Supervisor | 1440×960 |
| DEV-04 | Camera Management | `39:499` | Branch administrator | 1440×960 |

All four frames were re-read from the Figma document. Each contains the shared AppShell pattern, the appropriate role label, a main workspace, and right-side navigation.

## 3. DEV-01 — Device Registry

Route:
- `/institution/devices`

Purpose: provide institution-level oversight of approved devices and cameras across the institution's authorized branches.

The screen includes:
- Summary indicators for approved devices, connected devices, and devices needing review.
- Search by device name or identifier.
- A device registry with identifiers, device purpose/type, location, and connection/approval state.
- Entry points to device approval and camera-source management.

Illustrative registry examples:
- `GATE-CAM-01` — entry-gate camera.
- `ATT-TAB-02` — attendance device awaiting review.
- `GATE-CAM-03` — exit-gate camera.
- `ATT-USB-04` — USB camera associated with a classroom.

The identifiers and states are examples for the design only. They are not verified hardware records.

The device registry is not a trust decision by itself. A device's network location or appearance in the registry does not authorize it to submit attendance events.

## 4. DEV-02 — Device Registration Request

Route:
- `/branch/devices/register`

Purpose: submit a new device for review and approval before it can send attendance events.

The request captures:
- A recognizable device name.
- Device type/category, such as camera or attendance device.
- The branch to which it belongs.
- The approved attendance point or usage location.

The screen explicitly prevents assigning a branch outside the active institution. It explains that registration does not immediately enable attendance-event submission.

The visible approval guidance contains four steps:
1. Register the device identity and type.
2. Specify its branch and attendance point.
3. Obtain approval from an authorized responsible person.
4. Test connectivity and permissions before operation.

The form submits an approval request; it does not grant trust or activate the device. Approval and subsequent activation must be enforced server-side.

### 4.1 Required implementation controls

The eventual device-provisioning workflow must:
- Verify a stable device identity before approval.
- Scope the device to one institution and an approved branch/attendance point.
- Require explicit approval by an authorized role.
- Issue device credentials securely only after the appropriate approval stage.
- Reveal any one-time provisioning secret only through a protected one-time flow; never place it in general audit records, client logs, or source control.
- Support revocation and record the actor, time, reason, and device scope.
- Reject attendance events from unknown, unapproved, revoked, or incorrectly scoped devices.

The current Figma screen represents the request and approval stages but does not implement credential provisioning or device authentication.

## 5. DEV-03 — Synchronization Monitoring

Route:
- `/supervisor/synchronization`

Purpose: give authorized supervisors visibility into device-event synchronization state and conflicts.

The screen shows:
- Events waiting for synchronization.
- Conflicts requiring review.
- The last confirmed successful synchronization.
- A queue containing successful, pending, conflicting, and partially rejected examples.
- A conflict-review entry point.

The examples distinguish:
- A successfully synchronized event.
- An event waiting for server processing.
- The same event identifier arriving with different content.
- A partially processed batch containing a rejected item.

### 5.1 Required synchronization semantics

The screen reflects the HUD-02.3 data-flow contract:

1. Preserve `occurred_at` (the time the event occurred on the device) separately from `received_at` (the time the server received it).
2. Preserve the device identity, event identifier, and device sequence where available.
3. If the same event identifier and same payload arrive again, return the prior outcome and do not create another attendance record.
4. If the same identifier arrives with different content, record a conflict for review; do not silently overwrite the original event.
5. Process batch items independently where possible. One rejected item must not discard unrelated valid events in the same batch.
6. Keep a clear distinction between queued, processed, rejected, and conflicted events.
7. Do not establish final absence while relevant offline events remain pending synchronization.
8. A synchronization dashboard is not permission to alter attendance records; any correction remains a separately authorized and audited operation.

The Figma example labels are illustrative and do not show a live queue or actual device events.

## 6. DEV-04 — Camera Management

Route:
- `/branch/cameras`

Purpose: configure approved camera sources for the active branch and link each camera to its authorized usage point.

The screen represents:
- Multiple cameras within one branch.
- Built-in camera sources.
- USB camera sources.
- The associated approved device.
- The assigned attendance point.
- The intended camera purpose, such as institution entry, institution exit, or lecture attendance.
- Connection and testing states.

Illustrative examples:
- `GATE-CAM-01` — built-in camera at the main entry gate.
- `GATE-CAM-03` — USB camera at the exit gate.
- `ATT-USB-04` — USB camera in Room 204.
- `GATE-CAM-05` — backup built-in camera at the entry point.

The configuration panel includes source type, linked device, attendance point, and camera purpose. It also presents a pre-activation test reminder.

A camera source must not be used outside its approved purpose or scope. Changing a source or camera assignment must trigger the required connectivity and authorization checks.

### 6.1 Privacy and operational constraints

- Do not store test images in general application logs or audit records.
- Do not expose face images or biometric embeddings in ordinary device-management pages.
- Do not treat the presence of a camera feed as proof that the device itself is trusted.
- The camera must be attached to an approved device and authorized branch/attendance point.
- Camera health, last contact, and source availability must be reported without exposing device secrets.
- Camera capture, liveness checks, and biometric processing remain separate controlled workflows.

The current screen is a configuration design and does not show a live camera preview.

## 7. Role and scope boundaries

| Role | Intended capability represented |
|---|---|
| Platform administrator | Platform-level oversight according to approved support and platform permissions |
| Institution administrator | View and manage devices within the institution and authorized branches |
| Branch administrator | Register devices and configure cameras within the active branch, subject to approval permissions |
| Supervisor | Monitor synchronization and review permitted operational exceptions |
| Doctor | No device-administration capability is introduced by this work item |
| Student | No device-administration or synchronization-management capability is exposed |

Every device, camera, and synchronization request must be authorized by the backend using the authenticated membership, institution, branch, and specific permission. Hiding a navigation item is not an authorization control.

## 8. Shared component usage

The four screens reuse HUD-03.5 component sets:
- Card for device and camera summary indicators.
- NavigationItem for role-scoped navigation.
- Badge for connection, approval, and synchronization states.
- Alert for trust, approval, testing, and synchronization guidance.
- Input for search and device/camera configuration.
- Button for the approval-request, review, and save actions.

The screen layouts use the HUD-03.4 semantic tokens and Arabic RTL text styles.

## 9. Visual and structural validation

All four screens were rendered and individually reviewed.

| Check | Result |
|---|---|
| Device Registry | Rendered and visually reviewed |
| Device Registration Request | Rendered; clipped submit button corrected; re-rendered |
| Synchronization Monitoring | Rendered and visually reviewed |
| Camera Management | Rendered; excess KPI row removed to fit the full form; re-rendered |
| Shared header and right-side navigation | Present in all four |
| Correct role context | Present in all four |
| Reusable component instances | 62 total |
| Flattened/image nodes | 0 |
| Screen dimensions | 1440×960 for all four |
| Device-request submit button | Confirmed inside the form panel |
| Camera-settings save button | Confirmed inside the configuration panel |
| Main panels | Confirmed within the 888 px workspace body |

Two layout defects were found and corrected:
- The Device Registration Request panel initially clipped its final action. The panels were extended and the full frame was rendered again.
- The Camera Management screen initially placed the configuration form below an unnecessary KPI row. That row was removed, bringing the complete configuration panel into the available workspace height. The final screenshot confirms that the warning and save action are visible.

The structural audit passed for all four expected frame IDs, all main regions and sidebars, and the button-containment checks. No flattened images were inserted into the frames.

## 10. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-DEV-01 | Institution-level device registry is represented | DEV-01 |
| HUD-DEV-02 | Device registration request captures identity/type and branch/point | DEV-02 |
| HUD-DEV-03 | Device approval is distinct from request submission | DEV-02 |
| HUD-DEV-04 | Multiple built-in and USB camera sources are represented | DEV-04 |
| HUD-DEV-05 | Camera source is linked to an approved device and attendance point | DEV-04 |
| HUD-DEV-06 | Camera purpose is constrained to approved attendance use | DEV-04 |
| HUD-DEV-07 | Synchronization queue shows pending, processed, and conflict states | DEV-03 |
| HUD-DEV-08 | Event time and server-received time are distinguished | DEV-03 |
| HUD-DEV-09 | Duplicate and conflicting event identifiers have different handling | DEV-03 |
| HUD-DEV-10 | Partial-batch rejection is visible without discarding the whole batch | DEV-03 |
| HUD-DEV-11 | Pending offline events prevent premature final absence | DEV-03 |
| HUD-DEV-12 | Device/camera/synchronization access is role and tenant scoped | All four screens and this specification |
| HUD-DEV-13 | Four screens pass structural checks | Figma audit |
| HUD-DEV-14 | Four screens are visually reviewed | Figma screenshots |
| HUD-DEV-15 | UI design is not misrepresented as device or sync implementation | This specification |

## 11. Completion status and boundaries

HUD-03.10 — Device, Camera and Synchronization Management Screens is complete and accepted as a desktop Figma design baseline.

The Figma page contains four reviewed 1440×960 frames and 62 reusable component instances. The designs do not provision hardware, authenticate devices, connect to cameras, stream frames, perform face recognition, queue offline records, process synchronization batches, or modify attendance records.

Device credentials, approval/revocation APIs, real camera discovery, capture diagnostics, queue processing, conflict resolution, audit integration, and automated tests remain engineering work for the appropriate backend/frontend phases.
