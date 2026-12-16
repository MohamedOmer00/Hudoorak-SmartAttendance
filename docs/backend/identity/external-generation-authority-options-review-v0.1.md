# External Deployment Generation Authority — Options Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Status | DESIGN REVIEW — PROVISIONAL RECOMMENDATION; OWNER DECISION REQUIRED |
| Prerequisite | HUD-BE-04.55 cross-cluster capability invalidation |
| Scope | Architecture comparison, risks, decision criteria and acceptance tests only |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Purpose and decision boundary

HUD-BE-04.55 verified logical restore, physical base-backup, PITR and sibling-clone database proofs in disposable PostgreSQL CI. The tests inject fresh per-copy generations from the test harness. They do not implement or prove a deployed external generation authority, production restore orchestration, an external ingress fence, independent infrastructure isolation or HA promotion policy.

This note compares two responsibility models:

1. **External Control Plane:** an independent service/control system owns deployment-incarnation state and coordinates restore/clone admission.
2. **Secrets Manager as the primary authority:** a managed secret store is treated as the source of the active deployment-generation value and related credentials.

These are architectural responsibilities, not vendor selections. A Control Plane may use a Secrets Manager/KMS as protected storage or cryptographic backing. The comparison therefore also evaluates a combined model.

This is design review only. It does not authorize production schema, DDL, grants, RLS, functions, runtime changes, secrets, cloud resources, restore hooks, network rules or deployment operations. Gate B remains OPEN. Existing PRs must remain Draft and unmerged.

## 2. Security objective and required invariants

The authority must provide an independent trust anchor for each deployment environment or clone. Its state must not be copied as ordinary data inside PostgreSQL backup media.

Required invariants:

- Every independently admitted environment has a distinct deployment identity and active generation.
- A restored or cloned destination cannot accept application traffic until it obtains and verifies its own generation.
- The source generation is never accepted merely because it exists in restored database rows, copied files, environment variables or application-supplied PostgreSQL settings.
- The generation is bound to the intended environment/clone identity and, where applicable, a restore-operation identifier.
- Generation changes are authenticated, authorized, auditable and protected against replay and rollback.
- Admission is fail-closed: unavailable authority, stale/ambiguous response, invalid signature, mismatched environment, incomplete preflight or failed ingress operation leaves the destination isolated.
- Generation rotation and capability invalidation are separate safeguards. A generation mismatch must reject old capabilities even if row deletion is incomplete; copied rows should also be removed or permanently rendered unusable as part of the reviewed restore procedure.
- Database credentials, service credentials, sessions, refresh tokens, pooler connections and worker state have their own lifecycle controls; a generation value alone does not rotate them.
- Ordinary same-lineage HA promotion must be distinguished from disaster recovery, logical restore and independent clone creation. The policy is still OPEN.

A generation should be treated as an opaque, unpredictable incarnation identifier or an authenticated monotonic epoch—not as a password or user-controlled request parameter. The final representation and validation protocol remain undecided.

## 3. Option A — Independent External Control Plane

### Responsibility model

An independently operated Control Plane exposes a narrowly scoped lifecycle API/workflow. It maintains the authoritative deployment/clone registry and controls transitions such as restore-requested, isolated, generation-issued, preflight-passed and admitted.

It authenticates the restore orchestrator using workload identity or another approved machine identity, validates that the caller may act on the specific environment, issues a fresh generation, records the transition and coordinates the actual ingress/admission mechanism. It may store signing keys or sensitive material in a Secrets Manager/KMS; those services are dependencies, not necessarily the lifecycle authority.

### Strengths

- Models the whole restore/clone lifecycle rather than only storing a value.
- Can bind generation issuance to environment identity, clone identity, restore operation, approvals and audit records.
- Can coordinate ingress closure, worker/pooler shutdown, credential rotation, preflight, retries and final admission.
- Can enforce idempotency and compare-and-set transitions across multiple infrastructure components.
- Can distinguish routine same-lineage HA promotion from a new independent deployment incarnation.
- Can support multiple hosting environments without coupling the policy to one database vendor.

### Risks and costs

- Highest design and operational burden: service availability, durable state, API authentication, authorization, audit, upgrades, backup and disaster recovery become security-critical.
- If hosted inside the same failure domain as the restored database or cluster, it is not truly independent and may be cloned or unavailable with the target.
- A compromised Control Plane or overly privileged orchestrator could authorize an unsafe admission.
- Split-brain, stale replicas, race conditions, duplicate restore requests and partial workflow failure require explicit state-machine and concurrency design.
- The Control Plane itself needs a recovery strategy that does not depend circularly on the database or environment it is admitting.
- A bespoke service may be disproportionate for the current pilot unless an existing platform/control-plane service can be reused.

## 4. Option B — Secrets Manager as the primary generation authority

### Responsibility model

A managed Secrets Manager stores the active generation value (or a protected generation manifest) separately from the PostgreSQL backup. A restore orchestrator authenticates to the service, obtains or rotates the destination generation, and writes the value to the protected destination-side gate through a narrowly scoped restore path.

The secret store provides protected storage, access policy, versioning and possibly rotation. It does not automatically provide the complete restore state machine or prove that application ingress is closed until every admission check passes.

### Strengths

- Usually less custom infrastructure than building a new lifecycle API.
- Provides a mature security boundary for sensitive values, identity-based access control, audit integration and managed key protection, depending on provider and configuration.
- Can separate the generation from the PostgreSQL backup and restrict read/write access to a restore identity.
- Fits well when Hudoorak already has an approved cloud platform and secrets service with suitable availability, regional and recovery properties.
- May also store destination-specific database and service credentials, supporting coordinated credential rotation.

### Risks and costs

- A secret store is fundamentally a secret distribution/management primitive, not necessarily a workflow authority. It does not inherently know whether restore preflight passed or whether the load balancer, pooler and workers are isolated.
- A mutable current-generation secret can create race and stale-cache problems. Version stages, replication delay, client caching and eventual consistency must be understood for the chosen provider.
- A caller with broad read/write access may retrieve or overwrite the active value; permissions must separate issuance, read/verification and unrelated secret administration.
- Secret rotation is not automatically equivalent to issuing a new deployment incarnation. The generation lifecycle must be explicitly modelled.
- A valid but old secret version may be replayed unless the protocol proves freshness and binds the value to the destination and restore operation.
- If the secret service, KMS key, identity provider or relevant region is unavailable, the destination must remain closed. This can extend recovery time.
- A provider-specific dependency may reduce portability and complicate on-premises deployments.
- It still requires a separate orchestrator and an actual ingress fence.

## 5. Comparative assessment

| Criterion | External Control Plane | Secrets Manager as primary authority |
|---|---|---|
| Owns restore lifecycle/state machine | Strong fit | Not native; requires separate orchestrator |
| Protected storage of secret material | Uses a backing store/KMS | Core capability |
| Environment/clone identity binding | Native design responsibility | Must be encoded by clients/workflow |
| Admission and ingress coordination | Can own/coordinate it | Not provided by secret storage alone |
| Idempotency and transition control | Can provide explicit API/state transitions | Must be implemented around secret operations |
| Auditability | Can record lifecycle events end-to-end | Records secret access/rotation; workflow context may be incomplete |
| Availability dependency | Adds a critical service and durable state | Adds a critical managed-service dependency |
| Operational complexity | Higher | Lower for storage; orchestration remains |
| Portability | Potentially higher, if designed neutrally | Provider-dependent |
| Risk of stale or replayed generation | Must be prevented by protocol/state machine | Must be prevented despite versioning/cache/replication behavior |
| Best role | Lifecycle authority and admission coordinator | Protected value/key storage and cryptographic support |

Neither option is safe if deployed in the same backup/restore trust boundary as the PostgreSQL copy, if its state can be rolled back with that copy, or if the destination is exposed before validation.

## 6. Provisional recommendation — composable responsibilities, not a vendor decision

**Preferred architecture for further design:** use an independent Control Plane (or an existing trusted platform lifecycle service) as the authority for deployment-incarnation state and restore/clone admission. Use a managed Secrets Manager/KMS as a protected backing service for signing material, credentials or generation material where appropriate.

This is not a recommendation to build a bespoke Control Plane immediately. First determine whether the eventual hosting platform already provides a trustworthy lifecycle/orchestration control plane. If it does, integrate with it rather than creating a parallel control plane.

Why this is preferred over Secrets Manager alone:

1. The unresolved problem is not simply storing a random value. It is deciding which environment is allowed to run, coordinating a multi-step restore transition, and keeping ingress closed until the entire preflight succeeds.
2. A secret store can protect and distribute values, but does not by itself prove that workers stopped, poolers reset, stale sessions were terminated, copied capabilities were invalidated or network ingress remained blocked.
3. Separating lifecycle authority from protected key/value storage reduces the temptation to overload a mutable secret version as a complete admission protocol.

**Decision status:** PROVISIONAL ONLY. The project owner has not approved this architecture. No vendor, cloud, region, topology, consistency guarantee, availability target, cost or implementation technology is selected. A Secrets-Manager-only design remains viable if an existing trusted orchestrator supplies the missing state machine and ingress controls.

## 7. Failure and threat analysis

| Failure / threat | Required response | Evidence required |
|---|---|---|
| Authority unavailable or times out | Fail closed; no cached old generation accepted for new admission | Timeout, DNS, TLS and service-outage tests |
| Stale replica/cache returns prior generation | Detect stale epoch/version or reject ambiguous response | Delayed replication/cache replay tests |
| Duplicate restore request | Idempotent result for same operation; no unintended second admission | Concurrent duplicate request test |
| Two restore workflows race | Compare-and-set / lease / fencing prevents both becoming active | Race and split-brain tests |
| Old signed manifest or secret version replayed | Reject using destination binding plus freshness/epoch/revocation check | Replay tests across restore generations |
| Control Plane or secret store compromised | Least privilege, separation of duties, revocation and audit | Negative IAM/role tests and incident exercise |
| Authority state restored from old backup | Independent recovery and anti-rollback validation | Restore authority from backup and stale-state test |
| KMS/seal key unavailable or deleted | Remain closed; documented recoverability path | Key outage/deletion simulation |
| Partial failure after generation issuance | Resume idempotently or abort while ingress remains closed | Fault injection after every state transition |
| Ingress closure fails or is bypassed | Admission must not proceed; verify at actual network boundary | External load balancer/firewall/service-mesh tests |
| Pooler/worker retains old sessions | Terminate/reset all stale processes and connections | PID/session inventory and pool reuse tests |
| Source and clone share credentials | Destination-specific credentials and explicit rotation policy | Credential non-reuse and revocation tests |
| Routine HA promotion misclassified as clone | Apply documented lineage policy | Primary/standby promotion and DR-restore matrix |

## 8. Proposed restore/clone admission protocol

The following is a candidate protocol to test in disposable infrastructure. It is not a production runbook.

1. Create a unique restore-operation ID and identify the source lineage, target environment and intended transition type.
2. Close and verify the destination ingress boundary before exposing the restored database to application clients.
3. Stop application workers, schedulers and poolers; terminate or account for all pre-existing database sessions.
4. Restore or clone PostgreSQL while the target remains isolated.
5. Authenticate the orchestrator to the external authority using a workload identity scoped to this target and operation.
6. Request a new generation using an idempotency key. The authority validates caller, target, operation type, approval and current lifecycle state.
7. Persist the new generation in the protected authority state and return an authenticated result bound to target environment, clone ID, operation ID and generation/epoch.
8. Apply the new generation to the destination through the narrowly scoped restore-only path; invalidate or remove all copied request capabilities.
9. Rotate destination database/service credentials when the target is an independent security environment. Do not reuse source credentials by default.
10. Restart application, pooler and worker processes from destination-only configuration.
11. Run admission preflight: authority state matches; generation is current; old capabilities are denied; new Bootstrap works; application cannot modify authority state; tenant scope is correct; no stale sessions remain; external ingress is still closed.
12. Open ingress only after every check succeeds and the authority records the admitted transition.
13. If any step fails or returns an ambiguous result, keep ingress closed and allow a safe, auditable retry or explicit abort.

The exact atomicity boundary between authority state, database gate and ingress control is a major design issue. The implementation must not assume a distributed transaction across these systems. It must instead use durable states, idempotent operations, fencing tokens and fail-closed reconciliation.

## 9. Acceptance-test catalogue — required before production design approval

These are acceptance obligations, not tests already implemented or passed.

### A. Authority identity and isolation

- A source environment and two independent clones receive distinct generations.
- A generation issued for clone A is rejected by clone B and the source.
- The generation is not recoverable solely from PostgreSQL backup media or copied application configuration.
- An application login, ordinary worker identity and tenant administrator cannot issue, rotate or overwrite generations.
- Only the authorized restore identity can request a transition for its permitted target.
- Every issuance/rotation/revocation is attributable to an authenticated principal and restore-operation ID.

### B. Freshness, replay and concurrency

- An old generation/manifest/version is rejected after rotation, including after rollback to an older database backup.
- A duplicate request with the same idempotency key returns the same safe result.
- Concurrent conflicting operations cannot both admit the same target.
- Out-of-order responses and delayed replicas/caches cannot reactivate an older generation.
- A generation response for the wrong target, clone, region or operation is rejected.
- A missing epoch, invalid signature, malformed response or unverifiable authority state fails closed.

### C. Availability and recovery

- Authority timeout, network partition, DNS/TLS failure, provider outage and KMS/seal outage keep ingress closed.
- Recovery of the authority from its own backup cannot roll its state backward without detection.
- Authority disaster recovery is possible without depending on the PostgreSQL target being admitted.
- Retry after failure at every protocol step is idempotent and does not leave an admitted-but-unverified target.
- Recovery-time impact is measured; no RTO claim is made until measured under an agreed outage model.

### D. Database, capability and process invalidation

- Copied pre-restore capabilities are denied even if rows remain.
- Copied capabilities are removed or permanently unusable after successful admission.
- A fresh Bootstrap after admission stores the destination's active generation.
- Application role cannot read/write generation state or assume the restore-only identity.
- All old database sessions, PgBouncer server connections, workers and schedulers are stopped or demonstrably reset.
- A stale source credential cannot authenticate to the independent clone after credential rotation.

### E. Real ingress and topology

- The test verifies the actual external load balancer, firewall, service mesh or platform admission boundary—not merely a database flag.
- A deliberately failed preflight cannot be bypassed by direct service IP, alternate hostname, worker queue, scheduled job or internal service route.
- Sibling clones run in independent containers/VMs and network/PID namespaces.
- HA promotion, physical PITR, logical restore and independent clone transitions each follow the intended generation policy.

### F. Audit and operational readiness

- Every transition records source/target identity, operation ID, actor/workload identity, previous/new epoch, outcome, timestamps and failure reason without logging secret material.
- Alerts detect prolonged isolation, repeated failures, stale generation attempts and unexpected authority changes.
- Operators have a reviewed recovery/abort procedure and separation of duties.
- The design is reviewed by Security, Database, Platform/Operations, Identity, Audit and Privacy.

## 10. Open decisions and required inputs

The following must remain OPEN until evidence is available:

1. Hosting model: managed cloud, self-hosted/on-premises or hybrid.
2. Whether an existing platform Control Plane can provide the lifecycle authority.
3. Secret manager/KMS provider, region, availability and recovery guarantees.
4. Authority state consistency model and anti-rollback mechanism.
5. Whether the authority returns an online-verifiable current epoch, a signed manifest with freshness proof, or another protocol.
6. Exact environment/clone identity and lineage model.
7. Routine same-lineage HA promotion versus restore/clone generation policy.
8. Ingress technology and the party authorized to open it.
9. Database/service credential rotation and user session/refresh-token invalidation policy.
10. Required recovery objectives, cost ceiling, audit retention and separation-of-duty model.

## 11. Exit criteria for this design review

This review may move to a vendor-neutral protocol specification only when:

- The owner accepts or rejects the provisional responsibility model.
- Hosting assumptions and existing platform capabilities are documented.
- Security approves the trust boundaries, workload identity and anti-rollback approach.
- Database and Operations approve the restore/HA transition matrix.
- The ingress owner and actual enforcement point are identified.
- Failure, replay, concurrency, authority recovery and partial-failure tests are specified with measurable pass/fail outcomes.

Passing these criteria does not itself authorize production implementation. Production changes require a separate explicit approval.

## 12. References

Project source:
- docs/backend/identity/HUD-BE-04.55-cross-cluster-capability-invalidation-design-v0.1.md
- docs/backend/identity/HUD-BE-04.54-capability-cleanup-retention-design-v0.1.md

External technical references:
- Kubernetes control-plane components and responsibilities: https://kubernetes.io/docs/concepts/overview/components/
- Kubernetes cluster architecture and HA deployment considerations: https://kubernetes.io/docs/concepts/architecture/
- HashiCorp Vault high-availability behavior: https://developer.hashicorp.com/vault/docs/internals/high-availability
- HashiCorp Vault seal/unseal and dependency/recovery considerations: https://developer.hashicorp.com/vault/docs/concepts/seal
- AWS Secrets Manager rotation behavior: https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html
- AWS Secrets Manager eventual-consistency considerations: https://docs.aws.amazon.com/secretsmanager/latest/userguide/troubleshoot.html

These vendor documents illustrate capabilities and failure modes; they do not select a provider for Hudoorak.

## 13. Final disposition

**Provisional recommendation, accepted as a design direction only:** an independent lifecycle Control Plane should own deployment-generation transitions and restore/clone admission; a Secrets Manager/KMS should provide protected storage or cryptographic services where appropriate. A Secrets-Manager-only option is acceptable only if a separate trusted orchestrator supplies the missing lifecycle, freshness, concurrency and ingress controls.

No vendor, cloud, schema, credential, generation format, restore hook, network policy or production operation has been selected or changed. No test in this catalogue is claimed as passed. Existing PRs remain Draft and unmerged. Gate B remains OPEN.


## 14. Owner decision record

**Decision: ACCEPTED — DESIGN DIRECTION ONLY**

The project owner explicitly accepted the provisional recommendation:

- An independent External Control Plane (or an existing trusted platform lifecycle service) is the intended authority for deployment-generation transitions and restore/clone admission.
- Secrets Manager/KMS may be used to protect secrets, signing material or cryptographic keys as appropriate.
- Provider, cloud platform, region, implementation technology, topology and detailed protocol remain deferred until the hosting model and existing platform capabilities are known.

**Approval boundary:** this acceptance authorizes continued architecture specification and design review only. It does not authorize implementation, provisioning, configuration, credentials, database/schema/permission changes, restore hooks, ingress/network changes, production deployment or operational use. Gate B remains OPEN. All related PRs remain Draft and unmerged.

**Next design work:** produce a vendor-neutral protocol/state-machine specification, including environment and clone identity, generation freshness and anti-rollback, workload identity and least privilege, idempotency/fencing, HA-versus-restore transition policy, ingress admission boundary, partial-failure recovery, audit events and measurable acceptance criteria. This work must not assume a cloud provider or production topology.
