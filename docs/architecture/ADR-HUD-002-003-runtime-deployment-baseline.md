# ADR-HUD-002-003 — Runtime and Deployment Baseline

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Decision ID | ADR-HUD-002-003 |
| Phase | HUD-02 — Engineering Architecture |
| Work item | HUD-02.5 |
| Version | 1.0 |
| Status | ACCEPTED |
| Decision date | 2026-12-11 |
| Related decisions | ADR-HUD-002-001, ADR-HUD-002-002 |
| Related specification | HUD-02.5 — Runtime & Deployment Architecture |

## 1. Context

The existing Hudoorak repository is a Python/FastAPI prototype using SQLite, Alembic, and an InsightFace model loaded inside the FastAPI process. The first live pilot is limited to one campus at the Human Development College, Omdurman Islamic University, Al-Arda campus, with fewer than 1,000 students. The product must preserve a path to later cloud-hosted, multi-institution operation.

The deployment must protect highly sensitive attendance and biometric data, continue local campus workflows when external internet connectivity is unavailable, and provide a verifiable backup/recovery path.

## 2. Decisions

### 2.1 Hosting model

- The first institutional pilot will be hosted on-premises at Al-Arda campus.
- Browser and approved attendance-device traffic will reach the service over the campus LAN using HTTPS.
- The pilot application runtime will not depend on a cloud API for core local attendance processing.
- Encrypted backups will be replicated to an off-site S3-compatible repository.
- Cloud-hosted multi-institution deployment remains a later target after the pilot validates the application, tenant isolation, database, and operating procedures.

This is an on-premises application deployment with off-site backup, not a hybrid active application runtime.

### 2.2 Host operating system

Use Ubuntu Server 26.04.1 LTS, amd64, in a minimal server installation with security updates enabled. The standard security-maintenance horizon is through May 2031. Docker Engine documents support for Ubuntu 26.04.

### 2.3 Containerization and orchestration

- Use Docker Engine and the Docker Compose v2 plugin.
- Use one controlled Docker Compose project on a single active campus host for the pilot.
- Do not introduce Kubernetes for the initial pilot.
- Persist the database, model artifacts, and approved files outside container writable layers.
- Run application containers as non-root where supported, avoid mounting the Docker socket, use read-only mounts where practical, set resource limits, and pin approved image digests.
- Keep internal services on a private Compose network; do not publish database or AI inference ports to campus clients or the public internet.

### 2.4 Network edge

Use Nginx as the reverse proxy and TLS edge.

- Expose HTTPS to campus clients.
- Serve the React static build through the edge when implemented.
- Route API requests to FastAPI under the versioned API path.
- Keep FastAPI, PostgreSQL, AI inference, and backup endpoints private.
- Use an institution-controlled DNS name and a certificate issued by a trusted public or institutional CA.
- Restrict administrative access to approved management networks.
- Verify firewall behavior after Docker port publishing; Docker documents that published container ports can bypass UFW/firewalld expectations unless host firewall rules are configured correctly.

### 2.5 Backend and AI runtime

- Keep Python + FastAPI as a Modular Monolith, consistent with ADR-HUD-002-001.
- Keep authentication, consent, authorization, tenant isolation, attendance rules, and business workflows inside the FastAPI application.
- Run face inference as a separate private process/container on the same host and private Compose network.
- Do not expose the AI inference port outside the private application network.
- The separate inference process is a runtime isolation boundary, not an adoption of Microservices for business modules.
- Start with one FastAPI process and one AI inference process.
- Start CPU-first. Add GPU only if representative camera/device load tests fail agreed performance criteria and a supported driver/container runtime has been validated.
- AI unavailability must not prevent unrelated non-biometric API functionality from starting or remaining available.

### 2.6 Database

- Select PostgreSQL 18.7 as the pilot/first production database baseline.
- At implementation time, use the latest tested maintenance release in the PostgreSQL 18 major line and pin the exact package/image version.
- PostgreSQL 19.0, released on 2026-11-19, is not selected for the first pilot because it is a newly released major version and has not yet been validated by this project.
- Keep SQLite for the existing prototype and isolated local/test workflows only.
- Migrate prototype records through a controlled, auditable process using Alembic and PostgreSQL-targeted tests.
- Use one PostgreSQL instance on persistent local storage for the pilot. Do not introduce database clustering/replication until operational evidence and availability needs justify it.

### 2.7 Persistent application files

- Use protected persistent host storage mounted into the containers.
- Do not bake databases, uploads, reports, biometric records, model artifacts, or credentials into container images.
- Version and integrity-check model artifacts.
- Apply privacy retention/deletion controls to primary files, exports, replicas, temporary files, and backups.

### 2.8 Monitoring and logs

- Use Prometheus for metrics and Grafana for dashboards/alerts on a restricted operations network.
- Emit structured JSON application logs to stdout/stderr and collect them through host journald/log rotation.
- Keep security/audit events in the protected application audit store, separate from operational logs.
- Do not add Loki or an external monitoring SaaS to the pilot unless measured need justifies the extra operational dependency.

### 2.9 Backup and recovery

Use pgBackRest with:
- Daily full backup.
- Incremental backup every 15 minutes.
- Continuous PostgreSQL WAL archiving for point-in-time recovery.
- One encrypted local repository on a separate physical disk.
- One encrypted off-site S3-compatible repository.
- Client-side repository encryption and separately protected recovery keys.
- Backup age/lag monitoring and alerts.
- Quarterly restore exercises.

Retain the previously accepted objectives:
- RPO no greater than 15 minutes.
- RTO no greater than 4 hours.

The RPO is not considered achieved merely because a job is scheduled. It must be demonstrated by remote repository freshness and restore evidence. A prolonged outage of the off-site path can violate the RPO; the pilot must validate campus connectivity or provide an independent backup path before certifying the target.

Keep a cold-spare host at the institution with the approved OS and deployment prerequisites prepared. A timed quarterly recovery exercise must restore service on this spare within four hours.

### 2.10 Release and deployment pipeline

- Use GitHub Actions for CI checks, tests, and repeatable artifact builds.
- Promote the same immutable, versioned artifact from staging to production.
- Record artifact digests.
- Require human approval before production deployment.
- A commit to main must not automatically deploy to the live campus host.
- Run Alembic migrations once as a controlled deployment step, never independently in every application worker.
- Use maintenance-window releases for the single-host pilot.

## 3. Intentionally deferred implementation details

The architecture is decided. The following details require institution-specific procurement or measurement and are not reasons to reopen the architecture:
- Exact CPU, RAM, disk capacity, and RAID selection: determined by a representative load test using the approved peak camera/device workload.
- GPU acquisition: only if CPU-first benchmarking fails.
- Specific S3-compatible provider, region, and account: chosen after data-residency/legal review, connectivity testing, and procurement.
- Primary/secondary ISP, institution DNS, and TLS certificate authority: chosen after a campus network survey; off-site backup freshness must be proven.
- Exact image digests and patch versions: pinned after reproducible build and compatibility validation.
- Future cloud provider and high-availability topology: separate decision after pilot evidence.

## 4. Consequences

### Positive
- Campus-local requests remain within the institutional LAN.
- Heavy face inference is isolated from general API startup and memory failure.
- PostgreSQL provides a production database foundation more appropriate for transactional attendance writes and future scaling than a shared SQLite file.
- One-host Compose keeps pilot operations manageable without introducing a cluster orchestrator.
- Off-site encrypted backups provide a path to recover from campus-site loss.
- The same application artifacts can be reused in a later cloud topology.

### Trade-offs and risks
- The single active host is a failure point; the cold-spare host and timed restore process are mandatory.
- The 15-minute RPO depends on off-site backup connectivity and verified repository freshness.
- PostgreSQL migration and backup administration introduce operational work compared with SQLite.
- CPU inference may not meet the target camera workload; GPU is a conditional capacity decision.
- On-premises operations require local patching, physical security, UPS/power planning, and responsible institutional operators.

## 5. Acceptance gates

The architecture is not a production-readiness claim. Before live attendance processing:
1. PostgreSQL migration and tenant isolation tests pass.
2. FastAPI remains available for non-biometric functions when AI inference is stopped.
3. AI inference is reachable only over the private runtime network.
4. CPU-first tests meet the approved concurrency and latency criteria, or the GPU exception is approved with evidence.
5. Persistent data survives container and host restart.
6. Local and off-site encrypted backups run and remain within the RPO target during validation.
7. Recovery on the cold-spare host completes within four hours.
8. Only approved HTTPS ingress and restricted management access are reachable.
9. Secrets, biometric privacy, legal, and consent reviews are complete.
10. Campus operators can monitor backups and execute the documented recovery procedure.

## 6. References

- Ubuntu 26.04 LTS release notes: https://documentation.ubuntu.com/release-notes/26.04/
- Docker Engine on Ubuntu: https://docs.docker.com/engine/install/ubuntu/
- Docker Compose production guidance: https://docs.docker.com/compose/how-tos/production/
- Nginx reverse proxy guide: https://docs.nginx.com/nginx/admin-guide/web-server/reverse-proxy/
- PostgreSQL versioning policy: https://www.postgresql.org/support/versioning/
- PostgreSQL 19 release announcement: https://www.postgresql.org/about/news/postgresql-19-released-3449/
- PostgreSQL 18 backup and continuous archiving: https://www.postgresql.org/docs/18/backup.html
- pgBackRest user guide: https://pgbackrest.org/user-guide.html
- Prometheus overview: https://prometheus.io/docs/introduction/overview/

## 7. Approval

Status: ACCEPTED — this ADR fixes the runtime and deployment architecture baseline for the controlled Hudoorak pilot.

Approval does not mean that the software, containers, database, backup destinations, monitoring, or production server have been installed or tested. Implementation evidence must satisfy the HUD-02.5 acceptance gates before live use.
