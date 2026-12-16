# External Generation Authority — Security Review & Threat Model

| Field | Value |
|---|---|
| Version | 0.1 |
| Status | CONDITIONAL DESIGN REVIEW — SIGN-OFF REQUIRED |
| Parent | external-generation-authority-protocol-state-machine-v0.1.md |
| Scope | Security invariants, STRIDE threats, attack scenarios, risk register and mandatory corrections |
| Implementation | NOT IMPLEMENTED |
| Production | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Executive assessment

The independent External Control Plane direction is a sound design foundation: restored PostgreSQL data does not own lifecycle authority; restore/clone targets remain fenced; generation issuance is destination-bound; admission depends on preflight.

The protocol is **not ready for implementation**. Ten design blockers remain:

1. Admission/ingress ordering conflict: transition table requires ingress acknowledgement before VALIDATING → ADMITTED, while the ordered protocol commits ADMITTED before opening ingress.
2. Authority outage after admission is underspecified: no bounded revocation delay or cached-admission expiry is defined.
3. Epoch scope is ambiguous: a per-target high-water mark does not explain how a newly created clone gets a higher epoch than its source/prior target.
4. Authority anti-rollback lacks an independent trust anchor; restoring the Control Plane's own backup cannot prove freshness.
5. Control Plane/signing-key compromise response is incomplete; key rotation alone cannot repair malicious authority-state changes.
6. Fencing tokens are not enforced end-to-end; a former orchestrator must not act after another actor takes ownership.
7. Preflight evidence lacks a typed, verifiable contract for issuer, target, operation, state version, integrity, freshness and revocation.
8. Preflight time-of-check/time-of-use drift is not closed.
9. Audit recovery and gap detection are underspecified.
10. HA promotion remains undefined.

**Recommendation:** retain the accepted independent Control Plane direction and defer provider selection. Resolve DC-01 through DC-10 and pass the isolated CI suite before implementation approval.

## 2. Security objectives and invariants

| ID | Invariant | Required result |
|---|---|---|
| SI-01 | Restored DB contents never establish lifecycle authority | Copied gate/generation rows cannot self-authorize |
| SI-02 | Admission binds exact environment, instance, clone, operation, generation and authority state version | No cross-target admission |
| SI-03 | No sensitive request reaches target before admission completes | Fail closed during partial states |
| SI-04 | Stale actors cannot perform side effects after losing ownership | Every side effect enforces current fencing token |
| SI-05 | Old generations, authority snapshots and admission decisions cannot become current by rollback/replay | Independent freshness/high-water validation |
| SI-06 | State-changing calls authenticate and authorize exact workload identity/action/target | No confused deputy or privilege escalation |
| SI-07 | Authority uncertainty results in DENY | No permissive fallback |
| SI-08 | Independent clones do not inherit source credentials, workload identity or ingress | Clone isolation |
| SI-09 | Revocation has a bounded, testable propagation time | No indefinite cached admission |
| SI-10 | Audit survives data-plane rollback and detects gaps/tampering | Forensic integrity |
| SI-11 | Signing and secret operations are isolated from app and restore principals | No app self-issuance |
| SI-12 | HA promotion is distinguished from restore/clone | No accidental generation reuse |

## 3. Assets and trust boundaries

**Assets:** Control Plane registry/state; environment, lineage, instance, clone, operation, generation and epoch identities; signing/encryption keys; workload identities; restore credentials; ingress policy/admission decisions; PostgreSQL capabilities and sessions; pooler/workers/queues/runtime caches; audit records and anti-rollback witness; institutional attendance and identity data.

**Trust boundaries:** (1) authority state and transition serialization; (2) cryptographic key custody/signing; (3) human operator and restore orchestration; (4) destination agent, PostgreSQL, pooler and app runtime; (5) public/private ingress, direct routes, queues and management endpoints; (6) preflight evidence producers and audit sink; (7) Control Plane and audit disaster recovery.

**Threat actors:** external endpoint attacker; compromised app identity; compromised restore-orchestrator identity; malicious/compromised operator; attacker controlling restored DB/backup; replay attacker; stale clone/retired-instance operator; overprivileged insider; network partition/DNS/TLS attacker; faulty concurrent automation.

Assume restored DB contents may be attacker-controlled. Hostname, IP, PostgreSQL system_identifier, timestamp, database row, environment variable and caller-supplied identity claim are not authority proofs.

## 4. STRIDE-oriented threat register

| ID | Attack path | STRIDE | Required mitigation/evidence |
|---|---|---|---|
| T-01 | Restore backup with formerly valid gate/generation | Tampering/Elevation | External destination generation; AT-02/05/13 |
| T-02 | Replay source assertion against clone B | Spoofing/Elevation | Exact target binding; AT-03 |
| T-03 | Replay old signed assertion after newer epoch | Replay/Elevation | Currentness, epoch and revocation; AT-05/18 |
| T-04 | Restore stale Control Plane snapshot | Tampering/Elevation | Independent high-water witness; AT-06/22 |
| T-05 | Compromise Control Plane workload identity | Spoofing/Elevation | Action-scoped auth, separation of duties, anomaly detection |
| T-06 | Steal signing key or abuse KMS Sign permission | Elevation/Disclosure | Constrained signing, key separation, emergency revoke/rotate tests |
| T-07 | Compromise restore orchestrator | Elevation/Tampering | Target-scoped identity; no issue/admit/sign privilege |
| T-08 | App identity calls lifecycle endpoint | Elevation | Explicit deny + negative privilege test |
| T-09 | Reuse idempotency key with altered target/body | Tampering/Replay | Principal+target+operation+digest binding; AT-08 |
| T-10 | Concurrent restore requests race | DoS/Tampering | Atomic transition and monotonic fencing token; AT-09 |
| T-11 | Former orchestrator resumes after lease expiry | Spoofing/Tampering | Every side effect validates current fencing token |
| T-12 | Open ingress before valid admission | Elevation | Correct handshake and deny-by-default; AT-11/12 |
| T-13 | Direct IP/internal route/queue bypasses ingress | Elevation | Full path inventory and enforcement; AT-11/21 |
| T-14 | Authority outage leaves cached admission valid indefinitely | Elevation/DoS | Bounded lease/currentness and fail-closed expiry |
| T-15 | DNS/TLS/identity/KMS outage or manipulation | DoS/Spoofing | Strict trust roots, exact audience, fail closed; AT-10 |
| T-16 | Clock skew accepts stale assertion | Spoofing/DoS | Authority sequence primary; clock-skew tests |
| T-17 | Evidence producer lies or supplies evidence for another target | Spoofing/Tampering | Typed authenticated target-bound evidence |
| T-18 | Config changes between preflight and ingress open | Tampering/Elevation | Immutable deployment/config digest and final state-version check |
| T-19 | Stale DB session/pooler/worker survives restore | Elevation/Tampering | Session/pooler/worker fencing; AT-14/15 |
| T-20 | Clone inherits source DB credentials | Spoofing/Lateral movement | Destination-only credentials; AT-16 |
| T-21 | Audit stored only in restored DB or events dropped | Repudiation/Tampering | Independent append-only audit and gap detection; AT-19/22 |
| T-22 | Secret leaks to logs/traces/CI artifacts | Information disclosure | Redaction, synthetic credentials, artifact scan; AT-19 |
| T-23 | Break-glass bypasses generation/fence | Elevation/Repudiation | Break-glass cannot bypass core invariants |
| T-24 | Authority DR loses recent revocations | Tampering/Elevation | Independent monotonic witness and recovery ceremony; AT-22 |
| T-25 | HA promotion misclassified as restore/clone | DoS/Elevation | Approved transition matrix; AT-20 |
| T-26 | Clone reuses production workload identity | Spoofing/Lateral movement | New target-scoped identity; AT-01/03 |
| T-27 | Compromised old signing key accepted during rotation overlap | Elevation | Key status/epoch, bounded overlap, old-key rejection tests |
| T-28 | Authority split-brain accepts two current epochs | Tampering/Elevation | Linearizable per-target transitions or consensus/CAS+fencing |

## 5. Attack scenarios and expected outcomes

### AS-01 — Stale backup resurrection
Restore a backup containing generation G1 and old capabilities after authority has superseded G1 with G2. Expected: restored DB remains untrusted; G1 fails currentness; old capability is denied even under synthetic PID/XID collision; ingress remains DENY; event is audited.

### AS-02 — Clone identity confusion
Clone production into independent target C and copy source IDs, manifest, workload credential or ingress token. Expected: C receives new instance/clone/generation; source assertion and workload identity fail; source routes and credentials are not inherited.

### AS-03 — Stale orchestrator after takeover
Actor A owns fencing token 41; lease expires; B receives 42. A resumes and tries to apply generation, invalidate capabilities or open ingress. Expected: every enforcement point rejects 41; stale side effect is audited.

### AS-04 — Authority outage after admission
A target is admitted, authority becomes unreachable, and revocation is attempted. Expected: a separately approved finite admission lease/currentness policy bounds revocation delay; after expiry, sensitive traffic is fenced. Indefinite cached admission is prohibited. Exact duration remains an owner/security decision.

### AS-05 — Preflight TOCTOU
After preflight, alter image digest, DB target, environment binding, worker config or route before ingress opens. Expected: immutable deployment/configuration digest and state-version recheck detect drift; admission is denied.

### AS-06 — Authority snapshot rollback
Authority at epoch 12 revoked epoch 11; restore snapshot at epoch 10 and validate epoch 11. Expected: independent witness detects regression; authority remains quarantined until reconciled and cannot issue admission.

## 6. Preliminary risk register

Ratings are qualitative design-review judgments, not measured probabilities.

| Risk | Initial rating | Required treatment |
|---|---|---|
| R-01 Admission/ingress ordering race | Critical | DC-01 + crash-window tests |
| R-02 Authority rollback/split-brain | Critical | DC-06/DC-08 + AT-06/22 |
| R-03 Stale admission during outage | Critical | DC-02 + bounded revocation tests |
| R-04 Incomplete ingress fencing | Critical | DC-10 + AT-11/21 |
| R-05 Authority/signing-key compromise | High | DC-07 + key-compromise tests |
| R-06 Stale actor/fencing gap | High | DC-04 + stale-owner tests |
| R-07 Evidence spoofing/TOCTOU | High | DC-05 + evidence drift tests |
| R-08 Clone credential/identity inheritance | High | AT-01/03/16 |
| R-09 Audit rollback/omission | High | DC-09 + AT-19/22 |
| R-10 HA policy ambiguity | High | AT-20 and approved matrix |
| R-11 Clock dependence | Medium | Sequence-based freshness and skew tests |
| R-12 Secret leakage in CI/logs | High | Synthetic-only secrets and artifact scan |

## 7. Mandatory design corrections before implementation

| ID | Correction | Rationale |
|---|---|---|
| DC-01 | Resolve admission/ingress order. Proposed sequence: VALIDATING → ADMISSION_COMMITTED (authority commits one-time target/state-version-scoped open authorization) → INGRESS_OPENING → ADMITTED only after ingress acknowledges that exact state version. On timeout, reconcile; never issue a second generation. | Removes circular transition and crash ambiguity |
| DC-02 | Define bounded admission lease/currentness after initial admission, including revocation propagation and authority-outage behavior. Lease expiry fails closed for sensitive traffic. | Prevents indefinite stale admission |
| DC-03 | Define authority_epoch scope (environment lifecycle, target-local, or global/partitioned monotonic sequence) and clone semantics. A new clone gets its own target identity; it must not inherit source admission or source epoch as authority proof. | Makes monotonicity coherent |
| DC-04 | Define end-to-end fencing tokens and every enforcement point: orchestrator, destination agent, DB maintenance action and ingress controller. | Blocks stale owners |
| DC-05 | Define typed evidence envelope: issuer, target, operation, state version, deployment/config digest, issue/expiry, evidence type, integrity and revocation semantics. | Resists spoofing and TOCTOU |
| DC-06 | Define Control Plane DR anti-rollback using independent witness/quorum/checkpoint, including witness loss and conflicting replicas. | Authority cannot prove itself current |
| DC-07 | Define signing-key lifecycle: generation, purpose separation, access policy, rotation overlap, emergency revocation, recovery and compromise response. | Limits key compromise |
| DC-08 | Define Control Plane consistency/split-brain guarantee for per-target transitions and idempotency records. | Prevents two current states |
| DC-09 | Define audit durability, append-only/integrity properties, sequence/gap detection and recovery ordering. | Preserves forensic trust |
| DC-10 | Inventory actual public, internal, direct-IP, queue, worker and management paths; define quarantine routes and prove no sensitive operation is exempt. | Prevents hidden ingress bypass |

## 7.1 DC-01 owner decision — ACCEPTED

**Decision:** The project owner accepted the proposed admission/ingress ordering correction without modification. This is a design decision only; it is not implementation or production approval.

The lifecycle is:

1. `VALIDATING`: all preflight checks have completed; ingress remains DENY.
2. `ADMISSION_COMMITTED`: the Control Plane durably and idempotently commits a target-, environment-, generation-, operation- and state-version-scoped authorization to open ingress. This records permission to attempt opening; it does not assert that ingress is open. Ingress remains DENY.
3. `INGRESS_OPENING`: the exact scoped authorization is delivered to the Ingress Controller. The controller validates its target and state-version binding, performs the scoped open, and returns a verifiable acknowledgement.
4. `ADMITTED`: the Control Plane records this state only after validating the acknowledgement against the exact environment, target, operation and state version. Only then is scoped ingress ALLOW established.

**Failure and reconciliation rules:**
- Failure before `ADMISSION_COMMITTED`: remain DENY.
- Lost or undelivered open request: retry the same authorization and operation; do not mint another generation.
- Open completed but acknowledgement lost: query/reconcile the controller using the same operation and state version.
- If actual ingress state cannot be proven: re-fence and verify closure; quarantine if uncertainty persists.
- Stale, mismatched or cross-environment acknowledgements are rejected and audited.

**Terminology:** `ADMISSION_COMMITTED` means the authority has durably authorized an ingress-open attempt. `ADMITTED` means the exact scoped ingress opening has been verified by acknowledgement. These states MUST NOT be conflated.

**Consequences:** Removes the circular transition and crash-window ambiguity. It adds an explicit durable intermediate state and requires idempotent ingress commands plus reconciliation. The design remains vendor-neutral.

## 8. Questions requiring accountable decisions

1. Who owns the independent anti-rollback witness, and can the same administrator alter it?
2. What is the maximum permitted revocation delay after authority becomes unreachable?
3. Which component physically fences public, internal, queue, worker and direct DB paths?
4. Does every state-changing side effect reject stale fencing tokens?
5. How is preflight evidence authenticated and bound to immutable deployment/configuration?
6. What is the recovery procedure after Control Plane signing-key compromise?
7. Which HA transitions retain generation, and which issue a new one?
8. What consistency guarantee applies during regional partition/failover?
9. Can audit prove no event gap during authority recovery?
10. Which management routes remain available during quarantine, and how are they isolated?

## 9. Disposition

**CONDITIONAL DESIGN ACCEPTANCE ONLY — NOT READY FOR IMPLEMENTATION.**

The independent Control Plane direction remains accepted. DC-01 through DC-10 and mapped acceptance cases must be resolved and reviewed by Security, Platform, Database, Operations and Audit.

No provider, cryptographic algorithm or production topology is selected. No code, schema, role, grant, RLS, function, secret, cloud resource, restore hook or network rule is changed. Gate B remains OPEN.


## 7.2 DC-02 owner decision — ACCEPTED

**Decision:** The project owner accepted the bounded admission-lease design and the four additional safeguards below. This is a design decision only; it does not authorize implementation or production changes. Exact lease durations, renewal intervals, clock-skew tolerances, and in-flight request deadlines remain deferred to a separate accountable decision.

**Lease and authority rules**
- Admission is represented by a finite, authority-issued lease bound to the exact environment, target, generation/epoch, operation and authority state version.
- Only the External Control Plane may issue or renew the lease. A destination agent, application, orchestrator or local cache cannot extend it.
- During an authority outage, no local renewal or grace-period extension is permitted. The last valid lease may remain effective only until its already-authorized expiry; expiry causes fail-closed denial of new sensitive traffic.
- Early revocation is a distinct authority action, not an alternative representation of natural expiry. Both revocation and expiry result in DENY for sensitive traffic.
- A revocation request is not considered successfully enforced merely because it was sent. The relevant ingress enforcement points must return authenticated, target- and state-version-bound acknowledgements. Until enforcement is proven, status remains revocation-pending/uncertain, the incident is recorded, and reconciliation/re-fencing continues.

**Time and restart safeguards**
- Lease validity is checked against authenticated authority time/issuance context and the authority's monotonic sequence/currentness, not wall-clock time alone.
- While an enforcement process is running, the Ingress Controller measures remaining lease duration with a monotonic clock to avoid wall-clock adjustments extending validity.
- After controller/host restart, a cached lease MUST NOT independently restore ALLOW. The controller must revalidate current authority state before reopening sensitive ingress; otherwise it remains DENY.
- Clock skew and time-source uncertainty must fail closed when validity cannot be established.

**In-flight requests**
- Lease expiry immediately blocks admission of new sensitive requests.
- Sensitive requests already in progress must be governed by an explicit bounded completion/termination policy. They must not remain unbounded or silently outlive the security lease. The concrete deadline and handling semantics remain a separate decision.

**Failure handling**
- Expiry and revocation are independently auditable events with distinct reason codes.
- A failed, missing, stale or mismatched enforcement acknowledgement leaves revocation status unconfirmed; it MUST NOT be reported as successfully revoked.
- If enforcement state cannot be proven, keep or restore the affected paths to DENY and quarantine when uncertainty persists.

**Consequences:** This bounds stale admission during authority outages, prevents wall-clock rollback and process restart from extending trust, separates scheduled expiry from emergency revocation, and makes revocation evidence observable. The numeric lease and request deadlines remain OPEN and are not inferred here.


## 7.3 DC-03 owner decision — ACCEPTED

**Decision:** The project owner accepted a Control-Plane-managed, monotonically increasing authority epoch, with every authority decision bound to an exact target. The distribution, partitioning and storage mechanism for the sequence is deferred to a separate technical decision informed by the hosting and consistency model. This is a design decision only; it does not authorize implementation or production changes.

**Accepted identity and epoch rules**
- `environment_id` identifies the logical environment.
- `target_id` identifies one specific operational target/instance. A target identity is not inferred from restored database contents, hostname, IP address or PostgreSQL system identifier.
- `authority_epoch` is a monotonically increasing sequence issued and controlled by the External Control Plane. Restored or cloned data cannot set, lower, replay or otherwise establish the authoritative current epoch.
- Every generation, admission lease, revocation, ingress decision and state-changing authority decision MUST bind to the exact `environment_id`, `target_id`, operation and authority state version, as applicable.
- A newly created independent clone receives a new `target_id` and a fresh generation/authority decision. It does not inherit the source target's admission, workload identity or epoch as proof of current authority.
- A target-local copied high-water value is evidence at most; it is not the authority source. Currentness must be established against the External Control Plane's authoritative sequence/state.
- Epoch values MUST NOT be reused or decreased for the same authority sequence scope. Concurrent or retried requests must preserve monotonicity and idempotency.

**Explicitly deferred**
- Whether the sequence is global, partitioned, per-environment or implemented through another allocation scheme.
- The storage, replication, consensus/CAS and disaster-recovery mechanism used to preserve monotonicity across failures and regions.
- Numeric representation, allocation throughput and operational limits.

**Consequences:** This removes ambiguity between logical environment identity and individual target identity, prevents a clone from inheriting source authority, and makes epoch freshness an external authority property. The exact sequencing topology remains OPEN pending the platform/consistency decision.


## 7.4 DC-04 owner decision — ACCEPTED

**Decision:** The project owner accepted end-to-end fencing tokens. This is a design decision only; it does not authorize implementation, production changes or execution of acceptance tests.

**Required design invariants**
- Every ownership-bearing state-changing operation receives a monotonically increasing fencing token issued by the authoritative Control Plane for the applicable target/ownership scope.
- A fencing token is bound to the authenticated actor/workload, target, operation, authority state version and ownership epoch as applicable. It is not a bearer credential and cannot replace authentication or authorization.
- Every enforcement point that can cause a protected side effect MUST validate the token against the authoritative/current high-water state at the point where the side effect is committed—not only when a workflow starts.
- Enforcement coverage includes, at minimum, the orchestrator, destination agent, database maintenance operations, ingress controller, workers, schedulers, queue consumers and any other state-changing adapter or management path identified by the ingress/side-effect inventory.
- A stale, superseded, missing, malformed, wrong-target or unverifiable token MUST be rejected. The rejection must produce an attributable audit event; no permissive fallback is allowed.
- A former owner MUST remain unable to act after lease expiry, takeover, restart or delayed message delivery, even if its process resumes with cached state.
- If an enforcement point cannot validate current fencing state, it MUST fail closed for protected side effects. It must not be treated as covered merely because another component checked the token earlier.
- Token allocation must be atomic and monotonic within its approved scope; retries of the same idempotent operation must not create conflicting ownership or allow a lower token to supersede a higher one.

**Concurrency and failure semantics**
- A new owner receives a token strictly greater than every token previously accepted for that scope.
- Each protected resource/adapter maintains or consults a durable high-water mark and rejects tokens below it. The exact storage/consistency mechanism remains a technical decision.
- A delayed operation from an old owner is rejected even if it was created before takeover but reaches an enforcement point afterward.
- Where an operation spans multiple enforcement points, each point independently enforces the token before its own side effect; an upstream check is insufficient.
- If token currentness cannot be established because the authority or witness is unavailable, protected side effects are denied and the target remains fenced/quarantined as applicable.

**Open implementation decisions:** token encoding, allocation/storage mechanism, scope granularity, consistency/linearizability mechanism, persistence of per-resource high-water marks, and integration details remain deferred. No provider or cryptographic algorithm is selected by this decision.

**Consequences:** This closes stale-owner execution paths only when every side-effect enforcement point is inventoried and independently enforces current fencing. Partial adoption is not acceptable. The decision remains vendor-neutral and does not approve production implementation.


## 7.5 DC-05 owner decision — ACCEPTED

**Decision:** The project owner accepted a typed, authenticated, target-bound preflight evidence envelope and a final freshness/TOCTOU check. This is a design decision only; it does not authorize implementation, production changes or execution of acceptance tests.

**Required evidence envelope**
Each mandatory preflight result MUST be represented as a typed evidence object containing, at minimum:
- `issuer_id`: authenticated identity of the evidence-producing component;
- `environment_id` and `target_id`: exact environment and destination target;
- `operation_id`: exact restore/clone/admission operation;
- `authority_state_version`: authority state version against which the evidence was produced;
- `deployment_digest`: immutable digest identifying the relevant deployed artifact and security-relevant configuration;
- `evidence_type` and `result`: schema-defined check type and explicit pass/fail outcome;
- `issued_at` and `expires_at`: bounded evidence validity metadata;
- `integrity_proof`: verifiable authenticity/integrity proof tied to the issuer and canonical evidence payload;
- `revocation_status` or an equivalent verifiable currentness/revocation reference.

**Validation requirements**
- Evidence issuers MUST be authenticated and authorized for the specific evidence type. Caller-supplied issuer names are not proof of identity.
- Evidence MUST bind exactly to the current environment, target, operation, authority state version and deployment/configuration digest. Cross-target, cross-operation, stale-version or digest-mismatched evidence is rejected.
- Evidence MUST be schema-validated, integrity-verified, within its validity interval, and not revoked or superseded. Unknown evidence types, malformed fields, missing mandatory evidence and unverifiable status fail closed.
- A successful result from one check cannot stand in for a different mandatory check. The required evidence set and its ownership must be explicit and auditable.
- Immediately before admission/ingress opening, the authority MUST re-check current target identity, operation, authority state version, deployment/configuration digest and relevant revocation/currentness state. Any drift from the evidence snapshot invalidates the preflight result and requires the affected checks to be repeated.
- The final check and admission commit MUST be serialized against state changes so that a change cannot slip between validation and commitment. The exact concurrency mechanism remains an implementation decision.
- Evidence and validation outcomes MUST be auditable without logging secrets, raw credentials or sensitive proof material.

**TOCTOU rule:** A preflight pass is a statement about a specific immutable target/configuration/state snapshot, not a durable permission to open ingress later. If any bound value changes before admission, the evidence is stale for that admission and the target remains DENY until revalidated.

**Open implementation decisions:** evidence serialization/schema versioning, issuer authentication mechanism, integrity/signature profile, trusted time source, revocation lookup/availability, digest construction and final-check serialization mechanism remain deferred. No cryptographic algorithm, provider or production topology is selected.

**Consequences:** This makes preflight evidence attributable, typed, scoped and freshness-checked, reducing spoofing and time-of-check/time-of-use risk. It also requires explicit evidence ownership and deterministic validation rules. Design only; no implementation approval.


## 8.6 DC-06 owner decision — ACCEPTED: independent anti-rollback witness

The project owner accepted an independent anti-rollback witness for External Control Plane disaster recovery. This is a design decision only; it does not authorize implementation or production changes.

**Required design invariants**
1. A trust domain independent of the External Control Plane maintains a durable monotonic high-water record for the applicable `authority_epoch` scope and authenticated checkpoints sufficient to detect stale or conflicting Control Plane state.
2. Before a restored, recovered, promoted or otherwise reactivated Control Plane may issue generations, renew admission leases, commit admission, or authorize ingress opening, it MUST prove that its recovered authority state is consistent with the latest valid witness checkpoint.
3. A recovered state below the witness high-water mark, or a state that conflicts with a checkpoint, MUST be rejected. The Control Plane and affected targets remain fenced/quarantined; no generation issuance or sensitive ingress is permitted until an explicitly authorized reconciliation establishes a trustworthy current state.
4. The witness MUST NOT derive its view solely from the Control Plane database, its backups, or caller-supplied epoch values. Restored Control Plane data is evidence to compare, never proof of freshness.
5. Administrative control and recovery authority for the witness MUST be separated from the Control Plane to the extent required to prevent one compromised or over-privileged administrator/principal from independently rewriting both authority state and its anti-rollback evidence.
6. Witness unavailability, integrity failure, loss of trusted checkpoints, or inability to establish ordering MUST fail closed. Recovery must use an independently reviewed ceremony; no manual lowering/reset of the high-water mark is permitted as an ordinary recovery shortcut.
7. Witness updates and checkpoint verification must be authenticated, attributable, replay-resistant and auditable. The witness must distinguish a legitimate forward transition from stale replay or conflicting authority histories.

**Failure and recovery behavior**
- A Control Plane backup restore is not itself an authority recovery approval.
- If the restored Control Plane is behind the witness, it remains non-authoritative until a reviewed reconciliation/reconstruction advances it to a state consistent with the witness.
- If witness and Control Plane records conflict or the witness is unavailable, generation issuance and admission remain blocked; targets stay fenced or quarantined.
- Loss of the witness requires a separately approved recovery process using independently retained evidence and separation of duties. It MUST NOT be solved by trusting the restored Control Plane snapshot alone.

**Deferred decisions**
The epoch scope and serialization model; witness technology, hosting/provider and physical topology; checkpoint format and cadence; replication/quorum/consistency guarantees; authentication and integrity mechanisms; witness backup/DR; recovery quorum and operator ceremony; and exact availability/RTO objectives remain open. No vendor, cryptographic algorithm, storage technology or production topology is selected by this decision.

**Consequences:** Control Plane recovery gains an independent freshness reference and cannot silently resurrect revoked or superseded authority state from an old snapshot. The design adds a separate trust dependency and recovery path that must itself be protected, monitored and tested. DC-06 maps directly to AT-06 and AT-22; those tests remain future design contracts, not executed tests.


## 8.7 DC-07 owner decision — ACCEPTED: signing-key lifecycle and compromise response

The project owner accepted the purpose-separated signing-key lifecycle and compromise-response design. This is a design decision only; it does not authorize implementation, provider selection, or production changes.

**Accepted security requirements**
1. Signing keys MUST be separated by cryptographic purpose and protocol domain. A key authorized to sign generation assertions MUST NOT automatically be authorized to sign admission, ingress, audit, evidence, or unrelated payloads. Key purpose, audience, environment/target scope and permitted operation must be explicit and validated.
2. Private-key custody MUST be isolated behind a trusted key-management/signing boundary (for example, a KMS/HSM-backed service or an equivalent protected signing service). Private key material should be non-exportable where the selected platform supports it. Application, database, restore-orchestrator and ordinary operator identities MUST NOT gain signing authority merely because they can access the runtime or database.
3. Signing requests MUST authenticate the calling workload and authorize the exact key, purpose, operation, environment and target. Apply least privilege, separation of duties, rate/anomaly monitoring and attributable audit. A key identifier or caller-supplied purpose label is not proof of authorization.
4. Rotation MUST be an explicit controlled lifecycle: create and validate a replacement key; publish/establish verifier trust; perform a bounded, policy-approved transition; confirm dependent issuers and verifiers have moved; then retire and reject the old key. Old/new overlap MUST be finite and purpose/scope constrained, never indefinite. Exact overlap duration and rollout protocol remain open.
5. Suspected or confirmed compromise MUST trigger emergency disable/revocation of the affected key and rejection of assertions signed by it according to the approved revocation policy. Merely creating a replacement key MUST NOT restore trust in the compromised key or its previously issued assertions.
6. Compromise response MUST identify and reassess all assertions, generations, leases, evidence and decisions signed by or dependent on the compromised key. Revoke or reissue affected artifacts as appropriate; re-establish trust using an independently authorized key; and, where authority-state integrity may also be affected, advance/reconcile authority state and validate it against the independent DC-06 witness before any reactivation or ingress admission.
7. Key creation, activation, rotation, disablement, revocation, recovery, signing attempts and rejected uses MUST be auditable without recording private key material, secret values or raw bearer credentials. Alerts are required for unusual signing volume, unauthorized purpose/scope, revoked-key use and unexpected key lifecycle changes.

**Failure and trust rules**
- Unknown, disabled, revoked, expired, wrong-purpose, wrong-scope or unverifiable keys MUST be rejected; no fallback to a previous key or permissive verification mode is allowed.
- If key status, revocation state or trusted verifier metadata cannot be established, affected authority operations fail closed and targets remain fenced/quarantined as applicable.
- A compromised key cannot regain trust through rotation, restoration from backup, key-ID reuse or re-enabling. Any exceptional recovery requires a separately approved security recovery ceremony and independently verifiable evidence.
- Key compromise and Control Plane authority compromise are related but distinct incidents. Replacing a signing key does not repair malicious authority-state changes; DC-06's independent witness remains a required trust anchor against authority rollback.
- Emergency revocation must not be reported as complete until the relevant verifiers/enforcement points have acknowledged or independently proven rejection of the revoked key and affected artifacts.

**Deferred implementation decisions**
Signing algorithm and key sizes; KMS/HSM provider and hosting; key hierarchy and exact purpose taxonomy; key identifiers and public-key distribution; revocation publication/lookup and verifier cache semantics; bounded rotation overlap and propagation objectives; key backup/recovery policy; and incident-response RTO remain open. No vendor, algorithm, key size, region or production topology is selected.

**Threat and test mapping**
DC-07 addresses T-05, T-06 and T-27 and Risk R-05. AT-04 and AT-10 must be extended/implemented to cover wrong-purpose keys, unauthorized signing, revoked-key rejection, bounded rotation overlap, verifier propagation, compromised-key artifact reassessment and fail-closed behavior during key-service/revocation outages. These are future test requirements; no tests are claimed as implemented or executed.


## 8.8 DC-08 owner decision — ACCEPTED: per-target consistency and split-brain prevention

The project owner accepted a strong per-target consistency and split-brain prevention contract for the External Control Plane. The owner also established zero-cost hosting as a mandatory constraint for development and the initial pilot; no paid service or subscription may be activated without separate explicit approval. These are design/selection constraints only and do not authorize deployment.

**DC-08 accepted invariants**
1. Each `target_id` has one authoritative, serializable sequence of state transitions. Two concurrent operations MUST NOT both commit as the current owner or produce conflicting admitted states.
2. State transitions, ownership changes, fencing-token high-water updates and idempotency outcomes MUST be committed atomically under a strong consistency mechanism (for example, a linearizable compare-and-swap/transaction or a consensus-backed single-writer authority). The exact implementation is deferred to platform selection.
3. Idempotency records MUST be durable and bound to authenticated principal/workload, target, operation, canonical request digest and outcome. Reusing an idempotency key with different parameters MUST be rejected; retrying the same request MUST return/reconcile the same outcome without allocating a second generation or conflicting token.
4. Every new owner/operation receives a fencing token strictly greater than the last accepted token for that target/ownership scope. Every side-effect enforcement point validates the token at commit time, as required by DC-04.
5. A partitioned, stale or isolated Control Plane replica MUST NOT continue making authoritative writes without proving current ownership and fencing. A node that cannot reach the consistency/quorum mechanism MUST stop protected writes and fail closed.
6. No automatic promotion based only on local health, stale replica availability or a restored snapshot is allowed. Promotion must prove the latest committed state and ownership against the approved consistency protocol and DC-06 independent witness.
7. If the system cannot prove a single current authority, state transitions, generation issuance, lease renewal, admission commitment and ingress opening remain blocked; affected targets remain fenced/quarantined until reconciliation.
8. Audit records MUST identify the winning transition, rejected concurrent/stale attempts, token values or references, idempotency outcome and consistency failure without exposing secrets.

**Partition and recovery behavior**
- Prefer consistency over write availability for authority-bearing operations. During a network partition, do not allow two sides to accept writes for the same target.
- Reconciliation MUST preserve the highest accepted authority epoch and fencing high-water marks; it MUST NOT silently discard committed revocations or idempotency outcomes.
- DC-06 witness validation is a necessary anti-rollback check, but does not by itself replace the Control Plane's per-target serialization/consensus mechanism.
- A restored or promoted node remains non-authoritative until current ownership, committed state and witness checkpoint are reconciled.

**Zero-cost hosting constraint**
- Development and initial pilot hosting MUST be designed around genuinely free tiers/free services wherever possible; no recurring paid plan, paid add-on, or chargeable resource may be enabled without the owner's explicit approval.
- Any candidate must be checked for free-tier eligibility, hard usage quotas, sleep/suspension behavior, database/storage limits, region availability, required KMS/HSM features, egress charges, backup charges and payment/account eligibility.
- If a free tier cannot satisfy an essential security invariant (independent witness, key custody, durable state, ingress fencing or recovery), record the gap plainly. Do not claim production-grade security/HA from a free-tier workaround.
- Separate the free development/pilot profile from a future production profile. Paid production services, migration and budget remain undecided and require separate approval.

**Deferred decisions**
Consistency technology and guarantee scope; leader election/consensus or managed database semantics; per-target partitioning; idempotency retention; promotion protocol; free-tier provider/service choices; region; free quota sizing; and any future production budget remain open. No vendor or paid resource is selected.

**Threat/test mapping**
DC-08 addresses T-09, T-10, T-11 and T-28 and Risk R-02. AT-08 and AT-09 must verify idempotency substitution rejection and concurrent transition serialization; AT-06/22 must verify rollback-safe recovery; AT-10 must verify authority unavailability fails closed. These remain test requirements, not executed tests.
