# HUD-EDGE-01 — Local Edge Gateway Compatibility & Performance Test Plan

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-EDGE-01 |
| Version | 0.1 |
| Status | DESIGN / TEST PLAN ONLY — NOT EXECUTED |
| Target pilot | One gate, fewer than 500 enrolled students |
| Recognition location | Local gate device |
| Cloud role | API, identity/authorization, attendance policy, persistence, reporting |
| Cost constraint | Zero recurring cost; no paid service/resource without separate explicit approval |

## 1. Purpose and delivery principle

This plan establishes a measurable path to move face recognition from the current API process to a dedicated local gate process. The first release is intentionally bounded: one institution, one branch, one gate, students and employees, essential accounts and permissions, reliable attendance recording, manual fallback, and basic operational visibility.

The design must remain extensible to multiple gates, branches, institutions, and recognition devices without requiring a rewrite. Extensibility is achieved through stable contracts, device identity, versioned events, modular boundaries, and migrations—not by introducing microservices or production-grade HA prematurely.

This document does not change application code, install packages, provision infrastructure, create cloud accounts, or process real biometric data.

## 2. Current repository baseline and known gaps

Inspected on the identity feature branch at commit `d9e784e0fe095948129fb9f8ae2c9227b2d78f36`:

- `backend/main.py` constructs `FaceRecognizer` during FastAPI lifespan and exposes `POST /api/recognize`; recognition therefore currently runs inside the API process.
- `backend/recognition.py` loads `buffalo_l`, OpenCV and NumPy, and reads a pickle file named `students_embeddings.pkl`. The inspected implementation validates one dictionary with one name and one 512-dimensional embedding; it is not a multi-student enrollment store.
- The current threshold is marked in code as experimental; it is not an approved security threshold.
- The inspected recognition path does not demonstrate a liveness/anti-spoofing check.
- `backend/database.py` defaults to SQLite and permits a configured SQLAlchemy URL. PostgreSQL behavior must be tested against the actual feature-branch migrations and adapters before selecting a deployment database.
- The repository root at the inspected commit has no `requirements.txt` or `pyproject.toml`; a reproducible dependency lock and supported Python matrix are missing.
- Gate attendance persistence and device API work exist on feature branches and have documented PostgreSQL CI evidence, but are not merged to `main` or deployed. Their documentation explicitly leaves identity/authorization integration and device lifecycle policy as pilot prerequisites.

These observations describe the inspected commit, not an assertion that local working copies are identical.

## 3. Target deployment boundary

### 3.1 Edge Gateway process

The gate device runs a dedicated local process/service responsible for:

1. Camera capture and image quality checks.
2. Face detection and embedding extraction.
3. Liveness checks only after a licensed and technically validated method is selected.
4. Local matching against a protected, consent-valid, time-bounded template cache.
5. Creation of a stable, uniquely identified attendance event.
6. A durable encrypted outbound queue for temporary connectivity loss.
7. Authenticated synchronization with the Hudoorak API.
8. Device health, model version, cache freshness, clock health, and sync status reporting.

The Edge Gateway must not hold database administrator credentials, change student/role records, or decide institutional attendance policy. It submits evidence-bearing events; the server remains authoritative for identity mapping, permissions, attendance rules, duplicate handling, and persistence.

### 3.2 Cloud/backend process

The backend remains the authority for:

- User, Membership, Student and Employee identity.
- Institution and Branch scope.
- Device registration, credential lifecycle and revocation.
- Attendance policy and accepted event ledger.
- Audit evidence and reports.
- Enrollment authorization and signed/cache update authorization.
- Device status and operational administration.

The edge process is a separately deployable runtime boundary, not a reason to split the backend into microservices. The accepted Modular Monolith remains the application architecture.

### 3.3 Event contract requirements

Each submitted event must carry, at minimum:

- schema_version;
- event_id (stable idempotency key);
- device_id and registered attendance_point reference;
- device_sequence with a defined scope and reset/re-provision behavior;
- event type/direction;
- recognized subject reference, not an untrusted display name;
- occurred_at and server received_at (server supplied);
- model identifier/version and decision metadata needed for audit;
- liveness/quality outcome and method version, where applicable;
- request integrity/authentication proof.

Do not transmit the source image or face embedding for every attendance event by default. Any exceptional evidence capture requires a separate approved purpose, retention policy, access policy, and consent/legal basis.

A device-supplied timestamp is evidence, not trusted server time. The server must detect clock drift and preserve both occurred_at and received_at.

## 4. Compatibility matrix

No package version is approved by this document. The first task is to inventory the exact local environment and the model artifact's licensing and checksum. Do not silently upgrade packages to make installation pass.

| Component | Current known use | Required test | Pass condition |
|---|---|---|---|
| Python | Existing local runtime reported as 3.13.17; repository has no lock file | Compare supported Python versions for every native dependency; test a clean isolated environment | One reproducible Python version is selected and documented |
| InsightFace | `FaceAnalysis`, model `buffalo_l` | Install/import on Windows x86_64 first; then Linux x86_64 and ARM64 candidates | Model loads, inference succeeds, no unsupported native dependency |
| ONNX Runtime | InsightFace inference provider | CPU provider discovery and inference; GPU provider only if explicitly supported | CPU inference works reliably; provider is logged and deterministic |
| OpenCV | `cv2.imdecode`, camera capture | Wheel availability, camera access, JPEG/PNG decode, long-running capture | No import/runtime crash; correct frame dimensions and color handling |
| NumPy | Embedding normalization and similarity | ABI compatibility with OpenCV/InsightFace/ONNX Runtime | Finite 512-dimensional vectors and stable numerical results |
| Camera driver | USB/IP camera not yet selected | Resolution, FPS, exposure, reconnect and permission tests | Stable capture and recoverable disconnect handling |
| Local storage | Current prototype uses pickle | Replace untrusted pickle loading with a versioned, authenticated data format before operational use | Tampering is detected; no arbitrary object deserialization |
| OS service | Not selected | Startup, restart, least privilege, log rotation, update and uninstall | Service recovers safely and runs without administrator privileges |
| Device identity | Gate API currently documents one-time bearer credential | Provision, rotate, revoke, expiry, replay and scope tests | Revoked/expired/wrong-scope device is denied |
| Local database/queue | Not yet selected | Crash consistency, encryption, disk-full, replay and recovery tests | Accepted events survive restart and sync idempotently |
| TLS/network | HTTPS expected in production | Certificate validation, proxy behavior, timeout, retry and outage tests | No plaintext credential/event transport |
| Liveness | Not demonstrated in inspected recognition code | License, attack-presentation evaluation and false-accept tests | No pilot biometric use until a suitable method and threshold are approved |

### 4.1 Licensing gate

The current `buffalo_l` model weights must not be used for institutional or commercial operation unless their exact license grants the intended use or a separate license is obtained. Library license and pretrained-weight license are distinct checks.

Record:
- model source and exact release;
- model artifact checksum;
- license text/version and permitted-use conclusion;
- redistribution/update rights;
- whether the liveness component has a separate license.

If the current weights are not appropriately licensed, the MVP must use a legally suitable model or a non-biometric/manual fallback. Do not move real student face data into an unlicensed model pipeline.

## 5. Hardware test targets

### 5.1 First test device

Use the existing Windows 11 laptop as the initial x86_64 reference device. It is a compatibility/performance baseline only, not the final gate appliance. First record exact CPU, RAM, free disk, GPU, driver, Python and package versions. Do not assume the MX450 will be used; CPU-only is the baseline.

### 5.2 Candidate classes

| Candidate | Purpose | Current disposition |
|---|---|---|
| Existing Intel x86_64 laptop | Establish working baseline and model behavior | First test target |
| Intel N100/N-series Mini PC | Possible dedicated low-cost gate appliance | Candidate; buy nothing before benchmark |
| Raspberry Pi 5 ARM64 | Lower-power ARM candidate | Candidate; ONNX/InsightFace and latency must be proven |
| Oracle Ampere A1 ARM64 VM | Cloud backend compatibility, not gate camera hardware | Separate backend test; not a substitute for edge device testing |

### 5.3 Test profiles

- E0: import and model-load smoke test.
- E1: one camera, one face, CPU inference.
- E2: 500 synthetic/test enrollment templates loaded and searched.
- E3: sustained camera operation for 4 hours.
- E4: repeated camera disconnect/reconnect and process restart.
- E5: event queue, network outage, reboot, and replay synchronization.
- E6: candidate ARM64 environment repeat of E0–E5.
- E7: concurrent activity and thermal/CPU/RAM/disk observation.

Use synthetic or explicitly consented test subjects only. Do not upload biometric test material to public CI artifacts.

## 6. Performance measurement and provisional MVP targets

The first benchmark records measurements; it does not tune the threshold to achieve a desired speed. Proposed targets below are provisional engineering targets for owner review, not accepted biometric accuracy claims:

| Metric | Provisional target | Measurement |
|---|---:|---|
| Model cold start | <= 60 seconds | Process start to ready state |
| Recognition latency | p95 <= 2.0 seconds | Frame accepted to local decision |
| Enrollment/cache load | <= 10 seconds for 500 templates | Cold process start |
| Edge process memory | <= 1.5 GB steady-state | OS process metrics after warm-up |
| Sustained run | 4 hours without crash/leak trend | Periodic memory/CPU samples |
| Event durability | 100% of locally acknowledged events survive forced restart | Queue reconciliation |
| Duplicate delivery | No duplicate server-side attendance event | Replay same event repeatedly |
| Network outage | Queue and later sync without loss/duplication | Disconnect/reconnect test |

If a candidate misses a target, record the result and choose an alternative or narrow the pilot operating conditions. Do not lower identity/security requirements to hide hardware limitations.

Biometric quality must be measured separately: false acceptance, false rejection, demographic performance, lighting, pose, masks/glasses, multiple faces, presentation attacks, and threshold calibration. A fast model is not necessarily an accurate or fair model.

## 7. Security, privacy and failure tests

| ID | Scenario | Expected result |
|---|---|---|
| EG-SEC-01 | Device credential revoked while online | Subsequent events denied |
| EG-SEC-02 | Expired or unknown device credential | Denied without scope disclosure |
| EG-SEC-03 | Event replay with same event_id and same digest | Idempotent replay response; one stored event |
| EG-SEC-04 | Same event_id with changed payload | Conflict and audit signal |
| EG-SEC-05 | Device submits another Branch/student scope | Server derives scope from registry; reject mismatch |
| EG-SEC-06 | Local template store modified | Integrity validation fails; biometric matching disabled |
| EG-SEC-07 | Device clock moved backward/forward | Drift flagged; server time remains authoritative |
| EG-SEC-08 | Network unavailable | Durable local queue; no false claim of server acceptance |
| EG-SEC-09 | Device reboot during queued event | Event retained and later synchronized once |
| EG-SEC-10 | Student withdraws biometric consent | Server revokes enrollment; edge cache invalidated; stale cache expiry blocks matching |
| EG-SEC-11 | Disk full or queue corruption | Stop acknowledging new durable events; alert and safe fallback |
| EG-SEC-12 | Multiple faces or no face | No identity decision; manual route available |
| EG-SEC-13 | Liveness unavailable or uncertain | Do not treat recognition as verified biometric attendance |
| EG-SEC-14 | Device stolen | Credential revocation and local data protection/recovery procedure |
| EG-SEC-15 | Software/model update interrupted | Roll back to last verified software only if signed and policy-valid; never restore stale credentials/templates |

The edge cache needs a defined maximum validity period and signed update/revocation mechanism. The exact duration is an open policy decision. During disconnection, the system cannot promise immediate delivery of a consent withdrawal or device revocation; after the locally approved freshness limit, biometric matching must fail closed and the manual process is used.

## 8. Scaling without overengineering

The first release supports one gate, but the contracts must not hard-code a single device:

- every gate has a stable device_id and attendance_point_id;
- every event has a globally unique event_id and per-device sequence;
- event schema is versioned;
- organization/branch scope is server-derived;
- enrollment/cache packages are signed and scoped to a device or approved device group;
- no shared device secret across gates;
- each device can be revoked independently;
- multiple devices can synchronize concurrently without process-local correctness assumptions;
- the event ledger remains authoritative; current-state tables are rebuildable projections.

Do not introduce Kubernetes, service mesh, microservices, or a complex edge fleet manager for the one-gate MVP.

## 9. Execution order and evidence

1. Inventory the laptop environment and repository dependency state.
2. Resolve model and liveness licensing before real biometric enrollment.
3. Build a clean local test environment with a reproducible dependency lock on a feature branch.
4. Run E0–E5 on the laptop using synthetic/consented fixtures.
5. Produce measured results and identify the minimum hardware profile.
6. Test ARM64 only if a candidate device or backend deployment needs it.
7. Implement a separate Edge Gateway adapter/process behind a stable event contract.
8. Add isolated CI tests for event signing, replay, queue durability and server-side validation.
9. Run a one-gate controlled pilot only after identity/authorization, privacy, consent, device lifecycle and recovery gates are closed.

## 10. Exit criteria

This plan is complete only when:
- exact dependencies and licenses are recorded;
- the laptop baseline has actual measured results;
- one candidate hardware profile passes compatibility and sustained-run tests;
- all security tests EG-SEC-01..15 have executable cases and evidence;
- event contract is versioned and server-authoritative;
- no production or real student biometric data was used in compatibility CI;
- unresolved failures and owner decisions are listed explicitly.

**Current result:** no compatibility or performance tests have been executed by this document. No hardware has been purchased, no cloud resources have been provisioned, and no code has been changed.
