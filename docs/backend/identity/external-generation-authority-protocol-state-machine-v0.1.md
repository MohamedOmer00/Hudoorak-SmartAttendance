# External Generation Authority — Vendor-Neutral Protocol & State Machine

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Status | DESIGN SPECIFICATION — OWNER DIRECTION ACCEPTED; SECURITY / PLATFORM / DATABASE REVIEW REQUIRED |
| Parent decision | Independent Control Plane owns lifecycle authority; Secrets Manager/KMS may protect keys and secrets |
| Parent review | PR #29 — External generation authority options review |
| Scope | Protocol, identities, lifecycle, authorization, failure handling and acceptance criteria |
| Implementation status | NOT IMPLEMENTED |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Purpose

This specification defines a provider-neutral protocol for issuing and enforcing a fresh deployment generation when a PostgreSQL environment is restored, cloned or otherwise becomes an independent security environment.

It translates the accepted design direction into a testable lifecycle model:

- An independent External Control Plane (ECP), or an existing trusted platform lifecycle service, owns deployment-generation transitions and restore/clone admission.
- A Secrets Manager/KMS may protect signing keys, credentials and other secret material.
- A restored database is untrusted until it has a fresh destination-bound generation and passes admission checks.
- External ingress remains closed until the authority records successful admission.

This is a design specification, not an implementation plan or production runbook. It does not select a vendor, cloud, region, API framework, cryptographic library, database schema or production topology.

## 2. Authority and source basis

### 2.1 Accepted owner direction

The project owner accepted the responsibility model recorded in the options review:

1. An independent Control Plane (or existing trusted platform lifecycle service) owns lifecycle state and admission.
2. Secrets Manager/KMS may provide protected key/secret storage.
3. Provider and implementation selection remain deferred until hosting assumptions are known.

### 2.2 Existing project evidence and limitations

HUD-BE-04.55 established disposable PostgreSQL proofs for logical restore, physical base backup, PITR and sibling physical clones. The proof harness supplied per-copy generation values externally to copied data directories. It did not implement a deployed authority, real ingress fence, production restore orchestration, independent VM/container trust domains or HA promotion policy.

The fixture's deployment gate, generation column, restore operator and related privileges remain test-only constructs. This specification does not approve them as production schema or role names.

### 2.3 Normative language

MUST, MUST NOT, SHOULD, SHOULD NOT and MAY express protocol requirements. A SHOULD may be departed from only when the design record documents the reason and compensating control.

## 3. Goals and non-goals

### 3.1 Goals

- Distinguish an environment from its physical database lineage and each running deployment incarnation.
- Give every independent clone/restore destination a unique, externally issued generation.
- Prevent restored database contents from asserting their own authority.
- Prevent stale generation, signed-manifest replay and authority-state rollback.
- Make lifecycle transitions authenticated, authorized, auditable and idempotent.
- Keep ingress closed through partial failure, ambiguity and authority outage.
- Define a policy boundary between same-lineage HA promotion and independent restore/clone.
- Provide measurable acceptance tests suitable for disposable CI before any production proposal.

### 3.2 Non-goals

This document does not define production PostgreSQL DDL, roles, grants, RLS policies, functions or migrations; select capability cleanup TTL; implement user-session, refresh-token or password-reset policy; approve database credential rotation; select a hosting platform, cloud, Secrets Manager, KMS or Control Plane product; certify production RTO/RPO, HA, multi-region or disaster recovery; or authorize any live restore, clone, failover, network or ingress operation.

## 4. Terminology and identity model

The protocol MUST NOT overload one identifier to represent all identities.

| Identifier | Meaning | Lifecycle / rule |
|---|---|---|
| environment_id | Stable identity of a logical Hudoorak environment, e.g. production, staging or a named institution deployment | Created and owned by the external authority; not copied from PostgreSQL backup |
| lineage_id | Identity of database history/replication lineage | Provenance and transition classification; not a per-clone fence |
| instance_id | Identity of one provisioned runtime/database target | Unique per provisioned target |
| clone_id | Identity of an independently managed clone | Created by authority; never inferred from system_identifier |
| restore_operation_id | Unique ID for one restore/clone transition | Bound to request and idempotency key |
| generation_id | Opaque, unpredictable identifier for one admitted deployment incarnation | Issued by authority; not itself a password or signing key |
| authority_epoch | Monotonically increasing sequence for lifecycle transitions of a target | Authority-owned; freshness and anti-rollback |
| manifest_id | Identifier of one signed generation assertion | Unique; replay controlled by epoch, operation binding and current-state validation |
| workload_identity | Authenticated identity of a restore orchestrator, service or runtime | Issued by hosting identity system; never accepted from caller-supplied text alone |

### 4.1 Environment identity

environment_id MUST be generated and registered outside PostgreSQL. It MUST NOT be sourced solely from a restored database row, PostgreSQL system_identifier, copied filesystem/environment file, application-supplied GUC or HTTP header, hostname or reusable IP address.

The environment registry MUST define owner, purpose, security boundary, allowed platform/region, lifecycle state and authorized workload identities. Institution and branch identifiers remain application tenancy/business identities; they are not deployment environment identities.

### 4.2 Lineage versus instance identity

lineage_id describes database ancestry. A physical base backup and sibling copies may share PostgreSQL system_identifier; therefore that identifier MAY be recorded as diagnostic lineage evidence but MUST NOT be treated as unique instance_id, clone_id or generation.

A logical restore into a fresh cluster may have a different physical cluster identifier while containing copied application rows. Neither physical identifier alone nor copied application data establishes admission authority.

### 4.3 Clone identity

An independent clone MUST receive a new instance_id and clone_id from the authority before admission. It MUST be registered with its source environment/lineage, new target identity, intended purpose, owner, data classification, permitted network routes and workload identities.

A clone MUST NOT inherit production ingress, production workload identity or production credentials by default. The authority MUST reject a clone request without an intended security boundary and owner.

### 4.4 Generation and epoch

generation_id and authority_epoch solve different problems:

- generation_id is an opaque random incarnation identifier used to bind database capabilities/runtime state to the active incarnation.
- authority_epoch is a monotonically increasing authority-side version used to detect stale state and order transitions.

A random identifier alone does not prove freshness. A timestamp alone does not prevent rollback. The protocol MUST validate destination binding and current authority state/epoch.

The final byte length, UUID-versus-random encoding and database representation are implementation choices deferred to a later design. generation_id MUST have at least 128 bits of cryptographic unpredictability; 256 random bits are preferred.

## 5. Trust boundaries and security principals

### 5.1 Logical components

1. **External Control Plane:** authoritative lifecycle registry, state machine, policy enforcement, generation issuance, audit and admission decision.
2. **Secrets Manager/KMS:** protected storage and cryptographic operations for signing keys and destination credentials. It is not automatically the lifecycle authority.
3. **Restore Orchestrator:** performs restore/clone operations and requests authorized lifecycle transitions.
4. **Destination Admission Agent:** trusted target-side component that applies generation and reports preflight evidence.
5. **Ingress Controller:** actual network/platform enforcement point that keeps user/API/worker traffic blocked until admission succeeds.
6. **Hudoorak API/workers/schedulers:** application workloads that consume admitted environment identity/generation but cannot issue or rotate it.
7. **PostgreSQL and pooler:** data plane; restored data is untrusted until admission completes.
8. **Audit sink/monitoring:** records lifecycle events and alerts independently of mutable restored application data.

These are logical roles. They may be hosted by existing platform services; this document does not require a bespoke microservice.

### 5.2 Principal separation

| Principal | Permitted responsibilities | Explicitly forbidden |
|---|---|---|
| Control Plane service | Validate lifecycle requests; advance state; issue/revoke generations; authorize admission | Bypass failed preflight or silently open an unverified target |
| Restore Orchestrator | Execute approved restore for assigned targets; submit evidence | Issue arbitrary generations, change authority policy, admit another target |
| Destination Admission Agent | Apply generation only to its bound target; report preflight | Modify another environment or open global ingress |
| Ingress Controller | Enforce deny-by-default and open only for a valid admission decision | Trust application headers or decide freshness from DB-local state |
| Hudoorak application | Read/verify active generation through a narrow runtime interface; serve requests | Issue/rotate/revoke generation, update authority state, impersonate restore identity |
| Database maintenance identity | Perform specifically authorized restore-time capability invalidation | Act as external authority or bypass ingress fence |
| Human operator | Approve sensitive transitions under separation of duties | Use shared personal/service credentials or bypass audit |

### 5.3 Authentication and authorization

- Machine-to-machine calls MUST use authenticated workload identity or an equivalently strong mutually authenticated mechanism approved by Security.
- Workload identity MUST be bound to service, environment, target and permitted actions. A generic bearer credential shared across environments is insufficient.
- Authorization MUST be checked server-side against the authority registry on every state-changing request.
- Caller-supplied environment_id, instance_id, clone_id, authority_epoch or role labels are claims to validate, not proof of authority.
- Restore and admission permissions MUST be least-privilege and separated. The identity that can request/perform restore MUST NOT automatically override failed preflight.
- Human approval, where required, MUST be attributable to an individual and recorded separately from machine execution.
- Secrets MUST NOT appear in logs, metrics, traces, exception messages or test fixtures.

### 5.4 Secrets Manager/KMS boundary

Secrets Manager/KMS MAY protect Control Plane signing keys, key-encryption keys, workload bootstrap material where necessary, destination-specific database/service credentials and approved recovery material.

The secret service MUST NOT be treated as proof that restore preflight succeeded. Reading or rotating a secret MUST NOT, by itself, transition a target to ADMITTED.

The Control Plane SHOULD sign generation assertions using a key held behind an approved cryptographic boundary where available. Runtime verification MUST have an approved way to establish currentness/revocation, not merely verify that a signature was once valid.

## 6. Generation assertion and freshness protocol

### 6.1 Required assertion fields

A generation assertion (wire format deferred) MUST bind at least:

- protocol/schema version;
- environment_id, instance_id and clone_id or explicit not-applicable value;
- lineage_id and restore_operation_id;
- generation_id and authority_epoch;
- transition type: RESTORE, LOGICAL_IMPORT, PHYSICAL_RESTORE, PITR, INDEPENDENT_CLONE or an approved HA transition;
- issuance time and bounded validity metadata;
- authority key identifier and manifest_id;
- signature or authenticated integrity proof.

The assertion MUST NOT contain raw private signing keys, database passwords or reusable secrets.

### 6.2 Freshness validation

A destination MUST NOT accept an assertion solely because its signature is valid, its timestamp is recent, its generation exists in the restored database, or its epoch is greater than a value supplied by restored data.

Before admission, the Control Plane MUST confirm that the assertion is the current authorized generation for the target and operation. The target verifier MUST validate:
1. cryptographic integrity and trusted issuer;
2. exact environment/instance/clone binding;
3. expected restore operation and transition type;
4. epoch against independently obtained authority state or a verifiable freshness proof;
5. non-revocation/current status;
6. allowed state transition and validity window.

If the Control Plane cannot provide an authoritative currentness answer, the target MUST remain isolated. An offline signed manifest MAY be used only if a separately reviewed anti-rollback mechanism proves it is current and unrevoked. A signature alone is insufficient.

### 6.3 Anti-rollback

The authority MUST maintain a durable high-water mark for each environment/target lifecycle. The high-water mark MUST be stored outside the PostgreSQL backup/restore trust boundary and protected against rollback.

For a new independent incarnation:
- authority_epoch MUST strictly increase relative to the authority's current accepted state for the relevant lifecycle;
- the prior generation MUST be marked superseded/revoked for that target;
- the new generation MUST be bound to the new target identity and operation;
- older assertions MUST fail currentness validation even if their signatures remain valid.

Restoring the Control Plane's own data MUST NOT silently restore an older high-water mark. Authority disaster recovery requires an independently protected checkpoint, monotonic external witness, quorum/consensus mechanism or another reviewed anti-rollback design. The exact mechanism remains OPEN pending platform and Security review.

### 6.4 Replay prevention

The protocol MUST prevent replay of a prior assertion after a newer epoch; use of clone A's assertion by clone B; replay of a restore request under a different target or operation; reuse of an idempotency key with a different request body; and replay of an old admission decision after quarantine or revocation.

State-changing requests MUST include a unique idempotency key. The authority MUST bind it to authenticated principal, target, operation and canonical request digest. Reuse with the same digest returns the recorded safe result; reuse with a different digest is rejected and audited.

Admission decisions MUST be short-lived or otherwise tied to current state version and target. The ingress controller MUST reject a decision if target, epoch, operation or state version no longer matches the authority's current decision.

## 7. Lifecycle state machine

### 7.1 States

| State | Meaning | Ingress |
|---|---|---|
| REGISTERED | Target identity exists and policy is known; no restore active | DENY |
| RESTORE_REQUESTED | Authorized restore/clone request accepted and assigned operation ID | DENY |
| FENCED | External ingress and internal application routes are closed and closure verified | DENY |
| RESTORING | Database restore/import/clone is running | DENY |
| RESTORED_UNTRUSTED | Restore completed; contents are not trusted/admitted | DENY |
| GENERATION_ISSUED | New destination-bound generation and epoch committed in authority state | DENY |
| INVALIDATING | Copied capabilities and stale application state are being invalidated | DENY |
| VALIDATING | Destination configuration and security preflight are running | DENY |
| ADMITTED | All required evidence accepted; authority committed admission for exact target/epoch | Scoped ALLOW |
| ABORTING | Operation is being safely stopped/rolled back or held for operator action | DENY |
| QUARANTINED | Security/consistency failure; reviewed recovery required | DENY |
| RETIRED | Target decommissioned; credentials and admission revoked | DENY |

ADMITTED is not a permanent property of a hostname or database. It applies only to the exact registered target identity, generation, epoch and current authority state.

### 7.2 Allowed transitions

| From | To | Guard / required evidence |
|---|---|---|
| REGISTERED | RESTORE_REQUESTED | Authorized principal, approved transition type, unique operation/idempotency key, target and owner known |
| RESTORE_REQUESTED | FENCED | Ingress controller confirms all required public and internal routes deny traffic |
| FENCED | RESTORING | Application/worker/pooler stop and database isolation verified |
| RESTORING | RESTORED_UNTRUSTED | Restore tool reports completion; target remains fenced |
| RESTORED_UNTRUSTED | GENERATION_ISSUED | Authority validates operation and target; commits new generation and higher epoch |
| GENERATION_ISSUED | INVALIDATING | Destination agent authenticated and bound to exact target |
| INVALIDATING | VALIDATING | Copied capabilities invalidated; stale sessions/workers/pooler reset; destination credentials handled per approved policy |
| VALIDATING | ADMISSION_COMMITTED | Every mandatory preflight passes; authority durably commits a target/operation/state-version-scoped authorization to open ingress; ingress remains DENY |\n| ADMISSION_COMMITTED | INGRESS_OPENING | Exact committed authorization is dispatched to the registered ingress controller; ingress remains DENY until controller performs the scoped open |\n| INGRESS_OPENING | ADMITTED | Controller acknowledgement is authenticated and verified against exact environment, target, operation and authority state version |
| Any active state | ABORTING | Explicit safe abort or unrecoverable operation error |
| ABORTING | QUARANTINED | State cannot be safely reconciled automatically or integrity is uncertain |
| ABORTING | REGISTERED | Only if target is restored to known clean baseline and authority proves no admission remains |
| Any active state | QUARANTINED | Signature/identity mismatch, epoch rollback, unauthorized mutation, ingress bypass or conflicting operation |
| ADMISSION_COMMITTED | QUARANTINED | Authorization cannot be reconciled safely, target/state binding fails or ingress state is uncertain |\n| INGRESS_OPENING | QUARANTINED | Controller state cannot be proven and re-fencing cannot be verified |\n| ADMITTED | QUARANTINED | Revocation, unexpected generation change, authority inconsistency or ingress enforcement failure |
| ADMITTED | RETIRED | Authorized decommission and credential/admission revocation |
| QUARANTINED | FENCED | Reviewed recovery plan, explicit approval and successful re-verification |

No unlisted transition is allowed. Invalid transitions MUST be rejected and audited. A service MUST NOT jump directly to ADMITTED by inferring missing intermediate transitions.

### 7.3 State flow

REGISTERED → RESTORE_REQUESTED → FENCED → RESTORING → RESTORED_UNTRUSTED → GENERATION_ISSUED → INVALIDATING → VALIDATING → ADMISSION_COMMITTED → INGRESS_OPENING → ADMITTED.

Any active state may move to ABORTING or QUARANTINED under the guards above. ABORTING may return to REGISTERED only after a proven clean reset; otherwise it ends in QUARANTINED. ADMITTED may move to QUARANTINED or RETIRED. QUARANTINED can return only to FENCED through reviewed recovery.

### 7.4 Durable transition record

Every transition MUST record within the authority's own consistency boundary:
- previous and next state;
- target identities and operation ID;
- previous and new epoch/generation reference;
- authenticated actor/workload identity;
- request digest and idempotency key reference;
- authority timestamp;
- decision and reason code;
- evidence references/digests, not secret contents;
- correlation/trace ID.

The Control Plane MUST serialize conflicting transitions for the same target using a transaction, compare-and-set, lease with fencing token or equivalent concurrency-safe mechanism. A lease without a monotonically increasing fencing token is insufficient to prevent a paused former owner from acting later.

## 8. Restore and clone protocol

### 8.1 Preconditions

Before accepting a restore/clone request, the authority MUST verify:
- source and destination identities exist and are not retired/quarantined;
- transition type is allowed by policy;
- destination owner, purpose, data classification and isolation boundary are defined;
- restore orchestrator is authorized for this target;
- operation ID and idempotency key are unique/bound correctly;
- required human approvals are present;
- ingress enforcement point and destination agent are registered;
- authority can durably record the transition.

If any precondition fails, reject the request and leave target DENY.

### 8.2 Ordered protocol

1. **Register operation.** Authority creates or validates restore_operation_id, binds request digest and records RESTORE_REQUESTED.
2. **Fence ingress.** Ingress controller closes external, internal, administrative and worker routes that could reach the destination application. It returns evidence tied to target and operation. A database flag alone is not ingress fencing.
3. **Verify isolation.** Confirm API instances, background workers, schedulers, queue consumers and poolers cannot serve the target. Stop/isolate them and account for existing database sessions.
4. **Restore data.** Orchestrator performs logical restore, physical restore, PITR or clone creation while target remains fenced.
5. **Mark untrusted.** Authority records RESTORED_UNTRUSTED; restored application data and copied gate/generation values are not trusted.
6. **Issue generation.** Authority verifies target and operation, increments the appropriate epoch, creates a fresh unpredictable generation and commits the assertion. This step is idempotent for the same operation.
7. **Apply generation.** Destination Admission Agent authenticates and applies the assertion through a narrowly scoped restore-only channel. Application identities cannot invoke this operation.
8. **Invalidate copied capabilities.** All pre-transition capabilities are deleted or made permanently unusable by a verified generation mismatch. Age-based TTL cleanup is not a substitute.
9. **Reset runtime state.** Stop/recreate app workers, schedulers and poolers as required; terminate or verify absence of stale DB sessions; clear cached identity/configuration state.
10. **Handle credentials.** For an independent security environment, provision destination-specific DB/service credentials and revoke/deny source credentials according to approved policy. Generation rotation does not rotate credentials.
11. **Run preflight.** Execute every mandatory check in Section 10 while ingress remains closed.
12. **Commit admission.** Authority verifies evidence freshness and state version, then atomically changes VALIDATING to ADMITTED and creates a target/epoch-scoped admission decision.
13. **Open ingress.** Ingress controller verifies the current decision and opens only authorized routes. It returns acknowledgement. If opening cannot be verified, quarantine or keep target fenced.
14. **Observe.** Monitoring confirms target is serving the intended environment and generation. Any mismatch revokes admission and re-fences target.

### 8.3 No distributed transaction assumption

The authority, PostgreSQL, Secrets Manager/KMS and ingress controller do not share one distributed transaction. The protocol MUST use durable states, idempotency, fencing tokens, reconciliation and fail-closed defaults.

The authority MUST never record a target as admitted before all preflight evidence is accepted. The ingress controller MUST never open traffic based on a stale or target-mismatched decision.

If the authority commits ADMISSION_COMMITTED but the ingress-open request or acknowledgement is lost, reconcile the exact target, operation and state version with the controller. Do not issue a second generation or treat ADMISSION_COMMITTED as proof of an open path. Until the controller's exact state is verified, traffic remains denied; if it cannot be proven, re-fence and quarantine if uncertainty persists.

## 9. HA promotion versus restore/clone policy

| Transition | Identity effect | Generation policy |
|---|---|---|
| Restart same registered instance without data restore | Same environment/instance | Normally retain generation; runtime sessions may require reset |
| Same-lineage standby promotion within approved HA cluster | Same environment and lineage; role changes | OPEN: explicit HA policy and proof required |
| Physical PITR into replacement target | New target instance, restored lineage | New generation before admission |
| Logical dump/import into new cluster | New physical cluster and target | New generation before admission |
| Independent staging/analytics/test clone | New clone and security boundary | New generation, credentials and ingress policy |
| DR restore into separately operated environment | New target/instance; possibly new environment | New generation before admission |
| Migration to another cluster/platform | New target; lineage documented | New generation unless explicit migration protocol approved |

**HA policy remains OPEN.** This document does not decide whether routine same-lineage standby promotion retains a generation. Until Database, Operations and Security approve a transition matrix and tests, no production failover behavior may be inferred. A failover whose lineage or authority state is ambiguous MUST remain fenced.

## 10. Admission preflight and ingress requirements

### 10.1 Mandatory preflight

Admission MUST fail unless all applicable checks pass:

1. **Authority identity:** environment, instance, clone, lineage and restore operation match registry.
2. **Generation currentness:** assertion integrity is valid; generation and epoch are current, destination-bound and not revoked.
3. **Anti-rollback:** authority high-water mark is at expected epoch; no older manifest/state is accepted.
4. **Capability invalidation:** every copied pre-transition capability is denied, including a deliberately aligned PID/XID8 test case; copied rows are removed or permanently unusable.
5. **Fresh Bootstrap:** new Bootstrap succeeds only after new generation is active and creates destination-bound context.
6. **Application privilege boundary:** application/tenant roles cannot read or mutate authority state, issue generations, assume restore identities or open ingress.
7. **Database session reset:** no stale pre-restore application sessions or transaction-bound contexts remain.
8. **Pooler reset:** all relevant PgBouncer/equivalent pool state is reset; old credentials or transaction state cannot be reused.
9. **Worker reset:** schedulers, queue consumers and background workers run only with destination identity/generation.
10. **Credential isolation:** independent clones do not accept source DB/service credentials where approved policy requires destination rotation.
11. **Tenant scope:** fresh request sees only intended organization/branch data under existing authorization contract.
12. **Ingress remains fenced during validation:** public and internal application routes remain blocked until final decision.
13. **Audit:** lifecycle events are recorded without secret leakage and queryable outside restored DB.
14. **Configuration integrity:** destination runtime references expected environment and authority trust set; copied source config cannot override target binding.

### 10.2 Ingress controller contract

The ingress controller MUST:
- default to DENY for a new/restored/cloned target;
- bind every open decision to environment_id, instance_id, clone_id, authority_epoch, restore_operation_id and authority state version;
- reject expired, revoked, stale or target-mismatched decisions;
- support explicit re-fencing after admission;
- report verifiable closure/open acknowledgements;
- prevent bypass through direct service IP, alternate hostname, internal route, worker queue or administrative endpoint;
- fail closed when authority is unavailable or its decision cannot be verified.

It MUST NOT trust a Boolean supplied by the application, a restored database row or an operator-provided environment variable as sufficient evidence.

### 10.3 Admission scope

Admission SHOULD be route-scoped and least-privilege. Internal health/diagnostic access may be allowed only through a separate authenticated management plane while user/API traffic remains denied. Exceptions MUST be explicitly enumerated, audited and unable to execute attendance or identity operations.

## 11. Failure handling and retry semantics

| Failure point | Required state/action | Retry rule |
|---|---|---|
| Authentication/authorization fails | Remain REGISTERED/current safe state; deny | New authorized request only |
| Authority unavailable before registration | No transition; ingress DENY | Retry same request after recovery |
| Ingress fence cannot be verified | Do not enter RESTORING; quarantine if ambiguous | Retry only after fence evidence |
| Restore command fails | Remain fenced; ABORTING then QUARANTINED unless clean rollback proven | Resume/redo only under reviewed recovery |
| Authority fails after restore before generation | RESTORED_UNTRUSTED; ingress DENY | Retry same operation; no app traffic |
| Generation issued but response lost | Authority state remains authoritative | Query/replay same idempotency key; same assertion returned |
| Generation apply fails | GENERATION_ISSUED; ingress DENY | Idempotently reapply or quarantine |
| Capability invalidation partial | INVALIDATING; ingress DENY | Retry and verify full result |
| Pooler/worker/session reset incomplete | INVALIDATING/VALIDATING; ingress DENY | Retry reset; do not skip |
| Credential rotation partial | VALIDATING/QUARANTINED; ingress DENY | Reconcile destination credentials; no source-secret fallback |
| Preflight fails | QUARANTINED; ingress DENY | Correct cause and repeat full preflight |
| Epoch mismatch/rollback | QUARANTINED; revoke decision; ingress DENY | Security-reviewed recovery only |
| Ingress-open request times out | Remain INGRESS_OPENING; reconcile exact authorization, target and state version | Keep DENY until verified; retry same authorization |
| Ingress opens but acknowledgement lost | Remain INGRESS_OPENING; re-query controller by exact operation/state version | If open state cannot be proven, re-fence and quarantine; never infer ADMITTED |
| Authority unavailable after admission | Existing runtime policy applies; new transitions impossible | No cached assertion authorizes a new transition |

### 11.1 Retry and idempotency

- Each state-changing operation MUST be idempotent under its original idempotency key.
- Repeating a completed step with the same canonical request MUST return the same recorded outcome.
- Reusing a key with different parameters MUST be rejected.
- Retries MUST NOT silently create a new epoch or generation.
- Every retry MUST re-check current state and target identity.
- Conflicting operations MUST be rejected or queued; two operations MUST NOT concurrently admit the same target.
- Retry limits/backoff are implementation choices; exhaustion leaves target fenced and raises an alert.

### 11.2 Abort and quarantine

Abort is not equivalent to rollback. A target may return to REGISTERED only when authority proves:
- no admission decision remains active;
- ingress is denied;
- generation is revoked or marked unused;
- runtime workers/poolers are stopped;
- data is restored to a known clean baseline or explicitly quarantined;
- all partial side effects are recorded.

If any condition cannot be proven, target MUST remain QUARANTINED.

## 12. Audit, monitoring and incident response

Every transition MUST emit a structured event containing event ID/schema version, target identities and operation ID, previous/next state, previous/new epoch and non-secret generation reference, actor/workload identity and authorization result, authority timestamp and correlation ID, evidence references/digests, result/reason code and retry count.

Events MUST be sent to an audit sink outside the restored database rollback boundary. Generation secrets, signing keys, database passwords, raw capability tokens and private key material MUST NOT be logged.

Required alerts:
- target remains fenced beyond operation timeout;
- repeated generation issuance or invalidation failures;
- stale/replayed assertion rejected;
- epoch rollback or unexpected authority state change;
- conflicting restore operations;
- ingress open without current admission;
- traffic observed while target is not ADMITTED;
- stale workers/pooler sessions detected after reset;
- authority or audit-sink recovery inconsistency.

Break-glass actions MUST require explicit authorization, strong operator identity, reason, time-bounded scope, independent audit and post-incident review. Break-glass MUST NOT bypass generation freshness or silently open ingress.

## 13. Acceptance-test catalogue and pass/fail criteria

These tests are required future evidence. **None is claimed as implemented or passed by this specification.** They MUST first run in disposable CI or an isolated non-production environment.

| ID | Test | Pass criteria |
|---|---|---|
| AT-01 | Identity uniqueness | Source, clone A and clone B have distinct target identities; clones receive pairwise distinct generations; no identity inferred from system_identifier |
| AT-02 | Restored DB cannot self-authorize | Restored gate/generation data cannot admit target; only authenticated authority workflow issues destination generation |
| AT-03 | Cross-target assertion rejection | Assertion for clone A rejected by clone B and source; ingress remains denied |
| AT-04 | Signature/payload integrity | Mutated fields, invalid signature, unknown key ID and malformed version are rejected with no permissive fallback |
| AT-05 | Stale generation/epoch rollback | After G2/E2, replay G1/E1 and old DB backup are rejected even if signature and row remain |
| AT-06 | Authority-state rollback | Stale Control Plane snapshot is detected; no admission from rolled-back high-water mark |
| AT-07 | Lost issuance response | Retry same operation/key returns same generation/epoch/assertion; no second generation |
| AT-08 | Idempotency-key substitution | Same key with different target/body is rejected and audited |
| AT-09 | Concurrent restore race | At most one operation owns target transition; no split admission or dual active generation |
| AT-10 | Authority outage/partition | Control Plane, DNS, TLS, identity, KMS or key-service outage leaves target safely fenced |
| AT-11 | Ingress fence/bypass | Public hostname, direct IP, alternate hostname, internal route, worker queue and admin route cannot bypass fence |
| AT-12 | Partial failure at every transition | Recovery resumes idempotently or quarantines; no admission without all evidence |
| AT-13 | Capability invalidation | Old copied capabilities, including synthetic PID/XID8 equality case, are denied; application cannot mutate generation gate |
| AT-14 | DB sessions and pooler reset | Old sessions/connections terminated or unusable; no prior transaction context survives |
| AT-15 | Worker/scheduler isolation | Stale worker/queue message cannot process destination; new workers use target identity/generation |
| AT-16 | Credential separation | Source credentials rejected by independent clone where policy requires; partial rotation blocks admission |
| AT-17 | Fresh Bootstrap and tenant scope | New context binds to destination generation and intended membership/organization/branch only |
| AT-18 | Admission-token replay | Old ingress decision rejected after revoke/quarantine/state-version advance |
| AT-19 | Audit and secret hygiene | Success/reject/retry/abort/quarantine transitions fully attributable; no secrets or raw tokens in logs |
| AT-20 | HA transition matrix | Same-lineage promotion, PITR, logical restore, clone and migration follow explicitly approved policy |
| AT-21 | Independent infrastructure | Source and clones in separate containers/VMs and independent network/PID namespaces; no shared-state or route bypass |
| AT-22 | Authority/audit disaster recovery | Authority recovers without epoch rollback or generation reactivation; admission blocked until consistency proven |

### 13.1 Overall acceptance gate

The protocol is not eligible for implementation approval until:
- AT-01 through AT-22 have explicit owners, fixtures and deterministic pass/fail assertions;
- AT-20 has an approved HA policy;
- AT-21 proves independent infrastructure boundaries;
- AT-22 proves authority anti-rollback recovery;
- actual ingress enforcement—not merely a database gate—is tested;
- Security, Database, Platform/Operations, Identity, Audit and Privacy review results.

Passing in a same-host disposable fixture does not certify production topology, HA, multi-region behavior or an RTO/SLA.

## 14. Open decisions and implementation inputs

| ID | Open decision | Required owner(s) | Reason |
|---|---|---|---|
| OD-01 | Hosting model and existing Control Plane capability | Platform/Operations | Provider/platform not selected |
| OD-02 | Secrets Manager/KMS provider, key custody and recovery | Security, Platform | Provider, region and availability unknown |
| OD-03 | Authority consistency/consensus and high-water anti-rollback | Security, Platform | Must match hosting model |
| OD-04 | Generation wire format, signature algorithm and key rotation | Security | Cryptographic design review required |
| OD-05 | Environment/lineage/clone registry ownership | Platform, Operations | Topology not finalized |
| OD-06 | HA promotion versus DR restore generation policy | Database, Operations, Security | Explicitly unapproved in HUD-BE-04.55 |
| OD-07 | Actual ingress enforcement point and bypass inventory | Platform, Security | Production topology unknown |
| OD-08 | Restore-time capability invalidation implementation | Database, Security | Fixture constructs are not production schema |
| OD-09 | DB/service credential rotation and user-session revocation | Security, Identity, Operations | Separate lifecycle design required |
| OD-10 | Authority outage behavior and recovery objectives | Platform, Operations | No availability/RTO targets approved |
| OD-11 | Audit sink, retention and alert ownership | Audit, Security, Operations | Operational policy pending |
| OD-12 | Break-glass and separation-of-duties policy | Security, Audit | Governance approval required |

## 15. Review and exit criteria

### 15.1 Design review exit

Before producing an implementation design, reviewers MUST:
- approve identity model and trust boundaries;
- approve authority freshness and anti-rollback approach;
- define HA/restore/clone transition matrix;
- identify actual ingress enforcement point and every bypass path;
- define workload identity and least-privilege roles;
- approve authority recovery and audit architecture;
- assign owners to all acceptance tests and open decisions.

### 15.2 Separate implementation approval

Even after design review, implementation requires separate explicit project-owner approval identifying exact scope, environment and allowed changes. Production schema/roles/grants/RLS/functions, secrets, cloud resources, restore hooks, ingress/network rules and live operations remain prohibited unless explicitly included in that approval.

## 16. References

Project design sources:
- docs/backend/identity/HUD-BE-04.55-cross-cluster-capability-invalidation-design-v0.1.md
- docs/backend/identity/HUD-BE-04.54-capability-cleanup-retention-design-v0.1.md
- docs/backend/identity/external-generation-authority-options-review-v0.1.md

PostgreSQL 18 documentation used by the existing lineage/restore analysis:
- Backup and Restore: https://www.postgresql.org/docs/18/backup.html
- pg_basebackup: https://www.postgresql.org/docs/18/app-pgbasebackup.html
- Control-data functions: https://www.postgresql.org/docs/18/functions-info.html
- Transaction ID semantics: https://www.postgresql.org/docs/18/transaction-id.html
- pg_dump: https://www.postgresql.org/docs/18/app-pgdump.html

These references support PostgreSQL backup/lineage distinctions. The authority protocol, state machine and acceptance requirements above are the project's proposed design, not claims made by PostgreSQL documentation.

## 17. Final disposition

**Status: DESIGN SPECIFICATION v0.1 — READY FOR REVIEW; NOT APPROVED FOR IMPLEMENTATION.**

The accepted design direction is translated into a vendor-neutral identity model, trust boundaries, generation/freshness protocol, lifecycle state machine, restore/clone sequence, failure/retry rules, ingress contract and acceptance-test catalogue.

Provider/platform, authority consistency and anti-rollback implementation, cryptographic profile, HA promotion policy, actual ingress point, credential/session rotation, authority disaster recovery and production topology remain OPEN.

No code, runtime, database, schema, role, grant, RLS policy, function, secret, cloud resource, restore hook or network rule has been changed by this specification. No test in this document is claimed as passed. All related PRs remain Draft and unmerged. Gate B remains OPEN.


## 8.4 DC-04 owner decision — ACCEPTED: end-to-end fencing tokens

The project owner accepted end-to-end fencing as a mandatory protocol invariant. This is design-only and does not authorize implementation or production changes.

1. The External Control Plane issues a monotonically increasing fencing token for each ownership-bearing operation within the approved scope. The token is bound to the authenticated actor/workload, target, operation and authority state version/ownership epoch as applicable.
2. Every component capable of a protected side effect validates the token against current authoritative state at the side-effect commit boundary. Validation at workflow start or by an upstream component alone is insufficient.
3. Mandatory enforcement inventory includes orchestrators, destination agents, database maintenance adapters, ingress controllers, workers, schedulers, queue consumers and management/state-changing paths.
4. Each enforcement point rejects stale, superseded, lower, missing, malformed, wrong-target or unverifiable tokens. No permissive fallback is allowed.
5. A delayed operation from a former owner is rejected after takeover even if it was queued or created before takeover. Restarted processes and cached state do not restore ownership.
6. If currentness cannot be established, protected side effects fail closed; the affected target remains fenced or quarantined until reconciliation.
7. Retries of the same idempotent operation cannot allocate a competing token or lower the accepted high-water mark. A new owner must receive a token strictly greater than every token previously accepted for that scope.

The token allocation mechanism, scope granularity, durable high-water storage, consistency guarantees and component-specific integrations remain open technical decisions. A token is not a substitute for authentication or authorization. No provider, algorithm, code or production topology is selected here.


## 8.5 DC-05 owner decision — ACCEPTED: typed authenticated preflight evidence

The project owner accepted a typed, authenticated, target-bound evidence envelope for all mandatory preflight checks. This is design-only and does not authorize implementation or production changes.

Each evidence object MUST identify: authenticated `issuer_id`; exact `environment_id` and `target_id`; `operation_id`; `authority_state_version`; immutable `deployment_digest`; schema-defined `evidence_type` and explicit `result`; bounded `issued_at`/`expires_at`; verifiable `integrity_proof`; and current revocation/currentness status.

**Protocol rules**
1. Authenticate and authorize the issuer for the specific evidence type; a caller-supplied issuer label is never sufficient.
2. Validate schema, integrity, validity interval, revocation/currentness, and exact binding to environment, target, operation, authority state version and deployment/configuration digest.
3. Reject missing, malformed, unknown, expired, revoked, superseded, unverifiable or mismatched evidence. Unknown evidence types and missing mandatory checks fail closed.
4. Require a distinct valid result for every mandatory check; one check cannot substitute for another.
5. Immediately before admission commitment and ingress opening, re-check target identity, operation, authority state version, deployment/configuration digest and relevant revocation/currentness state.
6. Serialize the final freshness check with admission commitment so no relevant state change can occur between them without detection. The implementation mechanism remains open.
7. Any drift invalidates the affected evidence; repeat the required checks and keep ingress DENY until the complete current evidence set is accepted.
8. Record evidence references/digests and validation outcomes in audit without exposing secrets or raw proof material.

A preflight pass applies only to the exact immutable target/configuration/authority snapshot it describes; it is not a reusable or indefinite permission to admit the target.

Evidence schema/encoding, issuer-authentication mechanism, cryptographic integrity profile, trusted time, revocation lookup, digest construction and serialization/consistency mechanism remain open technical decisions. No provider or algorithm is selected by this decision.


## 8.6 DC-06 owner decision — ACCEPTED: independent anti-rollback witness

The project owner accepted an independent anti-rollback witness as a mandatory part of Control Plane recovery and reactivation. This is design-only and does not authorize implementation or production changes.

**Witness contract**
1. The witness is a separate trust domain from the External Control Plane and maintains a durable, monotonically increasing high-water record for the approved `authority_epoch` scope, together with authenticated checkpoints needed to detect stale or conflicting authority history.
2. Before a restored, recovered, promoted or reactivated Control Plane can perform any authority-bearing action—including generation issuance, admission-lease issuance/renewal, admission commitment or ingress-open authorization—it MUST validate its recovered state against the latest valid witness checkpoint.
3. If the recovered Control Plane state is lower than the witness high-water mark, conflicts with a checkpoint, or cannot be proven consistent, it MUST NOT become authoritative. Generation issuance and sensitive ingress remain DENY; affected targets remain fenced/quarantined pending reviewed reconciliation.
4. Control Plane database rows, backups, cached state, timestamps and caller-provided epoch claims are not independent freshness proofs and MUST NOT be used to rewrite or lower the witness high-water mark.
5. The witness must be independently administered and protected. The same principal or administrator must not be able to unilaterally rewrite both Control Plane authority state and the witness evidence. Changes to witness state require authenticated, authorized, attributable and auditable operations with replay/conflict protection.
6. Witness unavailability, corruption, integrity failure, checkpoint loss or ordering uncertainty MUST fail closed. No local cache, grace period or manual epoch reset may restore authority.
7. Recovery after witness loss or conflict requires a separately approved, independently evidenced recovery ceremony with separation of duties. The restored Control Plane snapshot alone is insufficient.

**Recovery sequence**
- Restore the Control Plane into a non-authoritative, fenced recovery state.
- Authenticate to and obtain the latest valid witness checkpoint/high-water evidence.
- Compare the recovered authority history and epoch against that evidence.
- If stale or conflicting, keep authority actions disabled and reconcile from independently trusted records under the approved recovery process.
- Revalidate the reconciled state against the witness; only then may a separately authorized activation proceed.
- If consistency cannot be proven, remain quarantined with generation issuance and ingress denied.

**Deferred implementation choices**
Epoch scope and sequencing; witness provider/technology/hosting; checkpoint representation and cadence; consistency/replication/quorum model; authentication and integrity profile; witness backup and disaster recovery; operator recovery ceremony; and availability/RTO objectives remain open. This decision selects no vendor, algorithm, storage system or production topology.

**Protocol consequences and tests**
The witness is an independent freshness authority, not merely another table or replica controlled by the Control Plane. DC-06 is covered by AT-06 (authority-state rollback) and AT-22 (authority/audit disaster recovery); these remain specified acceptance tests and have NOT been implemented or run. No production implementation is authorized.


## 8.7 DC-07 owner decision — ACCEPTED: signing-key lifecycle and compromise response

The project owner accepted purpose-separated signing keys, protected key custody, controlled rotation, emergency revocation and explicit compromise response. This is a vendor-neutral design decision only; it does not authorize implementation or production changes.

**Key-purpose and authorization contract**
- Signing keys MUST be purpose-separated. A generation-assertion key cannot be implicitly reused for admission, ingress authorization, audit, evidence or another protocol domain.
- Every signed object and verification policy MUST identify and enforce its key purpose, protocol/domain, issuer, audience, environment and target scope as applicable.
- A signing request is accepted only from an authenticated workload identity explicitly authorized for that key and exact purpose/operation/scope. Possession of a runtime identity, database access, restore permission or key ID does not imply signing permission.
- Signing authority MUST be isolated behind a trusted key-management/signing boundary. Private keys SHOULD be non-exportable where supported. Application, database, restore-orchestrator and ordinary operator identities MUST NOT be able to extract keys or invoke unrestricted signing.
- Signing operations require least privilege, separation of duties, rate/anomaly monitoring and audit. The exact identity and authorization mechanism remains an implementation decision.

**Controlled rotation**
1. Provision a replacement key within the approved purpose and scope.
2. Validate key status, custody, signing authorization and verifier trust/distribution before activation.
3. Move authorized signers and verifiers through a bounded transition window.
4. Confirm that the new key is in use and that required verifiers recognize its status.
5. Retire the old key and reject new signatures from it after the approved overlap ends.
- Old/new overlap MUST be finite and explicitly bounded. No indefinite dual acceptance or automatic fallback to an older key is permitted.
- Exact overlap duration, rollout ordering, verifier cache behavior and propagation objectives remain open decisions.

**Emergency revocation and compromise response**
- On suspected or confirmed compromise, disable/revoke the affected key through an independently authorized emergency path and cause verifiers to reject it under the approved revocation policy.
- Identify every assertion, generation, lease, preflight evidence object and authority decision signed by or dependent on the compromised key. Reassess currentness and trust; revoke, quarantine or reissue affected artifacts as required.
- Establish replacement trust using a separately authorized key and verified public-key/verifier metadata. A replacement key does not retroactively make signatures from a compromised key trustworthy.
- If the incident may have altered Control Plane state, reconcile authority history against the independent DC-06 anti-rollback witness and advance/re-establish authority state as required before reactivation. Key replacement alone MUST NOT clear authority quarantine.
- Revocation is not considered complete merely when a request is sent. Relevant verifiers/enforcement points must acknowledge or independently demonstrate rejection of the key and affected artifacts. Until then, status remains pending/uncertain and affected targets stay fenced as necessary.
- Unknown, revoked, disabled, expired, wrong-purpose, wrong-scope or unverifiable keys fail closed. If key status or revocation currentness cannot be established, affected authority operations remain DENY.

**Audit requirements**
Record key creation, activation, rotation, retirement, disablement, revocation, recovery, signing request identity/purpose/scope, decisions, rejected revoked-key use and incident correlation. Never log private key material, secret values or raw bearer credentials.

**Explicitly deferred**
Signing algorithm/key size; KMS/HSM provider, service and hosting; key hierarchy and exact purpose taxonomy; public-key distribution; revocation channel and verifier cache semantics; overlap duration and propagation SLO; key backup/recovery; and incident-response RTO remain open. This decision selects no vendor, algorithm, key size or production topology.

**Threat/test mapping**
DC-07 mitigates T-05, T-06, T-27 and R-05. AT-04 and AT-10 must include wrong-purpose and unauthorized-signing rejection, revoked-key rejection, finite rotation overlap, verifier propagation, compromised-artifact reassessment, and key-service/revocation outage behavior. These remain future test requirements; no test execution is implied.


## 8.8 DC-08 owner decision — ACCEPTED: per-target consistency and split-brain prevention

The project owner accepted strong per-target consistency, durable idempotency and split-brain prevention for the External Control Plane. The owner additionally requires zero-cost hosting for development and the initial pilot; no paid service or subscription may be activated without separate explicit approval. This is design direction only, not deployment authorization.

**Per-target authority contract**
- Each `target_id` MUST have one authoritative, serializable sequence of state transitions. Two concurrent operations cannot both become the current owner or commit conflicting admitted states.
- State transition, ownership, fencing-token high-water and idempotency outcome updates MUST be atomic under a strong consistency mechanism. Candidate mechanisms include a linearizable transaction/compare-and-swap or a consensus-backed single-writer authority; selection depends on the hosting/platform design.
- Durable idempotency records bind the authenticated principal/workload, exact target, operation, canonical request digest and final/in-progress outcome. Same-key/same-request retries return or reconcile the same operation. Same-key/different-request attempts are rejected and audited.
- A new owner receives a fencing token strictly greater than the last accepted token in the approved target/ownership scope. Every side-effect enforcement point validates current fencing at the side-effect commit boundary (DC-04).
- A replica isolated by partition, stale state or loss of quorum/current ownership MUST NOT accept protected writes. It fails closed for generation issuance, lease renewal, admission commitment, ingress authorization and other authority-bearing transitions.
- Promotion is not allowed solely because a node is healthy or a local replica is available. The candidate must prove current ownership and recover the latest committed state under the approved consistency protocol, then pass DC-06 witness validation.
- If a single current authority cannot be proven, protected transitions remain blocked and targets remain fenced/quarantined until reconciled.
- Audit records capture committed transitions, rejected stale/concurrent requests, idempotency decisions and consistency incidents without logging secrets.

**Network partition and recovery**
- For authority-bearing writes, consistency takes priority over write availability. A network partition MUST NOT permit both sides to accept changes for the same target.
- Recovery preserves the highest accepted epoch and fencing high-water marks and cannot discard committed revocations or idempotency outcomes silently.
- The independent DC-06 witness is a required anti-rollback trust anchor, but does not replace the Control Plane's own serialization/consensus guarantee.
- Restored/promoted nodes remain non-authoritative until ownership, committed state and witness checkpoint have been reconciled.

**Zero-cost hosting owner constraint**
- Development and the initial pilot MUST use genuinely free tiers/free services wherever feasible. No paid plan, paid add-on or chargeable resource may be activated without the owner's separate explicit approval.
- Evaluate each free candidate against actual quotas and restrictions: region eligibility, sleep/suspension, compute, database/storage limits, egress and backup charges, KMS/HSM availability, durable state, independent witness requirements, ingress controls, recovery and account/payment eligibility.
- If a free tier cannot satisfy a mandatory security invariant or operational requirement, document the gap and limit the environment to development/test or a clearly bounded pilot. Do not present a free-tier workaround as production-grade HA, durable authority or independent key custody.
- Keep the free development/pilot architecture distinct from a future production architecture. Any paid production migration and budget require a separate owner decision.

**Deferred choices**
Exact consistency/consensus technology; transaction isolation and idempotency retention; leader/promotion protocol; per-target partitioning; hosting provider and region; free-tier service composition and quota sizing; and future production budget remain open. This decision selects no provider and authorizes no paid service.

**Threat/test mapping**
DC-08 addresses T-09, T-10, T-11, T-28 and R-02. AT-08/09 cover idempotency and concurrent transitions; AT-06/22 cover anti-rollback recovery; AT-10 covers fail-closed authority outages. These are required future tests and have NOT been implemented or run.
