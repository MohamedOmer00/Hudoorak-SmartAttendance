# HUD-02.5 — Runtime & Deployment Architecture Specification

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-02.5 |
| Phase | HUD-02 — Engineering Architecture |
| Document version | 1.0 |
| Status | ACCEPTED — architecture baseline; implementation pending |
| Date | 2026-12-11 |
| Repository baseline reviewed | 6b727e71fe810b3cd096626c2e2e9d51744a4bb1 |
| Related decisions | ADR-HUD-002-001, ADR-HUD-002-002, ADR-HUD-002-003 |
| Related specification | HUD-02.3 Data Flow & Component Interaction |

## 1. Purpose

Define how Hudoorak is configured, started, monitored, updated, backed up, restored, and operated across development, test, staging, and production environments.

The design must preserve the approved Modular Monolith architecture, support future cloud-hosted and institution-hosted deployments, protect attendance and biometric data, and avoid introducing infrastructure that the current prototype does not yet need.

This document is an architecture specification. It does not claim that deployment infrastructure, containers, automated backups, monitoring, or production services have already been implemented.

## 2. Scope

Included:
- Runtime environments and their isolation.
- Deployment units and network boundaries.
- Configuration and secret management.
- Application startup, health checks, and restart behavior.
- Database and file persistence.
- Release, migration, rollback, and recovery workflows.
- Logging, metrics, alerting, backup, and disaster recovery.
- Single-instance and future scaling constraints.
- Cloud and on-premises deployment patterns.

Excluded or deferred:
- Selection of a cloud provider.
- Final production database engine and hosting model.
- Final physical separation of the AI inference runtime.
- Final reverse-proxy product.
- Final object-storage provider.
- Production server sizing before workload benchmarks.

## 3. Architectural constraints and inherited decisions

The following decisions constrain this design:

1. Modular Monolith remains the backend architecture.
2. Python and FastAPI remain the backend technologies.
3. React and TypeScript are the approved web frontend direction; frontend implementation is not yet present.
4. SQLite remains for the existing prototype and local developer workflows. The pilot/production database baseline is PostgreSQL 18.7.
5. Face inference will run as a separate private process on the same pilot host; attendance and identity business rules remain in the FastAPI Modular Monolith.
6. The first pilot will be institution-hosted (on-premises) at Al-Arda campus. Cloud-hosted multi-institution operation remains a later deployment target.
7. Biometric data is highly sensitive. Face consent, embeddings, attendance data, audit records, retention, and deletion must follow the previously accepted privacy requirements.
8. Accepted recovery objectives are RPO no greater than 15 minutes and RTO no greater than 4 hours. The accepted backup design target is one full backup daily and incremental backups every 15 minutes, with a restore exercise at least quarterly.
9. The 99.5% cloud availability objective is a design target, not a guarantee until an operational service and monitoring arrangements exist.

## 4. Current repository baseline

The review was performed against repository branch main at commit 6b727e71fe810b3cd096626c2e2e9d51744a4bb1.

### 4.1 Existing runtime behavior

- backend/main.py defines a FastAPI application and an application lifespan function.
- The lifespan function creates FaceRecognizer during application startup and stores it in app.state.
- FaceRecognizer initialization loads a root-level students_embeddings.pkl file and initializes the InsightFace buffalo_l model.
- If the required pickle file or model initialization fails, the lifespan does not reach yield; application startup can fail rather than leaving the general API available in a degraded state.
- The current /api/health endpoint combines database connectivity and AI recognizer availability in one response. Separate liveness, readiness, and AI-readiness checks do not yet exist.
- The current application exposes /, /api/health, and /api/recognize. A complete production API surface and authentication are not yet implemented.

### 4.2 Database and files

- backend/database.py defaults to a SQLite database at the project root.
- DATABASE_URL can override the default connection URL.
- SQLite foreign-key enforcement is enabled by a connection event.
- Alembic migrations are present and the current migration head is e24deb8c7079.
- The current recognition implementation uses pickle.load. The Python documentation explicitly warns that unpickling untrusted or tampered data can execute code. The prototype pickle workflow must not be carried into production as a general data-exchange or trusted-storage mechanism.
- The repository ignore rules exclude database files, pickle files, local datasets, backups, ONNX model files, and the local InsightFace model directory. Those artifacts are therefore not part of a normal Git deployment.

### 4.3 Missing deployment foundations

The reviewed repository does not yet contain:
- Dockerfile or Compose configuration.
- A pinned backend dependency manifest such as requirements.txt or an equivalent lock-based project definition.
- .env.example.
- Frontend source or build output.
- Automated database backup and restore scripts.
- Structured production logging configuration.
- Metrics and alerting configuration.
- Separate liveness/readiness endpoints.
- Deployment and migration automation.

These are implementation gaps, not evidence that the architecture is impossible.

## 5. Runtime environments

Each environment must have its own configuration, credentials, data stores, and access policy. Data and secrets must never be copied between environments without an approved process.

| Environment | Purpose | Data | Runtime expectation |
|---|---|---|---|
| Development | Developer work on local machines | Synthetic or explicitly approved local test data | Existing Windows/Python virtual environment can continue initially; frontend dev server will be added later |
| CI / Automated Test | Repeatable automated validation | Ephemeral test database and fixtures | Clean environment, deterministic dependencies, mocked AI for ordinary unit tests |
| Staging | Production-like release validation | Synthetic or sanitized data; no live biometric records by default | Same logical deployment topology and configuration shape as production |
| Production / Pilot | Live institutional operation for the controlled first pilot | Real institutional records under approved privacy controls | One on-premises active host, cold spare, TLS, persistent storage, private data network, monitoring, encrypted off-site backup, restricted administration, tested recovery |

Development, staging, and production must not share database credentials, signing keys, session secrets, storage buckets, or administrative accounts.

The staging environment must not become an informal copy of production. Any sanitized dataset must have a documented owner, purpose, transformation method, and deletion schedule.

## 6. Target deployment topology

The logical request path is:

1. Browser or approved attendance device connects over HTTPS.
2. Reverse proxy terminates TLS and routes requests.
3. Web static assets are served by the selected static hosting/proxy arrangement once the frontend exists.
4. API requests are routed to FastAPI.
5. FastAPI performs identity, authorization, tenant isolation, validation, and business logic.
6. Backend infrastructure accesses the configured database and approved persistent storage.
7. External providers, background jobs, and notification workers are added only when their implementation and contracts are ready.

### Network zones

| Zone | Components | Exposure |
|---|---|---|
| Public edge | HTTPS reverse proxy | Public HTTPS only |
| Application network | FastAPI and future internal workers | Private network; no direct public application port |
| Data network | Database and persistent storage | Private access from authorized application processes only |
| Operations network | Administrative access, backup and monitoring control | Restricted to authorized operators and management paths |

Rules:
- Only the HTTPS edge is publicly exposed in production. HTTP may be used only to redirect to HTTPS where required.
- Database ports must not be exposed to the public internet.
- API application ports must be reachable only through the approved proxy or trusted internal network.
- Attendance devices must authenticate as approved devices; network location alone does not establish trust.
- Administrative access must use restricted management access and strong authentication.
- Cloud and on-premises deployments must preserve the same logical trust boundaries.

## 7. Deployment units

| Unit | Responsibility | Current state |
|---|---|---|
| Web frontend | React static assets and browser application | Planned; no frontend code in repository |
| Reverse proxy / TLS edge | HTTPS termination, routing, security headers, request limits | Architecture component only |
| FastAPI application | Modular Monolith API and business modules | Exists as a prototype |
| AI inference runtime | Face model loading and inference | Current prototype loads it in FastAPI; target pilot uses a separate private process on the same host |
| Database | Transactional application records | PostgreSQL 18.7 selected for pilot; SQLite retained for prototype/local development |
| Persistent model artifacts | Approved model files and runtime cache | Versioned, integrity-checked persistent storage on the pilot host |
| File/object storage | Future reports, uploads, controlled exports | Not implemented |
| Background worker | Future outbox, notifications, and long-running tasks | Designed logically; not implemented as a separate runtime |
| Backup destination | Encrypted local and off-site backup repositories | Not implemented; pgBackRest selected for implementation |

### AI runtime boundary

The current prototype loads the face model inside the FastAPI process during application startup. The approved pilot target changes this boundary:

- Run the inference engine as a separate private process/container on the same on-premises host and Docker Compose network.
- Keep identity, consent, authorization, attendance rules, and all domain workflows inside the FastAPI Modular Monolith. The separate process is an inference runtime boundary, not a move to Microservices.
- Do not publish the inference process port to the campus or public network. Only the FastAPI application may call it.
- Keep model files in a persistent, versioned, integrity-checked model-artifact path. Do not download model artifacts on every restart.
- Start with CPU inference. Add GPU acceleration only if measured pilot load tests fail the agreed latency/throughput requirements and a supported driver/runtime combination is validated.
- Keep the FastAPI process independent of AI initialization. AI unavailability must mark only the biometric capability as degraded; unrelated API functions must remain available when their own dependencies are healthy.
- Start with one FastAPI application process and one AI inference process. Increase process counts only after memory and concurrency measurements.

The prototype may temporarily retain in-process AI while the new boundary is implemented. The production/pilot release must pass failure-isolation, startup, memory, and concurrency tests before go-live.

## 8. Database and persistent storage

### 8.1 Database decision

PostgreSQL 18.7 is the selected database baseline for the controlled pilot and the first production release. PostgreSQL 18.7 was the current 18.x maintenance release at the decision date and receives upstream support through November 14, 2030. PostgreSQL 19.0 was released only on November 19, 2026; it is deliberately not selected for the first pilot because the project should validate on a mature supported major before adopting a newly released major.

At implementation time, install the latest available security/bug-fix minor release in the PostgreSQL 18 major line, pin its image/package version, and record the exact version in the deployment manifest. Major-version changes require a separate tested upgrade decision.

SQLite remains approved only for the existing prototype and isolated local/test workflows. It is not the pilot production database.

SQLite serializes write transactions: only one writer can write to a database file at a time. WAL mode improves reader/writer concurrency, but WAL requires all database processes to be on the same host and does not work over a network filesystem. Therefore:
- Do not place a WAL-mode SQLite database on NFS or another network filesystem.
- Do not mount one SQLite file as a shared multi-host database.
- Do not use SQLite for the live multi-user institutional pilot.
- Migrate existing prototype records to PostgreSQL through a controlled, reviewed, auditable migration process; do not copy the live SQLite file as the production database.
- Keep Alembic as the schema migration system and validate every migration against PostgreSQL, not SQLite alone.

The first pilot uses one PostgreSQL instance with persistent local storage on the active host. No database replica/HA cluster is introduced at pilot stage; the cold-spare host and tested restore process address host failure. This is a deliberate single-node availability trade-off, not an HA claim.

### 8.2 Persistence rules

- Database files must live outside an ephemeral container writable layer.
- User uploads, approved exports, and generated reports must use a defined persistent storage path or an approved object-storage service.
- Model artifacts and caches must be versioned and integrity-checked.
- Personal biometric embeddings must remain under the approved protected data store and access controls.
- Do not package student records, database files, backups, face images, embeddings, or credentials inside application images.
- Apply encryption at rest and access restrictions to database files, biometric records, uploads, and backups.
- Retention and deletion rules apply to replicas, exports, temporary files, and backup expiry as well as the primary database.

Use Docker volumes or tightly controlled bind mounts for persistent database, model, and file paths. Persistent data must outlive an individual container and must be included in backup and restore procedures. The live PostgreSQL volume must reside on approved persistent local storage and must not be shared as a network filesystem database volume.

### 8.3 Prototype pickle blocker

The existing pickle-based enrollment artifact is a prototype dependency. Python's official documentation warns never to unpickle data that may be untrusted or tampered with because a malicious pickle can execute code.

Before production:
- Remove the pickle artifact as a production source of student identity or biometric records.
- Use the approved database/data-access design and a validated, versioned representation.
- Treat any legacy migration as a controlled, one-time operation using trusted source files, integrity checks, access restrictions, and audit evidence.
- Never commit biometric pickle files or real student data to Git.

## 9. Configuration and secret management

Configuration is separated into:
- Non-secret settings: environment name, log level, public base URL, API prefix, feature switches, storage paths, allowed origins, and operational timeouts.
- Secrets: database credentials, cookie/session signing keys, email/SMS credentials, encryption keys, service tokens, and private certificates.

Rules:
1. Local .env files may be used for developer convenience and must remain ignored by Git.
2. Commit only a .env.example containing safe placeholders and descriptions.
3. For the on-premises Compose pilot, production secrets are stored in root-owned, permission-restricted files outside the Git checkout and mounted read-only using Compose secrets. Encrypt the host/backup storage and keep key recovery material separate. A managed secrets service may replace this when cloud deployment is selected.
4. Keep secrets out of Compose YAML, image layers, build arguments, and committed environment files. Use environment files only for non-secret configuration; never print credential-bearing values.
5. Use different secrets for every environment.
6. Scope each credential to the minimum required service and permission.
7. Define rotation, revocation, ownership, and incident procedures.
8. Validate required configuration at startup and fail closed when a required security setting is missing.
9. Never print secrets or full credential-bearing connection strings in logs or error messages.

## 10. Startup, readiness, and health checks

The current combined /api/health check is insufficient as the only production health interface.

Target health model:

| Check | Purpose | Required behavior |
|---|---|---|
| Liveness | Is the application process alive and able to respond? | Must not depend on every external service |
| Readiness | Can this instance safely accept its required API workload? | Checks required dependencies, including database connectivity |
| AI readiness | Is the recognition capability initialized and usable? | Report independently from general API health |
| Dependency health | Is a named external or internal dependency available? | Keep details private to operations |

Health endpoints must not disclose database credentials, file paths, model internals, stack traces, secret values, or tenant information to public callers.

### Startup sequence

1. Load and validate non-secret configuration and secret references.
2. Verify required runtime files and application version.
3. Apply database migrations through a one-time deployment step, not independently from every application worker.
4. Establish database connectivity.
5. Initialize required application modules.
6. Start/verify the private AI inference process independently and publish its readiness separately.
7. Mark the general API ready when its required API dependencies are available; do not block general readiness solely on AI inference.
8. Register the API instance with the proxy/load balancer.

### Shutdown and restart

- Stop accepting new traffic before terminating an instance.
- Allow in-flight requests to complete within a configured grace period.
- Close database sessions and connections cleanly.
- Release camera/device resources and background tasks safely.
- Let the process supervisor restart failed processes with bounded backoff.
- Emit startup, shutdown, readiness transition, and restart events without exposing sensitive data.

## 11. Build, release, and migration strategy

Approved release pipeline:
1. Commit source to GitHub.
2. Use GitHub Actions for CI: formatting, linting, type checks, security/dependency checks, and automated tests.
3. Build immutable, versioned frontend/backend/AI artifacts and record their digests.
4. Promote the same tested artifact to staging; do not rebuild different code for production.
5. Run integration, smoke, security, migration, restore, and operational checks in staging.
6. Require an explicit human release approval before production.
7. Verify a recent backup and the ability to restore it.
8. Apply production migrations once as a controlled job.
9. Deploy the approved immutable artifact to the on-premises host.
10. Verify liveness, readiness, AI readiness, API smoke tests, backup status, and operational metrics.
11. Monitor the release; use a tested rollback or forward-fix procedure.

A commit to main must not automatically deploy to production. The first pilot uses a controlled maintenance window and manual release approval.

### Migration rules

- Alembic remains the schema migration tool.
- Migrations must be reviewed and tested against a copy or safe fixture of the target database.
- A migration must run once per deployment, not once per Uvicorn worker.
- Take and verify a consistent backup before risky schema changes.
- Prefer backward-compatible expand/contract migrations where multiple application versions may overlap.
- Do not assume a schema downgrade is safe if it would destroy data.
- Define a forward-fix or restore plan before applying an irreversible migration.

### Rollout model

For an initial single-node controlled pilot, a maintenance-window deployment with a verified backup, health checks, and a documented rollback/restore process is acceptable. Blue-green or rolling deployment can be considered after the database and shared-state architecture support multiple instances.

## 12. Backup and disaster recovery

The accepted targets are:

| Objective | Target |
|---|---|
| Recovery Point Objective (RPO) | At most 15 minutes of data loss |
| Recovery Time Objective (RTO) | At most 4 hours to restore service |
| Full backup | Daily |
| Incremental backup | Every 15 minutes |
| Restore exercise | At least quarterly |

Implementation decision: use pgBackRest for PostgreSQL backups, repository encryption, WAL archiving, backup verification, retention, and restore operations.

Operational requirements:
- Run a daily full backup and an incremental backup every 15 minutes, preserving the previously accepted schedule.
- Enable continuous WAL archiving to support point-in-time recovery between base/incremental backup points.
- Keep one encrypted repository on a separate local physical disk for fast local recovery and a second encrypted repository in an S3-compatible off-site object store for site-loss recovery.
- Use pgBackRest client-side repository encryption; keep the encryption passphrase/recovery material outside the backup repositories and under separate administrator control.
- Store backups separately from the primary application host and primary database failure domain.
- Restrict backup read, write, deletion, and key access.
- Monitor backup success, age, size anomalies, and storage capacity.
- Keep backup manifests, timestamps, checksums, schema version, and software version.
- Include all data required to restore the service: database, approved files, encryption key recovery material, and compatible model/version metadata.
- Define retention and legal-hold handling; do not assume backups are exempt from privacy obligations.
- Test restoration to an isolated environment and verify database integrity, migration compatibility, application readiness, and representative business workflows.
- Record restore duration and measured recovery point; do not claim RPO/RTO compliance without evidence.

A remote backup target and a tested network path are mandatory for certifying the 15-minute RPO. When off-site connectivity is interrupted, local backups may continue, but the system must alert on the remote-repository lag; the RPO target cannot be claimed during an unmeasured or extended off-site replication outage. The pilot must prove remote backup freshness under real campus connectivity.

Keep a cold-spare host at the institution with the approved OS and deployment prerequisites prepared. Restore service on this spare during quarterly recovery exercises and demonstrate the four-hour RTO. Without the spare and a timed recovery test, the RTO target is not proven.

For any remaining SQLite prototype data, use a database-consistent backup method and account for journal/WAL state. Do not rely on an ad hoc copy of a live database file as the sole backup process.

## 13. Logging, monitoring, and alerting

### Structured logging

Use structured logs with:
- UTC timestamp.
- Environment and application version.
- Service/module name.
- Severity.
- Request/correlation ID.
- Operation or route identifier.
- Duration and outcome.
- Safe error category.

Never log:
- Passwords, one-time codes, session tokens, API keys, connection strings, or secret values.
- Face images, raw embeddings, biometric payloads, or unnecessary student personal data.
- Full request bodies by default.
- Sensitive file paths or internal infrastructure details in public error responses.

### Operational metrics

Monitor at minimum:
- API request rate, latency, and error rate.
- Process restarts and startup duration.
- CPU, memory, disk space, and file-system health.
- Database availability, connection behavior, query latency, lock/contention indicators, and backup age.
- AI initialization status, inference latency, error rate, and memory consumption.
- Offline synchronization backlog and oldest pending event when that subsystem is deployed.
- Device connectivity and last successful communication.
- Notification/outbox backlog and retry failures when implemented.
- Certificate expiry and external provider failures where relevant.

### Alerts

Alerts should cover service unavailability, sustained high error rate, database failure, disk exhaustion, failed or stale backups, recovery objective risk, abnormal biometric service degradation, and unexpected device synchronization delay.

Monitoring decision: use self-hosted Prometheus for metrics and Grafana for dashboards/alerts on the pilot's restricted operations network. Emit structured JSON application logs to stdout/stderr and collect them through the host's journald/log-rotation facility. Do not add Loki or an external monitoring SaaS to the pilot unless measured log volume or operational requirements justify it.

Keep security/audit events in the application's protected audit store, separate from operational logs. Apply the approved data-retention schedule and ensure log rotation does not erase required audit evidence.

## 14. Scaling and capacity constraints

- Do not choose production CPU, RAM, GPU, storage, or worker counts from estimates alone.
- Benchmark representative recognition requests and concurrent camera/device traffic.
- Start the pilot with one FastAPI process and one private AI inference process. The AI process is separated specifically to prevent model startup/memory from taking down the general API.
- Use CPU inference first. Add GPU only if a reproducible load test at the approved peak camera/device concurrency fails the acceptance thresholds; validate GPU driver and container-runtime compatibility before procurement.
- Every additional API worker or AI process increases memory and CPU consumption; scale only after measurement.
- SQLite write serialization is a hard constraint for concurrent writes; increasing API worker count does not remove the database write limitation.
- Horizontal API scaling requires a production database topology that supports it, centralized/shared persistent storage where needed, consistent session handling, and explicitly designed background-task ownership.
- Capacity objectives previously recorded are design targets and must be validated through load tests before production sizing or service-level claims.

## 15. Cloud and on-premises deployment patterns

The same logical application and release artifact should be usable in both deployment models, with environment-specific configuration and approved infrastructure adapters.

### Cloud-hosted pattern
- Managed or secured compute for the reverse proxy and API.
- Managed database may be evaluated after database selection.
- Encrypted persistent/object storage.
- Independent backup destination.
- Centralized logs, metrics, and alerting.
- Region, provider, residency, and legal requirements must be reviewed before provider selection.

### Institution-hosted pattern
- Institution-controlled Linux server or approved virtualized infrastructure.
- Local HTTPS reverse proxy.
- Private application and database network.
- Persistent storage on approved local storage.
- Encrypted off-host backups, ideally outside the primary server failure domain.
- Controlled administrative access and documented patching.
- Local network reachability for approved attendance devices.

The first pilot deployment model is decided: on-premises at the institution's Al-Arda campus. The active system serves the campus LAN over HTTPS and does not depend on internet access for local browser-to-API traffic. Internet connectivity remains necessary for off-site backup replication, updates, and external notification providers.

Cloud hosting remains the future deployment target for multi-institution expansion after the pilot proves the application, tenancy controls, operating model, and database migration. This is not a hybrid application runtime; only encrypted backups are copied off-site during the pilot.

## 16. Recommended implementation sequence

Implementation order following this approved architecture:
1. Add reproducible backend dependency manifests and safe example configuration.
2. Define typed settings and environment validation.
3. Implement liveness, readiness, and independent AI-readiness endpoints.
4. Replace the production pickle dependency with PostgreSQL-backed biometric records and a validated model-artifact loading process.
5. Implement the private AI inference process boundary.
6. Complete the Alembic migration and test the schema against PostgreSQL 18.
7. Build the React frontend, Nginx routing, and Docker Compose deployment.
8. Add structured logging, Prometheus metrics, Grafana dashboards, and alerting.
9. Implement pgBackRest local/off-site repositories and WAL archiving.
10. Prepare the cold-spare host and complete a timed restore drill.
11. Complete security, privacy, legal, and campus network reviews.
12. Run capacity tests for the pilot camera/device profile and complete the release gates.
13. Deploy the controlled pilot only after all gates pass.

## 17. Risks and mitigations

| Risk | Impact | Required mitigation |
|---|---|---|
| SQLite used as a shared multi-host datastore | Locking, unsupported network WAL behavior, data risk | Keep it single-host only or select a production database |
| AI initialization blocks API startup | Unrelated modules may become unavailable | Separate AI readiness from core API readiness |
| Multiple workers load duplicate model copies | Memory exhaustion and unstable restarts | Benchmark; limit worker count until validated |
| Pickle deserialization | Arbitrary code execution from tampered input | Remove pickle as a production data format |
| Database stored in ephemeral container layer | Data loss during container replacement | Persistent storage and restore tests |
| Secrets embedded in images or repository | Credential compromise | Secret manager/platform injection and scanning |
| Backups on same host only | Failure destroys primary and backup | Separate failure domain and restore exercises |
| Migration runs in every worker | Startup race and schema conflicts | Dedicated one-time migration job |
| Production topology chosen before load test | Under-sized or over-complicated infrastructure | Benchmark and make provider/database decisions with evidence |
| Real biometric data in staging | Privacy exposure | Synthetic/sanitized data and access controls |

## 18. Final deployment decisions

The following choices are approved as the deployment baseline for HUD-02.5:

| Area | Final decision |
|---|---|
| First pilot hosting | On-premises at Al-Arda campus; campus-local traffic stays on the LAN |
| Future hosting | Cloud-hosted multi-institution deployment after pilot validation |
| Host OS | Ubuntu Server 26.04.1 LTS, amd64, minimal/server installation |
| Container runtime | Docker Engine with Docker Compose v2 |
| Orchestration | Single-host Compose for the pilot; Kubernetes is not approved/needed at this stage |
| Edge proxy | Nginx; only HTTPS is exposed to campus clients |
| Backend | Python + FastAPI Modular Monolith |
| Frontend | React static build served through the Nginx edge once implemented |
| AI | Separate private inference process/container on the same host; business rules remain in FastAPI |
| Inference compute | CPU-first; GPU only if measured capacity tests fail |
| Pilot/production database | PostgreSQL 18.7 baseline; use the latest tested 18.x maintenance release at install time |
| Prototype database | SQLite only for local prototype and isolated tests |
| File persistence | Protected persistent host storage, mounted into the relevant containers; never inside ephemeral image layers |
| Monitoring | Prometheus + Grafana, restricted to the operations network |
| Operational logs | Structured JSON to stdout/stderr, collected via journald with bounded rotation |
| Backup tool | pgBackRest with encrypted repositories and continuous WAL archiving |
| Backup destinations | Separate local physical-disk repository plus encrypted off-site S3-compatible repository |
| Release automation | GitHub Actions CI; immutable versioned artifacts; staging first; manual production approval |
| Recovery readiness | Cold-spare host at the institution; quarterly timed restore exercise |
| Secrets | Root-owned host files mounted read-only through Compose secrets; no production secrets in Git or image layers |

### 18.1 Deliberately deferred procurement/measurement details

These are not architecture indecisions. They require institution-specific evidence or procurement and must be closed before go-live:
- Exact server CPU/RAM/storage capacity: selected from a documented load test, including the approved peak number of cameras and device requests.
- GPU purchase: only if CPU-first load tests fail.
- S3-compatible backup provider and region: choose after legal/data-residency review, connectivity test, and cost/procurement review.
- Primary/secondary ISP and DNS/TLS certificate authority: choose after the campus network survey; the off-site backup path must demonstrate the 15-minute freshness target.
- Exact Docker image digests and package patch versions: pinned after reproducible build and compatibility tests.
- Future cloud provider and HA topology: a separate decision after the pilot.

The RPO/RTO values remain targets until backup freshness and a timed recovery drill demonstrate compliance. The 99.5% cloud availability target applies only to a future cloud service and is not promised by the single-host campus pilot.

## 19. Acceptance criteria

| ID | Acceptance criterion | Evidence required |
|---|---|---|
| DEP-01 | Environments use isolated configuration and credentials | Environment configuration review |
| DEP-02 | No secrets or biometric data are included in source or container images | Secret scan and artifact review |
| DEP-03 | Liveness, readiness, and AI readiness are independently observable | Endpoint tests |
| DEP-04 | Application restarts automatically and shuts down cleanly | Restart and shutdown tests |
| DEP-05 | Persistent data survives application/container replacement | Persistence test |
| DEP-06 | Database is not publicly reachable | Network/security scan |
| DEP-07 | PostgreSQL 18 migration, tenant isolation, and concurrent attendance writes meet pilot requirements | Migration evidence, isolation tests, and load-test report |
| DEP-08 | Database migration is a one-time controlled release step | Deployment pipeline evidence |
| DEP-09 | Backup cadence and encryption are automated | Backup job logs and encryption evidence |
| DEP-10 | Restore meets RPO/RTO targets | Timed restore exercise |
| DEP-11 | AI failure does not unnecessarily disable unrelated platform functions | Failure-injection test |
| DEP-12 | Production does not depend on untrusted pickle files | Code and artifact audit |
| DEP-13 | Same tested artifact is promoted to staging and production | Artifact digest and release record |
| DEP-14 | Cloud/on-premises deployment preserves approved trust boundaries | Deployment/security review |

No criterion is considered passed until the corresponding implementation test or operational evidence has been produced.

### Pilot go-live gates

The approved architecture does not authorize live rollout by itself. Before the institution uses real attendance records, all of the following must be evidenced:
- PostgreSQL migration, referential integrity, tenant isolation, and concurrent attendance-write tests pass.
- The app remains available for non-biometric workflows when the AI inference process is stopped or unavailable.
- The private AI process cannot be reached from campus clients or the public network.
- CPU-first performance tests pass for the agreed pilot camera/device workload; otherwise, the GPU decision is reopened with benchmark evidence.
- The database and file stores survive container replacement and host restart.
- Encrypted local and off-site backups run on schedule; the off-site repository remains within the 15-minute freshness target during the test window.
- A restore on the cold-spare host completes within four hours and verifies representative application workflows.
- Only the approved HTTPS ingress and restricted administration ports are reachable; database and internal AI ports remain private.
- Secrets scanning, privacy review, biometric-consent controls, and legal approval for live biometric processing are complete.
- Institution operations staff receive recovery, access, backup-monitoring, and incident-response instructions.

## 20. Related FigJam diagrams

The following diagrams are stored in the existing Hudoorak FigJam file:

- HUD-02.5 — On-Premises Pilot Application Topology (Reviewed v1.1) — approved reference for the pilot application request path.
- The earlier HUD-02.5 — Deployment Topology v1.0 is marked SUPERSEDED; it reflects the pre-decision in-process AI baseline. Use the Reviewed v1.1 application topology.
- HUD-02.5 — Environment Promotion Pipeline (Reviewed v1.1) — approved release flow.
- HUD-02.5 — Backup and Disaster Recovery — approved backup/restore flow.
- The original broad On-Premises Pilot Topology v1.0 is marked SUPERSEDED because its backup and file-storage edge labels visually overlapped. Use the Reviewed v1.1 application topology.
- The first Environment Promotion Pipeline draft is marked SUPERSEDED. Use Reviewed v1.1.

All three referenced final diagrams were rendered and visually checked. The v1.1 application topology has clear, non-overlapping paths for browser/device HTTPS, Nginx routing, FastAPI, AI inference, PostgreSQL, and persistent files.

FigJam file: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

## 21. References

- FastAPI deployment concepts: https://fastapi.tiangolo.com/deployment/concepts/
- FastAPI server workers and per-process memory considerations: https://fastapi.tiangolo.com/deployment/server-workers/
- Docker Compose production guidance: https://docs.docker.com/compose/how-tos/production/
- Docker volumes and persistent data: https://docs.docker.com/engine/storage/volumes/
- Docker Engine Ubuntu support and firewall considerations: https://docs.docker.com/engine/install/ubuntu/
- Ubuntu 26.04 LTS release notes and support lifecycle: https://documentation.ubuntu.com/release-notes/26.04/
- Nginx reverse proxy guide: https://docs.nginx.com/nginx/admin-guide/web-server/reverse-proxy/
- PostgreSQL version support policy: https://www.postgresql.org/support/versioning/
- PostgreSQL 18 backup and continuous archiving guide: https://www.postgresql.org/docs/18/backup.html
- pgBackRest user guide and repository encryption: https://pgbackrest.org/user-guide.html
- Prometheus monitoring architecture: https://prometheus.io/docs/introduction/overview/
- SQLite isolation and write serialization: https://www.sqlite.org/isolation.html
- SQLite WAL constraints: https://www.sqlite.org/wal.html
- Python pickle security warning: https://docs.python.org/3/library/pickle.html
- OWASP Secrets Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html

## 22. Document status

HUD-02.5 is complete and accepted as an architecture baseline under ADR-HUD-002-003. The deployment decisions, target topology, environment strategy, database selection, AI process boundary, backup approach, monitoring baseline, release process, and go-live gates are now recorded.

This acceptance is architectural only. Docker, PostgreSQL, Nginx, the AI inference process, GitHub Actions, Prometheus, Grafana, pgBackRest, backup destinations, cold-spare host, and restore automation have not yet been installed or operationally tested. The future implementation phases must produce the evidence defined in the acceptance criteria before live deployment.

The remaining provider, host-sizing, ISP, certificate, and package-patch details are deliberately deferred to procurement and evidence-based implementation gates as specified in Section 18.1.
