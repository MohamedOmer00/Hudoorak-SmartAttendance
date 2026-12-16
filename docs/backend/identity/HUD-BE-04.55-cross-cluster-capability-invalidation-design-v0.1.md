# HUD-BE-04.55 — Cross-Cluster Capability Invalidation for Backup, Restore and Clone

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-16 |
| Status | LOGICAL RESTORE + PHYSICAL BASEBACKUP / PITR / SIBLING CLONE PROOFS VERIFIED IN DISPOSABLE CI — PRODUCTION ADMISSION OPEN |
| Prerequisites | HUD-BE-04.53 PID / XID8 lifecycle analysis; HUD-BE-04.54 disposable cleanup proof |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Purpose and decision boundary

This document studies a separate security gap: whether an old private request Capability can remain usable or be replayed after a database is physically restored, logically restored, cloned, promoted, or moved to another PostgreSQL cluster.

The current prototype validates an opaque capability token against the stored capability row, PostgreSQL backend PID and top-level XID8. HUD-BE-04.53 proves important same-installation cases. HUD-BE-04.54 proves that old committed rows can be removed by a narrowly privileged cleanup routine in the disposable fixture.

HUD-BE-04.55 now includes both a disposable logical dump/restore proof between two independently initialized PostgreSQL 18.7 clusters and a physical `pg_basebackup` / WAL-archive / PITR / sibling-clone proof. The physical proof demonstrates that two data directories copied from the same physical base backup retain the same `system_identifier`, that a point-in-time recovery can include a committed transaction and exclude a later one, and that per-clone generation rotation denies a copied Capability before fresh Bootstrap succeeds. These remain database-level fixture proofs: they do not prove separate VM/container network boundaries, an external secret/control plane, production ingress orchestration, or HA promotion policy.

The added `deployment_gate`, Capability generation column, restore-operator role and RLS policies are fixture-only test constructs. No production schema, SQL, role, grant, RLS policy, SECURITY DEFINER function, runtime, backup configuration, restore hook or production operation is implemented or approved by this document. Gate B remains OPEN. PR #27 remains Draft and unmerged.

## 2. Existing Capability binding

The disposable fixture stores:

- An opaque UUID capability identifier.
- The PostgreSQL backend PID that issued the context.
- The top-level transaction identifier as XID8.
- Session, User, Membership, Organization and Branch context.
- An issue timestamp.

The resolver requires the opaque token, current backend PID, current transaction XID8 and Capability deployment generation to match an active private deployment-gate row. Caller-controlled tenant GUCs alone do not authorize access.

The disposable fixture now models a separate deployment incarnation with `private_auth.deployment_gate` and a non-null `deployment_generation` on each Capability. Bootstrap fails closed if the gate row is missing or not active; context resolution also requires the Capability generation to equal the active gate generation.

The logical restore test deliberately excludes deployment-gate row data from the archive while allowing Capability rows to transfer. This simulates an admission control record that must be re-issued for the destination. These fixture constructs are not yet approved as the final production storage or orchestration design.

## 3. PostgreSQL backup and identity distinctions

PostgreSQL documents three materially different backup families: SQL dumps, file-system-level backups and continuous archiving/PITR. They must not be treated as interchangeable for capability lifecycle analysis.

### 3.1 Physical base backup, file-system restore and PITR

A full `pg_basebackup` is an exact copy of the database cluster's files. PostgreSQL control-data functions expose the cluster's `system_identifier`, while `pg_controldata` reports cluster-wide control information. As a result, a physical clone made from the same base backup inherits the copied control state, including the existing system identifier; that identifier is useful lineage evidence, but it is not a unique identity for each physical clone.

Within one physical database lineage, XID8 is monotonic and does not wrap during the lifetime of that installation. A recovery target that preserves the physical cluster state also preserves its transaction-ID state. This is an important same-lineage property, but it must not be generalized into proof that every kind of logical restore or data transfer preserves a safe relationship between copied application columns and the destination's transaction counter.

### 3.2 Logical dump and restore into a fresh cluster

A `pg_dump` archive reconstructs database objects and table data on the destination; it does not reproduce the source cluster's physical control files as a `pg_basebackup` does. The destination may have been initialized independently and therefore has its own transaction-ID allocation state.

If the dump includes `private_auth.request_contexts`, its ordinary table values, including the stored `transaction_id` column, are data being transferred. The destination's live XID8 counter is not thereby made a source-cluster transaction counter. A stored source XID8 value can therefore exist in the destination independently of the destination's own future transaction allocation. The exact replay/collision scenario must be proved in an isolated test, not assumed away.

This is the strongest reason not to treat the current backend-PID + XID8 pair as a complete cross-cluster identity boundary. It is a lifecycle risk to be closed by an explicit restore/clone invalidation control before any production use.

### 3.3 Physical clone and shared system identifier

Because a physical base backup is an exact copy of cluster files, two independently started physical clones from that backup can share the same copied `system_identifier`. Therefore:

- Do not use `system_identifier` alone as a unique per-deployment or per-clone fence.
- It may be recorded for lineage, diagnostics and recovery inventory.
- A distinct deployment/clone incarnation must be issued outside the copied database state and rotated before a clone accepts application traffic.

### 3.4 Standby promotion and ordinary HA failover

A standby promoted within the same physical replication lineage is not automatically equivalent to restoring a logical dump into a new installation. The intended policy must distinguish:
- routine HA promotion inside one managed cluster lineage;
- restoring a physical backup or PITR point;
- creating a separate test, analytics, staging or disaster-recovery clone;
- logical export/import into a newly initialized cluster;
- migration to a new cluster or hosting environment.

Until the policy and tests define which transitions preserve or invalidate a deployment incarnation, the safe operational default is to run the invalidation admission process whenever a database is restored into a separate environment or is intended to become an independent clone. Whether ordinary same-lineage HA promotion can retain the same generation remains an explicit design decision.

## 4. Threat and failure model

The concern is not that a normal completed transaction on the same installation can reuse its XID8. HUD-BE-04.53 already tests same-installation binding and PostgreSQL documents XID8's monotonic behaviour during an installation's lifetime.

The concern is that a restore or clone may transfer a private capability row into a destination whose lifecycle and XID allocator are not the same as the source's. If a copied token is available to an old client, stale process or test harness, and the destination later presents matching PID and transaction values, the current three-field binding has no additional cluster-incarnation condition to reject it.

Other failure cases include:
- restore/clone automation makes the database reachable before cleanup or generation rotation;
- only the application process is restarted while a pooler or another worker continues to use stale credentials or connection state;
- a private generation value is stored only inside the backup and is restored unchanged;
- a clone is given the same database credential and secret set as the source;
- a failed preflight step is ignored and application traffic is admitted anyway.

The existence and exploitability of a matching PID/XID8 pair after a logical restore is not claimed as experimentally proven. It is an unclosed scenario requiring a dedicated two-cluster proof.

## 5. Candidate control model — mandatory restore/clone admission fence

The leading design direction is a fail-closed admission barrier with two complementary actions: invalidate copied capabilities and establish a fresh deployment incarnation before the application is permitted to connect.

### 5.1 External deployment generation

A restore/clone workflow should obtain a new unpredictable deployment-generation value from an approved control plane or secret manager. The value must not be sourced solely from a table, database setting or file that is included in the restored backup.

The disposable fixture now implements a candidate protected generation gate. Bootstrap reads the active generation through a narrowly privileged function owner, stores that generation on the new Capability row, and the context resolver requires an exact match against the active gate row.

A test-only NOLOGIN `hudoorak_restore_operator` can insert/update the gate and delete copied Capability rows under RLS. The direct application login cannot read or update the gate and cannot assume that role.

The logical-restore proof excludes the gate's row data from the dump. The restore test harness then supplies a fresh random generation to the isolated destination. This is a proof technique only: it is not yet an integrated external control-plane or secret-manager implementation, and the table/role names are not approved production schema decisions.

### 5.2 Remove copied request capabilities

Before a restored or cloned destination is admitted, all copied rows in `private_auth.request_contexts` should be invalidated. The precise mechanism (delete, truncate under a reviewed maintenance boundary, or a generation mismatch that makes every old row permanently unusable) must be selected after reviewing foreign keys, RLS, privileges, WAL cost and recovery semantics.

The cleanup routine verified in HUD-BE-04.54 handles age-based pruning. It is not automatically a restore-time invalidation routine: restore/clone invalidation is a full environment transition and must not wait for a TTL cutoff.

The strongest candidate is to combine:
1. a new protected deployment generation; and
2. removal or permanent generation-mismatch rejection of all pre-transition request capabilities.

That makes the control resilient even if one stale row survives an incomplete cleanup.

### 5.3 Restore/clone admission sequence

Proposed order, to be tested in a disposable environment:

1. **Close ingress:** prevent application and worker traffic to the destination. Keep it isolated from users and external integrations.
2. **Stop old clients:** stop application workers, schedulers and poolers; terminate existing database sessions; verify no stale backend remains.
3. **Restore or clone:** perform the selected PostgreSQL recovery operation while the destination remains isolated.
4. **Establish new incarnation:** obtain a fresh generation from the external control plane and update the protected database-side generation through a restore-only operator path.
5. **Invalidate copied capabilities:** delete all copied rows or establish an independently verified generation mismatch that rejects every old row.
6. **Rotate environment credentials:** rotate destination database and service credentials where the clone is a new security environment; update only the destination's secret store.
7. **Clear connection state:** restart application and pooler processes from clean configuration; verify that old session-level settings and credentials cannot be reused.
8. **Run admission checks:** prove that a pre-restore token is denied, a new Bootstrap request succeeds only within its intended scope, the application cannot alter generation state, and the destination matches the external deployment manifest.
9. **Open ingress:** only after every check passes. Any missing, failed or ambiguous step leaves the destination closed.

This sequence is a design candidate, not an approved production runbook.

## 6. Controls explicitly rejected as sufficient on their own

| Candidate | Disposition | Reason |
|---|---|---|
| Backend PID only | Reject | PID reuse/equality is already covered by HUD-BE-04.53 analysis. |
| XID8 only | Reject as cross-cluster identity | XID8 is monotonic within one installation; copied user data may cross installation boundaries. |
| system_identifier only | Reject | Physical copies inherit the copied cluster control state; it does not distinguish sibling clones. |
| DB-local generation row without rotation | Reject | The value is copied with the backup. |
| Application-supplied GUC for generation | Reject | Session settings are caller-controlled unless specifically protected; an untrusted request value is not a trust anchor. |
| Age-based TTL cleanup only | Reject | A just-restored clone can contain rows younger than the TTL; restore invalidation must be immediate and complete. |
| App restart only | Reject | Poolers, background workers and existing database sessions may remain outside that restart boundary. |
| Credential rotation only | Not sufficient by itself | Credentials reduce access paths but do not prove old capability rows are unusable. |

## 7. Verified logical-restore proof — two independent PostgreSQL clusters

### 7.1 Environment and archive method

The dedicated CI workflow now provisions two independently initialized PostgreSQL **18.7** services:

- Source cluster and database: `hudoorak_unified_authz_test`.
- Destination cluster and database: `hudoorak_unified_restore_test`.

The test creates a committed source Capability and records its source backend PID, XID8, generation and source `system_identifier`. It then executes a PostgreSQL custom-format logical dump using:

```bash
pg_dump -U postgres -d hudoorak_unified_authz_test -Fc \
  --exclude-table-data=private_auth.deployment_gate
```

The archive includes the `private_auth.request_contexts` table data, including the old Capability and its stored PID, XID8 and generation, but excludes the deployment-gate row data. The target is restored with `pg_restore` while remaining an isolated test service. Database roles are provisioned separately on both disposable clusters because logical database dumps do not themselves reproduce cluster-wide roles.

The test confirms:
- Source and target `system_identifier` values differ, proving they are independent cluster initializations.
- The Capability row and its source PID, XID8 and generation values are copied as ordinary table data.
- The deployment-gate table definition is restored but its row count is zero.
- A destination with no admission row cannot Bootstrap and cannot resolve the old token.

### 7.2 Cross-cluster PID / XID8 collision analysis

The test first records a transaction XID8 and backend PID issued by the destination. It then deliberately rewrites the copied test Capability row inside the disposable target so that its stored PID and XID8 exactly equal that destination transaction.

This is a **synthetic PID/XID8 collision model**. It proves the adversarial equality condition can be constructed and tested without relying on a natural OS PID recycle or changing PostgreSQL's transaction counter. The original source XID8 value was first verified as preserved by the logical restore. The test does **not** claim that the destination naturally allocated the same XID8 or that a natural PID/XID8 collision occurred.

An administrator-side assertion confirms that the legacy three-field tuple (opaque token, backend PID, XID8) matches the copied row. Despite that match:
- the missing deployment gate makes `current_request_context()` return no context;
- protected Attendance returns no rows; and
- Bootstrap returns no context.

The test repeats the exact destination PID/XID8 alignment after a new generation is published while the old Capability row is still present. The old token remains denied because its stored generation differs from the destination's active generation.

### 7.3 Admission failure and recovery

The test exercises the following sequence:

1. Try a restore preflight that publishes a generation and deletes old capabilities, then deliberately roll back the transaction.
2. Verify the gate is still absent and the copied old Capability row remains; the destination is therefore still fail-closed and the operation can be retried.
3. Publish a fresh generation with the old Capability row still present.
4. Re-align the exact PID/XID8 tuple and prove generation mismatch alone denies the old token.
5. Delete all copied Capability rows under the test-only NOLOGIN restore operator.
6. Verify the application login cannot read/update the deployment gate or assume the restore operator role.
7. Start a new app transaction, perform fresh Bootstrap, and verify that only the intended Branch attendance row is visible.
8. Inspect the newly created Capability as the disposable administrator and confirm it carries the new generation. The application login receives no direct Capability-table access.

This test proves the database-side logical-restore fence and invalidation semantics in the fixture. It does not prove a load balancer, network policy, service mesh or external control plane kept real application ingress closed during a restore. The workflow keeps the destination as a separate test service and invokes the application only after its scripted stages.

### 7.4 CI evidence

The final tested commit is **`024bade91c172e9ff4ba05ed0d19521765927d75`**.

Push run **49717409362** (run #104), job **153152420460**:
- Static catalogue: **9/9 passed**.
- Direct `hudoorak_app` PostgreSQL integration: **69/69 passed**.
- Total: **78/78 passed**, **0 skipped**, **0 failed**.

PR run **49717418668** (run #105), job **153152448640**:
- Static catalogue: **9/9 passed**.
- Direct `hudoorak_app` PostgreSQL integration: **69/69 passed**.
- Total: **78/78 passed**, **0 skipped**, **0 failed**.

Both runs provisioned the two independent PostgreSQL 18.7 services. The existing source PgBouncer 1.26.1 transaction-pooling tests also passed. The logical dump/restore test passed in both runs.

### 7.5 Physical base backup, sibling clones and PITR proof — verified in disposable CI

#### Setup and lineage

The integration test `test_physical_basebackup_pitr_and_sibling_clones_get_distinct_generations` runs against the disposable PostgreSQL 18.7 source service. It:

1. Creates a committed Capability in the source database and records its generation and `system_identifier`.
2. Uses `pg_basebackup` to create one physical base-backup directory.
3. Copies that exact directory into two separate PostgreSQL data directories, `clone_a` and `clone_b`.
4. Compares SHA-256 hashes of each copy's `global/pg_control` before start-up.
5. Starts the two clusters independently on separate local ports and confirms both report the original source `system_identifier`, the original gate generation, and the copied old Capability.

This is direct evidence that the two physical sibling copies share the source physical-cluster lineage. It also demonstrates why `system_identifier` is not a per-clone identity or generation fence.

#### WAL archive and point-in-time recovery

The test enables WAL archiving on `clone_a` using test-only `ALTER SYSTEM` settings and restarts the disposable clone. It creates a marker table, inserts and commits `base`, and takes a second `pg_basebackup` to create a PITR starting point.

After that backup, it commits marker `keep`, records the target LSN, then commits marker `discard` at a later LSN. The test forces WAL switches, derives the completed WAL segment filename from the switch LSN minus one, and waits for the named segment to appear in the archive. If archiving fails, the test output includes `pg_stat_archiver`, the active `archive_command`, and the archive directory listing.

A third disposable cluster is created from the PITR base-backup directory. Its recovery configuration is placed in the restored data directory's `postgresql.auto.conf`, and the test checks that PostgreSQL itself reads the expected `restore_command` and target LSN before starting recovery. With `recovery.signal` present, PostgreSQL replays archived WAL to the requested target and promotes.

The assertions establish that:
- the restored server leaves recovery mode after promotion;
- the recovered marker rows are exactly `base,keep`;
- the later `discard` transaction is absent;
- the PITR-restored cluster retains the expected physical `system_identifier`;
- the pre-recovery deployment gate and old Capability were part of the restored physical state.

#### Independent generation fencing on each copy

The test harness creates three distinct random generation values outside the copied data directories, one each for `clone_a`, `clone_b`, and the PITR-restored cluster. These values are injected using the test-only `hudoorak_restore_operator` path. They are deliberately not sourced from a generation value copied in `PGDATA`.

For each of the three clusters, the test:
1. Aligns the test Capability's backend PID and XID8 with the current transaction, then proves the old Capability can resolve before generation rotation.
2. Rotates that cluster's active deployment generation while the old row still exists.
3. Proves `current_request_context()` returns no context and protected Attendance returns no rows for the old token.
4. Removes the stale Capability through the test-only restore operator.
5. Executes a fresh Bootstrap as the actual `hudoorak_app` login and verifies that the newly created Capability carries the cluster's new generation and that only the intended Attendance row is visible.

Finally, the test confirms that all three physical descendants report the same source `system_identifier`, while their active deployment generations are pairwise distinct.

#### Evidence and exact scope

The passing test executes inside the disposable CI workflow, using PostgreSQL **18.7** and the existing PgBouncer **1.26.1** test environment. Push run **49721162998** (run #128), job **153164844070**, and PR run **49721169300** (run #129), job **153164844878**, both passed on commit **80b464f4373c08974570e603348a0d63891a1ac8**:

- Static catalogue: **10/10 passed**.
- Direct `hudoorak_app` PostgreSQL integration: **70/70 passed**.
- Total: **80/80 passed**, **0 skipped**, **0 failed**.
- The physical base-backup/PITR/sibling-clone test passed in both workflows.
- Container, PgBouncer and PostgreSQL cleanup completed successfully.

The physical proof uses separate PostgreSQL processes and separate data directories/ports inside the same disposable source PostgreSQL service container. It does **not** use separate Docker containers, virtual machines or independent PID namespaces for the sibling clones. The PITR target is restored from a physical base backup taken from `clone_a`; it is not a separate production backup. The generation values are supplied by the CI test harness outside `PGDATA`, not by a deployed external control plane or secret manager.

The proof demonstrates database-level lineage, PITR replay boundaries, per-copy generation fencing, stale Capability denial and new Bootstrap. It does not demonstrate production restore automation, a real network/load-balancer ingress barrier, secret-manager issuance, service credential rotation, a separate infrastructure trust domain, actual HA promotion semantics, or failover behaviour.

### 7.6 Remaining cross-cluster proof work

The database-level disposable proofs for logical restore, physical base backup, PITR and two sibling physical clones are now verified. The following remain open and require their own design decisions and/or isolated tests:

1. **External generation authority:** define and test a real control-plane or secret-manager source that issues per-environment generations outside backup media, including key/authority availability and rotation recovery.
2. **HA promotion policy:** determine and test which same-lineage standby promotions retain the active generation and which disaster-recovery or clone transitions require rotation.
3. **Partial failure/idempotency:** interrupt restore admission at every step and prove that a real ingress boundary remains closed until a repeatable preflight succeeds.
4. **Independent infrastructure isolation:** repeat sibling clone tests using distinct containers or VMs and independent network/PID namespaces, not separate postgres processes inside one service container.
5. **Pooler and worker reset:** terminate stale application sessions, PgBouncer server connections, schedulers and workers; prove no prior request state survives.
6. **External ingress fence:** test the actual orchestration/load-balancer/network policy that prevents application traffic from reaching a restored destination before admission checks pass.
7. **Credential and broader identity invalidation:** define how database secrets, service credentials, user sessions and refresh tokens are rotated/revoked across a cloned security environment.

Do not claim natural XID8 collision, production ingress closure, external control-plane integration, production HA/failover safety or independent infrastructure isolation has been proven.

## 8. Retention and scheduling remain a separate decision

This cluster-lifecycle task does not select:
- capability retention TTL;
- periodic cleanup cadence;
- cleanup batch ceiling;
- scheduler authentication identity;
- index strategy;
- audit retention.

Those decisions remain in HUD-BE-04.54 and require measured growth/load plus Security, Database, Privacy, Audit and Operations review. Restore-time invalidation is not a substitute for normal periodic retention, and normal TTL pruning is not a substitute for restore-time invalidation.

## 9. Open decisions and owner reviews

| Decision | Required reviewers | Current state |
|---|---|---|
| Which recovery/clone events force a new generation | Database, Operations, Security | OPEN |
| How the generation is issued and anchored outside backup media | Security, Platform/Operations | OPEN |
| Where the protected active generation is stored and checked | Database, Security | OPEN |
| Whether to delete all copied rows as well as rotate generation | Database, Security, Privacy | OPEN |
| Which HA promotions retain the existing generation | Database, Operations, Security | OPEN |
| How app DB credentials and service secrets rotate per environment | Security, Operations | OPEN |
| What session and refresh-token invalidation accompanies restore | Identity, Security, Privacy | OPEN; broader than Capability rows |
| Restore/clone audit evidence and recovery objectives | Audit, Operations | OPEN |

## 10. References

PostgreSQL 18 official documentation:

- Backup and Restore overview: https://www.postgresql.org/docs/18/backup.html
- `pg_basebackup` makes an exact copy of the cluster files for a full physical backup: https://www.postgresql.org/docs/18/app-pgbasebackup.html
- Control-data functions, including `pg_control_system` and `system_identifier`: https://www.postgresql.org/docs/18/functions-info.html
- Cluster control information via `pg_controldata`: https://www.postgresql.org/docs/18/app-pgcontroldata.html
- XID and XID8 semantics: https://www.postgresql.org/docs/18/transaction-id.html
- `pg_dump` exports database objects and table data for reconstruction: https://www.postgresql.org/docs/18/app-pgdump.html
- Configuration parameter setting and privileges: https://www.postgresql.org/docs/18/config-setting.html

## 11. Final disposition

**HUD-BE-04.55 now has passing disposable logical restore, physical base-backup, PITR and sibling-clone database proofs. The wider cross-cluster security workstream remains OPEN.** The tests show that copied Capability data survives physical lineage copying, that PITR can recover to a chosen LSN boundary, and that independently rotated per-copy generations deny the old token before a fresh Bootstrap succeeds.

These are database-engineering proofs in a disposable CI environment, not production restore or failover certification. External generation authority, independent infrastructure isolation, true network ingress fencing, partial-failure/idempotency, pooler/worker invalidation and HA promotion policy remain open. The test-only gate, generation column, restore operator and privileges are not production design approval.

No production change or permission is authorized. No production restore, clone, failover, database or secret has been touched. No PR is merged. PR #27 and PR #26 remain Draft and unmerged. Gate B remains OPEN.

**Next engineering step:** evaluate external generation authority and define failure-safe orchestration/ingress tests, then complete the remaining HA and independent-infrastructure cases. Retention TTL, schedule and batch policy remain separately open under HUD-BE-04.54.
