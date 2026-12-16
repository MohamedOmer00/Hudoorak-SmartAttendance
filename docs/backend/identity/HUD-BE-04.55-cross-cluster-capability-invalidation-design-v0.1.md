# HUD-BE-04.55 — Cross-Cluster Capability Invalidation for Backup, Restore and Clone

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / Gate B |
| Version | 0.1 |
| Date | 2026-12-16 |
| Status | SECURITY GAP ANALYSIS — DESIGN REVIEW ONLY |
| Prerequisites | HUD-BE-04.53 PID / XID8 lifecycle analysis; HUD-BE-04.54 disposable cleanup proof |
| Branch | `feature/hudoorak-unified-identity-bootstrap-rbac-postgres` |
| Production status | NOT APPROVED; NO PRODUCTION CHANGE |

## 1. Purpose and decision boundary

This document studies a separate security gap: whether an old private request Capability can remain usable or be replayed after a database is physically restored, logically restored, cloned, promoted, or moved to another PostgreSQL cluster.

The current prototype validates an opaque capability token against the stored capability row, PostgreSQL backend PID and top-level XID8. HUD-BE-04.53 proves important same-installation cases. HUD-BE-04.54 proves that old committed rows can be removed by a narrowly privileged cleanup routine in the disposable fixture.

Neither proof covers copying capability rows and their stored XID8 values into a separately initialized PostgreSQL installation, nor does either proof establish a production restore/clone admission process.

This is analysis and a proposed test plan only. No schema, SQL, role, grant, RLS policy, SECURITY DEFINER function, runtime, backup configuration, restore hook or production operation is implemented or approved by this document. Gate B remains OPEN. PR #27 remains Draft and unmerged.

## 2. Existing Capability binding

The disposable fixture stores:

- An opaque UUID capability identifier.
- The PostgreSQL backend PID that issued the context.
- The top-level transaction identifier as XID8.
- Session, User, Membership, Organization and Branch context.
- An issue timestamp.

The resolver requires the opaque token, current backend PID and current transaction XID8 to match the private row. Caller-controlled tenant GUCs alone do not authorize access.

This is a request-transaction binding, not a cluster identity. The current row has no explicit cluster incarnation, deployment generation or restore generation. The existing test suite has no physical-backup restore, logical dump/restore or independent-cluster clone test.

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

A future implementation could maintain a protected active-generation value in private database state and require the capability resolver to verify that each capability belongs to that active generation. The generation update must be performed by a separately authenticated restore/operations identity; the application login must not be able to read or change it, and it must never be accepted as an application-supplied GUC or request parameter.

A database-local generation row by itself is insufficient: a backup restores that row too. Its value becomes useful only when the restore procedure changes it to the new externally issued generation before opening application access.

No column, table, function or generation mechanism is selected or approved here.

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

## 7. Required disposable PostgreSQL proof

Before this gap can be closed, add a separate two-cluster integration suite. The suite must not access or modify a production database.

1. **Logical restore transfer:** create a source capability row; make a logical dump including the private context table; restore into a fresh disposable cluster; record the copied XID8 value and the target cluster's own transaction sequence.
2. **Cross-installation collision analysis:** determine whether the target can allocate the copied XID8 value while a backend PID is made to match. Use a deterministic disposable-only method; do not claim a natural PID collision unless it is observed.
3. **Mandatory invalidation:** execute the proposed restore preflight, rotate the external generation and invalidate copied rows; prove old token replay returns no protected Attendance or RoleAssignment rows.
4. **Missing-hook fail-closed:** start the destination without completing preflight; prove the application login cannot gain protected access and admission health remains blocked.
5. **Wrong-generation denial:** alter or omit the expected generation in the disposable harness; prove resolver access fails closed.
6. **Physical backup restore:** use an isolated physical base backup or PITR restore; prove that the operational preflight still runs and all old capability tokens are denied after recovery.
7. **Physical sibling clone:** demonstrate that sibling physical clones may carry the same system identifier; prove the new deployment generation distinguishes them.
8. **Partial failure:** inject failure after restore but before capability invalidation or generation publication; restart the workflow and prove ingress remains closed and the process is idempotent.
9. **Pooler and worker reset:** verify old connections are terminated, transaction-pooling clients cannot reuse stale context, and new sessions start without prior request GUCs.
10. **Privilege boundary:** verify the application login cannot read or update the deployment generation, invoke restore-only operations, or assume the maintenance identity.
11. **New-request success:** after admission, create a fresh capability and prove only its intended Branch-scoped rows are visible.
12. **Evidence and audit:** record source and target cluster metadata, restore method, generation transition identifier, preflight result and old-token denial. Do not log opaque capability tokens or secrets.

The exact way to force a cross-installation XID8 collision must be chosen after the first isolated logical-restore experiment. Do not use a dangerous transaction-counter reset against any non-disposable database.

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

**HUD-BE-04.55 is an open security design item.** It records why cross-cluster lifecycle invalidation is separate from the same-installation PID/XID8 tests and from periodic cleanup.

No production change or new permission is authorized. No production restore, clone, failover, database or secret has been touched. No PR is merged. PR #27 and PR #26 remain Draft and unmerged. Gate B remains OPEN.

**Next engineering step:** implement only the isolated two-cluster proof described in Section 7 after reviewing this design, beginning with logical dump/restore and a deterministic cross-installation XID8 collision analysis. Do not close the gap based on documentation alone.
