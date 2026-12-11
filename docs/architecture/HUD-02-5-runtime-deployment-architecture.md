# HUD-02.5 — Runtime & Deployment Architecture Specification

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Work item | HUD-02.5 |
| Phase | HUD-02 — Engineering Architecture |
| Document version | 0.1 |
| Status | Engineering draft — review and decisions pending |
| Date | 2026-12-11 |
| Repository baseline reviewed | 6b727e71fe810b3cd096626c2e2e9d51744a4bb1 |
| Related decisions | ADR-HUD-002-001, ADR-HUD-002-002 |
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
4. SQLite is the prototype database. The production database decision remains deferred.
5. Physical separation of the AI engine remains deferred.
6. Cloud and on-premises operation are both product goals; the first pilot deployment model has not been selected.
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
| Production | Live institutional operation | Real institutional records under approved privacy controls | Persistent storage, TLS, monitoring, backup, restricted administration, tested recovery |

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
| AI runtime | Face model loading and inference | Currently loaded in the FastAPI process |
| Database | Transactional application records | SQLite prototype |
| Persistent model artifacts | Approved model files and runtime cache | Local runtime dependency; production placement not finalized |
| File/object storage | Future reports, uploads, controlled exports | Not implemented |
| Background worker | Future outbox, notifications, and long-running tasks | Designed logically; not implemented as a separate runtime |
| Backup destination | Encrypted backup copies separate from the primary failure domain | Not implemented |

### AI runtime boundary

The current application loads the face model during FastAPI startup. This is the factual baseline. It does not mean that permanent physical co-location of AI and API has been approved.

For the prototype and early controlled tests:
- Keep the current in-process arrangement unless a measured reason requires a change.
- Begin with one API process per host until model memory and inference concurrency are measured.
- Do not increase Uvicorn worker count blindly. Each worker is a separate process and may load its own model copy, increasing memory consumption.
- Provision approved model artifacts before application startup; do not rely on downloading model files on every production restart.
- Track model name, version, checksum, runtime version, and configuration.

Before production rollout, benchmark cold startup time, resident memory, inference latency, CPU/GPU behavior, and concurrent camera load. Revisit AI process isolation only after those measurements.

A failure of the AI subsystem should be represented as an AI capability degradation. The architecture should avoid making unrelated platform functions unavailable solely because model initialization failed. Recognition endpoints must return an explicit unavailable response while non-AI endpoints remain available when their own dependencies are healthy. The exact implementation belongs to the backend foundation and AI integration tasks.

## 8. Database and persistent storage

### 8.1 SQLite boundary

SQLite remains appropriate for the existing prototype and local development. It must not be treated as a shared multi-host production database by default.

SQLite serializes write transactions: only one writer can write to a database file at a time. WAL mode improves reader/writer concurrency, but WAL requires all database processes to be on the same host and does not work over a network filesystem.

Therefore:
- If SQLite is retained for a single-node test or pilot, keep the database on persistent local storage on that same host.
- Do not place a WAL-mode SQLite database on NFS or another network filesystem.
- Do not mount one SQLite file as a shared multi-host database for multiple API replicas.
- Do not scale the API horizontally while assuming SQLite file sharing is safe.
- Test actual concurrent attendance writes before deciding whether SQLite is adequate for any pilot.
- Select and validate the production database before a production go-live decision.

The production database engine, hosting location, high-availability topology, and migration plan remain open decisions. PostgreSQL may be evaluated as a candidate, but this document does not select it.

### 8.2 Persistence rules

- Database files must live outside an ephemeral container writable layer.
- User uploads, approved exports, and generated reports must use a defined persistent storage path or an approved object-storage service.
- Model artifacts and caches must be versioned and integrity-checked.
- Personal biometric embeddings must remain under the approved protected data store and access controls.
- Do not package student records, database files, backups, face images, embeddings, or credentials inside application images.
- Apply encryption at rest and access restrictions to database files, biometric records, uploads, and backups.
- Retention and deletion rules apply to replicas, exports, temporary files, and backup expiry as well as the primary database.

Docker volumes are one viable persistence mechanism if containers are adopted. A volume outlives an individual container, unlike data written only to the container writable layer. This is a packaging option, not an instruction to install Docker on the developer workstation now.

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
3. Production secrets must be injected by the deployment platform or a dedicated secrets manager; avoid embedding secrets in source code, container images, Docker build arguments, or Compose files.
4. Prefer controlled secret-file or secret-manager delivery where the platform supports it. Environment variables are a fallback for secrets only when no better mechanism is available and process/log exposure has been assessed.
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
6. Initialize or verify the AI runtime and report its status independently.
7. Mark the instance ready only when its required API dependencies are available.
8. Register the instance with the proxy/load balancer.

### Shutdown and restart

- Stop accepting new traffic before terminating an instance.
- Allow in-flight requests to complete within a configured grace period.
- Close database sessions and connections cleanly.
- Release camera/device resources and background tasks safely.
- Let the process supervisor restart failed processes with bounded backoff.
- Emit startup, shutdown, readiness transition, and restart events without exposing sensitive data.

## 11. Build, release, and migration strategy

Recommended pipeline:

1. Commit source to the repository.
2. Run formatting, linting, type checks, and automated tests.
3. Build versioned frontend and backend artifacts.
4. Record artifact version and checksum.
5. Deploy the same tested artifact to staging.
6. Apply staging database migrations and run smoke, integration, security, and recovery checks.
7. Obtain release approval.
8. Take/verify a pre-deployment backup.
9. Apply production migrations once as a controlled job.
10. Deploy the approved artifact.
11. Verify liveness, readiness, AI readiness, API smoke tests, and operational metrics.
12. Monitor the release and use the defined rollback or forward-fix procedure.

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

Operational requirements:
- Backups must be encrypted.
- Store backups separately from the primary application host and primary database failure domain.
- Restrict backup read, write, deletion, and key access.
- Monitor backup success, age, size anomalies, and storage capacity.
- Keep backup manifests, timestamps, checksums, schema version, and software version.
- Include all data required to restore the service: database, approved files, encryption key recovery material, and compatible model/version metadata.
- Define retention and legal-hold handling; do not assume backups are exempt from privacy obligations.
- Test restoration to an isolated environment and verify database integrity, migration compatibility, application readiness, and representative business workflows.
- Record restore duration and measured recovery point; do not claim RPO/RTO compliance without evidence.

For SQLite, use a database-consistent backup method and account for journal/WAL state. Do not rely on an ad hoc copy of a live database file as the sole backup process.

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

Monitoring provider and log-retention duration remain to be selected.

## 14. Scaling and capacity constraints

- Do not choose production CPU, RAM, GPU, storage, or worker counts from estimates alone.
- Benchmark representative recognition requests and concurrent camera/device traffic.
- Begin controlled prototype deployments with a single API process until AI model memory behavior is measured.
- Every additional API worker may require another copy of the model in process memory.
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

The first pilot's cloud/on-premises choice remains open. A hybrid deployment is not automatically assumed.

## 16. Recommended implementation sequence

1. Add reproducible dependency manifests and safe example configuration.
2. Define typed application settings and environment validation.
3. Separate liveness, readiness, and AI-readiness reporting.
4. Remove production dependency on pickle-based student data.
5. Define persistent data paths and backup-safe database access.
6. Add structured logging and request correlation.
7. Create a repeatable CI test/build pipeline.
8. Create a staging deployment and smoke checks.
9. Select and test the production database before live data migration.
10. Implement automated encrypted backups and perform restore drills.
11. Complete security, privacy, and legal readiness review.
12. Deploy the controlled pilot only after release gates pass.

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

## 18. Decisions and status

| Decision | Status |
|---|---|
| Modular Monolith and FastAPI | Approved by ADR-HUD-002-001 |
| React + TypeScript frontend direction | Approved by ADR-HUD-002-002 |
| SQLite for prototype | Approved |
| Production database engine/provider | Deferred |
| Physical AI service separation | Deferred |
| Cloud or on-premises for first pilot | Deferred |
| Linux-based server environment for production | Recommended; approval pending |
| Container packaging | Recommended; approval pending |
| Docker Compose for single-host staging/controlled pilot | Recommended; approval pending |
| Reverse proxy product | Deferred |
| Object/file storage provider | Deferred |
| Monitoring/logging provider | Deferred |
| GPU versus CPU production inference | Deferred pending benchmark |
| Backup targets and cadence | Previously accepted design targets; implementation pending |

## 19. Acceptance criteria

| ID | Acceptance criterion | Evidence required |
|---|---|---|
| DEP-01 | Environments use isolated configuration and credentials | Environment configuration review |
| DEP-02 | No secrets or biometric data are included in source or container images | Secret scan and artifact review |
| DEP-03 | Liveness, readiness, and AI readiness are independently observable | Endpoint tests |
| DEP-04 | Application restarts automatically and shuts down cleanly | Restart and shutdown tests |
| DEP-05 | Persistent data survives application/container replacement | Persistence test |
| DEP-06 | Database is not publicly reachable | Network/security scan |
| DEP-07 | Production database selection supports intended concurrency and tenancy | Architecture review and load test |
| DEP-08 | Database migration is a one-time controlled release step | Deployment pipeline evidence |
| DEP-09 | Backup cadence and encryption are automated | Backup job logs and encryption evidence |
| DEP-10 | Restore meets RPO/RTO targets | Timed restore exercise |
| DEP-11 | AI failure does not unnecessarily disable unrelated platform functions | Failure-injection test |
| DEP-12 | Production does not depend on untrusted pickle files | Code and artifact audit |
| DEP-13 | Same tested artifact is promoted to staging and production | Artifact digest and release record |
| DEP-14 | Cloud/on-premises deployment preserves approved trust boundaries | Deployment/security review |

No criterion is considered passed until the corresponding implementation test or operational evidence has been produced.

## 20. Related FigJam diagrams

The following diagrams are stored in the existing Hudoorak FigJam file:

- HUD-02.5 — Deployment Topology.
- HUD-02.5 — Environment Promotion Pipeline (Reviewed v1.1). The first draft is marked SUPERSEDED; use v1.1.
- HUD-02.5 — Backup and Disaster Recovery.

The deployment topology and backup/recovery diagrams were visually checked. The environment promotion flow was revised after the first visual review and the reviewed v1.1 version was checked.

FigJam file: https://www.figma.com/board/jkGakErjj7kCn0JNPeAFmI

## 21. References

- FastAPI deployment concepts: https://fastapi.tiangolo.com/deployment/concepts/
- FastAPI server workers and per-process memory considerations: https://fastapi.tiangolo.com/deployment/server-workers/
- Docker Compose production guidance: https://docs.docker.com/compose/how-tos/production/
- Docker volumes and persistent data: https://docs.docker.com/engine/storage/volumes/
- SQLite isolation and write serialization: https://www.sqlite.org/isolation.html
- SQLite WAL constraints: https://www.sqlite.org/wal.html
- Python pickle security warning: https://docs.python.org/3/library/pickle.html
- OWASP Secrets Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html

## 22. Document status

This is a complete engineering draft for HUD-02.5. It records the current repository facts, inherited approved requirements, recommended deployment baseline, and decisions still awaiting approval.

It is not a declaration that Docker, CI/CD, staging, production services, monitoring, backup jobs, or restore automation have been installed or tested. HUD-02.5 remains open until the design is reviewed, open choices are accepted or explicitly deferred, diagrams are checked, and the final version is committed.
