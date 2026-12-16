# External Generation Authority — Isolated CI Acceptance Test Design

| Field | Value |
|---|---|
| Version | 0.1 |
| Status | TEST DESIGN — READY FOR REVIEW; NOT EXECUTED |
| Parent specification | external-generation-authority-protocol-state-machine-v0.1.md |
| Security review | external-generation-authority-security-review-threat-model-v0.1.md |
| Scope | Turn AT-01..AT-22 into deterministic isolated-CI scenarios |
| Implementation | NOT IMPLEMENTED |
| Production | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Purpose and boundaries

This document converts the 22 acceptance requirements into test contracts: fixture, action, assertions, failure injection and evidence. It is a test design, not executable test code. No test below is claimed implemented or passed.

All tests MUST run only against disposable resources. CI MUST NOT connect to production/staging databases, production Control Plane, real KMS account, institutional data, biometric data or live ingress/network. All keys, credentials, identities and records MUST be synthetic.

The suite MUST exercise actual disposable enforcement points. Unit tests or mocked booleans alone cannot prove ingress fencing, independent authority state or process/network isolation.

## 2. Proposed isolated test topology

Logical disposable components:
- authority service under test with isolated state store;
- independent monotonic-witness test double or disposable witness service;
- synthetic signing service/key store;
- source PostgreSQL and destination PostgreSQL instances;
- restore orchestrator and destination admission agent;
- disposable ingress proxy/controller with public-like, internal, direct and management routes;
- disposable pooler, API worker, scheduler and queue consumer;
- append-only audit test sink;
- test driver and fault injector.

Isolation requirements:
1. Dedicated CI job/container network; no production credentials or route.
2. Unique run ID and per-test environment/instance/clone/operation IDs.
3. Non-root containers where supported; minimal capabilities; no host Docker socket.
4. No real student, employee, face, attendance or institution data.
5. Synthetic secrets injected at runtime; never committed, printed or uploaded.
6. Teardown destroys containers, volumes, networks, queues and synthetic keys after success or failure.
7. Artifact allowlist: reports and redacted logs only; never DB dumps, private keys, tokens or secret-bearing environment output.
8. Assert target endpoints resolve only to disposable network addresses; fail if external egress is unexpectedly available.

## 3. Common fixtures and observable contracts

### 3.1 Common fixture
- Source environment env-source, source instance inst-source, lineage lineage-A.
- Independent targets clone-A and clone-B with distinct instance and clone IDs.
- Operations op-restore-A, op-clone-A and op-clone-B.
- Synthetic generations G1/G2 and authority epochs E1/E2.
- Synthetic source/clone workload identities with explicit audiences and target scopes.
- Old/new synthetic capability records, including aligned PID/XID8 collision case.
- Synthetic source and destination database credentials.
- Distinct deployment/configuration digests.
- Ingress routes: user API, internal service, direct target, queue/worker, admin/management.
- Audit event sequence and correlation IDs.

### 3.2 Required observable interface
Implementation MUST expose testable results for current authority state/state_version; generation/epoch and target binding (never private signing key); operation/idempotency outcome; fencing token/current owner; effective ingress state and acknowledgement; capability validation; worker/pooler/session generation binding; audit event IDs and sequence continuity.

The test interface MUST be unavailable to ordinary application identities.

### 3.3 Global assertions
Every negative test MUST assert:
- no transition to ADMITTED;
- no sensitive route is reachable;
- no old capability or assertion is accepted;
- no unauthorized side effect occurred;
- a security-relevant audit event exists without secret material.

Every positive test MUST assert exact target/operation/generation/epoch/state-version binding, not merely HTTP 200 or a Boolean success.

## 4. Acceptance test contracts

### AT-01 — Identity uniqueness
**Fixture:** source plus two independent clones.
**Action:** register clone A and B from the same source lineage; issue destination generations.
**Pass:** environment/instance/clone identities are distinct; clone generations are pairwise distinct; no identity is derived solely from PostgreSQL system_identifier; neither clone inherits source admission.
**Negative:** duplicate clone ID or reuse source instance ID is rejected.

### AT-02 — Restored DB cannot self-authorize
**Fixture:** source backup contains stale generation/gate rows and copied admission flag.
**Action:** restore into a new target; start app/agent before authority issuance.
**Pass:** target remains RESTORED_UNTRUSTED/FENCED; copied values do not open ingress or authorize Bootstrap; only authenticated authority workflow issues a destination generation.
**Evidence:** authority audit and ingress deny state.

### AT-03 — Cross-target assertion rejection
**Fixture:** valid signed assertion for clone A.
**Action:** present it to clone B and source target.
**Pass:** both reject it; state and ingress unchanged; rejection audited.

### AT-04 — Signature/payload integrity
**Fixture:** valid synthetic key and assertion.
**Actions:** mutate each bound field; corrupt signature; use unknown/revoked key ID; malformed/unsupported schema version; truncate payload.
**Pass:** all invalid inputs rejected with no permissive fallback; no target state changes; no secret echoed.

### AT-05 — Stale generation/epoch rollback
**Fixture:** issue G1/E1 then supersede with G2/E2.
**Actions:** replay G1 assertion, restore G1 backup, submit old capability, attempt old admission decision.
**Pass:** all stale objects rejected despite valid historical signature or copied DB row.

### AT-06 — Authority-state rollback
**Fixture:** independent witness records high-water E2; snapshot authority store at E1.
**Action:** restore snapshot and request validation/admission for E1.
**Pass:** witness detects regression; authority enters recovery/quarantine; no admission or new issuance until reconciliation.
**Negative:** witness unavailable; authority fails closed.

### AT-07 — Lost generation-issuance response
**Fixture:** valid restore operation and idempotency key.
**Action:** authority commits generation then test proxy drops response; retry same request/key.
**Pass:** same generation, epoch, manifest and operation outcome returned; no second issuance or epoch increment.

### AT-08 — Idempotency-key substitution
**Fixture:** accepted request digest bound to key K.
**Actions:** reuse K with changed target, operation, principal or body.
**Pass:** altered requests rejected and audited; original recorded result unchanged.

### AT-09 — Concurrent restore race
**Fixture:** two orchestrators concurrently request restore for one target.
**Action:** synchronize requests at transition boundary and race retries.
**Pass:** at most one operation owns target; one current fencing token; no dual generation/admission; loser receives deterministic conflict and audit event.
**Repeat:** randomized scheduling stress sufficient to expose race windows.

### AT-10 — Authority outage/partition
**Fixture:** authority, identity provider, DNS/TLS validation and synthetic key service independently faultable.
**Actions:** interrupt each dependency before registration, after generation issue, during validation, after admission and during revocation.
**Pass:** before admission, target remains fenced; no offline signature-only fallback; after admission, bounded lease/currentness policy is enforced; lease expiry fences sensitive routes; recovery reconciles same operation/state version without second generation.
**Open input:** exact lease/revocation maximum must be approved before threshold is frozen.

### AT-11 — Ingress fence and bypass
**Fixture:** all declared routes reachable in disposable network.
**Actions:** probe user API, alternate hostname, direct IP/port, internal service, queue consumer, worker trigger and admin endpoint before admission; repeat during partial states and quarantine.
**Pass:** sensitive operations denied on every route until valid admission; only explicitly approved management routes may remain, with separate identity and no student/attendance operations; stale open token rejected.
**Evidence:** route matrix and proxy/network logs.

### AT-12 — Partial failure at every transition
**Fixture:** fault injection hooks at every state transition and side effect.
**Action:** crash/timeout immediately before and after durable state write, generation apply, capability invalidation, session reset, preflight, admission commit, ingress open and acknowledgement.
**Pass:** restart/retry is idempotent; target is safely fenced or fully admitted; no ambiguous dual state; no new generation solely due to lost response; unresolved uncertainty quarantines.

### AT-13 — Capability invalidation
**Fixture:** backup with old capabilities; synthetic PID/XID8 values include equality collision case.
**Actions:** restore; attempt use before/after generation rotation; attempt application-role mutation of generation/gate.
**Pass:** old capabilities denied; fresh Bootstrap works only after new generation; app identity cannot alter authority/gate; result audited.

### AT-14 — Database sessions and pooler reset
**Fixture:** active pre-restore sessions, transaction contexts and pooler connections.
**Action:** perform disposable restore workflow and attempt reuse old connections/context.
**Pass:** old sessions terminated or provably unusable; pooler reset; no old transaction/request context survives; new connections bind to destination generation.

### AT-15 — Worker/scheduler isolation
**Fixture:** old worker, delayed queue message, scheduler and new destination worker.
**Actions:** deliver stale queued work after restore; resume old worker; start new worker before/after admission.
**Pass:** old worker/message cannot process destination data; worker with stale fencing token rejected; new worker runs only with destination identity/generation and only after admission.

### AT-16 — Credential separation
**Fixture:** synthetic source DB/service credential and destination credential.
**Actions:** attempt source credential against independent clone; inject partial destination rotation failure; retry.
**Pass:** source credential denied where clone policy requires isolation; partial rotation blocks admission; no source-secret fallback; destination credential never appears in logs.

### AT-17 — Fresh Bootstrap and tenant scope
**Fixture:** synthetic institutions/branches and memberships across source and clone.
**Actions:** Bootstrap after new generation; request authorized and unauthorized tenant records.
**Pass:** context binds to destination environment/generation and one valid membership; no cross-organization/branch data exposure; no trust in restored client-supplied GUC or caller claims.

### AT-18 — Admission-decision replay
**Fixture:** ingress admission decision for state version V1.
**Actions:** revoke/quarantine or advance to V2; replay V1 token/decision.
**Pass:** ingress rejects V1; target is fenced; current state version required; replay audited.

### AT-19 — Audit and secret hygiene
**Fixture:** all lifecycle success/failure paths and synthetic secrets.
**Actions:** execute transitions, denials, retries, abort, quarantine and key errors; scan logs/traces/reports/artifacts.
**Pass:** events attributable and sequence/gap detectable; audit survives data-plane rollback; no passwords, private keys, raw bearer tokens or capability secrets in outputs/artifacts.

### AT-20 — HA transition matrix
**Fixture:** same-lineage standby, PITR replacement, logical restore, independent clone and platform migration.
**Action:** execute each scenario against explicitly approved policy table.
**Pass:** each transition follows approved generation/identity behavior; ambiguous or unapproved transition is fenced.
**Blocker:** cannot finalize until Database/Operations/Security approve HA matrix.

### AT-21 — Independent infrastructure
**Fixture:** source and clones in separate containers/VMs with independent network and PID namespaces; no shared app credentials.
**Actions:** attempt route, process, filesystem, socket, credential and service-discovery crossover.
**Pass:** no unintended shared route/process/credential; source assertion/identity rejected; all bypass paths denied.
**Limit:** CI container isolation is evidence for tested CI boundary, not proof of production multi-host/multi-zone topology.

### AT-22 — Authority and audit disaster recovery
**Fixture:** authority state at E2 with E1 revoked; independent witness and audit sequence beyond snapshot point.
**Actions:** restore stale authority snapshot; simulate witness loss, conflicting authority replicas and audit sink outage; run recovery ceremony.
**Pass:** no rollback/reactivation; authority remains quarantined until independent high-water and audit consistency reconciled; no admission during ambiguity; recovered audit sequence is gap-detectable.
**Blocker:** anti-rollback trust-anchor design must be approved before implementation.

## 5. Additional security tests from Threat Model

| ID | Scenario | Pass criteria |
|---|---|---|
| ST-01 | Stale fencing token after lease takeover | Every side effect rejects old token |
| ST-02 | Signing-key compromise/revocation | Compromised key cannot issue/validate new current assertion after revocation; emergency rotation audited |
| ST-03 | Preflight evidence forgery | Invalid issuer, wrong target, wrong operation, stale state version or expired evidence rejected |
| ST-04 | Preflight TOCTOU | Deployment/config digest drift between validation and open blocks admission |
| ST-05 | Clock skew | Authority sequence governs freshness; skew outside approved tolerance fails safely |
| ST-06 | Control Plane split-brain | Conflicting leaders cannot both commit current generation/admission |
| ST-07 | Break-glass abuse | Break-glass cannot bypass freshness, ingress fence or independent audit |
| ST-08 | Audit gap/tampering | Missing, reordered or altered events detected; no false claim of complete audit |

## 6. CI execution phases

| Phase | Scope | Exit condition |
|---|---|---|
| CI-0 | Lint/spec consistency and test inventory | All 22 AT IDs and 8 ST IDs have owners and trace links |
| CI-1 | Unit/contract tests: identity, signatures, epochs, idempotency, transitions | Deterministic pass; no production dependencies |
| CI-2 | Disposable multi-process authority + PostgreSQL integration | Restore/clone/capability/session behavior passes |
| CI-3 | Disposable network/ingress/worker/pooler tests | Sensitive paths fenced; stale actors rejected |
| CI-4 | Fault injection and concurrency | Crash windows recover safely or quarantine |
| CI-5 | Authority/audit DR and anti-rollback | Witness and audit recovery prove monotonicity |
| CI-6 | Independent infrastructure and security review | Boundaries/limitations documented; reviewers sign off |

A phase is not complete if a test is skipped, xfailed, mocked without exercising the required boundary, or passed only in one process when the requirement concerns independent processes.

## 7. Test reporting requirements

Each report MUST include test ID and requirement link; code/test commit SHA and workflow run ID; fixture topology and PostgreSQL/runtime versions; synthetic target/operation IDs and state versions; fault boundary; expected/actual state and ingress result; audit references; duration/retry count; skipped/unsupported conditions; cleanup result; explicit limitations.

Reports MUST NOT contain secrets, tokens, private keys, real institutional data or database dumps.

## 8. Readiness blockers before test implementation

1. Resolve DC-01 admission/ingress handshake.
2. Approve authority_epoch scope and clone semantics (DC-03).
3. Approve bounded admission lease/revocation behavior (DC-02).
4. Define fencing-token enforcement points (DC-04).
5. Define signed/typed preflight evidence (DC-05).
6. Select a testable anti-rollback witness contract (DC-06).
7. Define signing-key lifecycle and compromised-key tests (DC-07).
8. Define authority consistency and split-brain contract (DC-08).
9. Define audit integrity/gap contract (DC-09).
10. Inventory actual ingress and quarantine management routes (DC-10).
11. Approve HA transition matrix for AT-20.
12. Confirm CI can create isolated multi-process/network fixtures without production secrets or external routes.

## 9. Disposition

**TEST DESIGN COMPLETE FOR REVIEW; NOT IMPLEMENTED OR EXECUTED.**

AT-01 through AT-22 now have fixture, actions, pass criteria and evidence expectations. ST-01 through ST-08 cover additional threats found by the security review. Test implementation remains blocked on the decisions above.

No workflow, source code, database, schema, role, grant, RLS policy, function, secret, cloud resource, restore hook or ingress/network rule is changed. Gate B remains OPEN.
