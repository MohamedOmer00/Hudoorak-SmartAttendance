# HUD-BE-04.15 — RG-04 Admission Import Versioning and Row-Level Audit Review

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / AUTH-OPEN-10 |
| Version | 0.1 |
| Status | ENGINEERING REVIEW — ADDITIONAL PHYSICAL TABLE PROPOSED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Parent physical model | HUD-BE-04.10 |
| Related source discovery | HUD-BE-04.14 |

## 1. Review findings

The current HUD-BE-04.10 proposal contains:
- `AdmissionSource` for a configured institution source;
- `AdmissionSourceConfig` for versioned field mappings and precedence;
- `AdmissionImportBatch` for execution-level timestamps and aggregate counts;
- `AdmissionSourceRecord` as the source-scoped current record identity;
- `StudentIdentityLink` for a separately verified institutional link.

This is a sound starting boundary, but three design gaps should be addressed before accepting the physical ERD.

### F-IMP-01 — Batch aggregate counts do not provide row-level processing evidence

A batch with 1,000 source rows may report aggregate accepted/quarantined counts, but those counts do not establish which row was accepted, rejected, skipped, or quarantined, which field-mapping version was applied, or which safe error code was returned. Aggregate counts are insufficient for an auditable import workflow, support investigation, or safe retry.

**Recommendation:** add an append-only row-result table keyed to a batch and source configuration version. It should retain only an opaque row reference, outcome, eligibility result, source-version metadata, allow-listed digest and safe error code—not the raw CSV row or the full source payload.

### F-IMP-02 — Status eligibility must be reproducible under versioned mappings

AUTH-OPEN-10 requires a registrar-approved allowlist of eligible source status values. A source may change its status vocabulary or the institution may update its mapping configuration later. If import history stores only the latest raw status, the project cannot reliably explain why a record was considered eligible under an earlier import.

**Recommendation:** every row-level import result records the exact `source_config_id` (which pins the field/status mapping version) and the evaluated eligibility outcome. Unknown/unmapped statuses are INELIGIBLE or QUARANTINED according to the approved rule; they must never be treated as eligible by default.

### F-IMP-03 — The current-record projection must not be mistaken for import history

`AdmissionSourceRecord` should represent the latest accepted projection for one stable source identity, not the entire history of source observations. A changed source version or digest should create a new row-result observation in a later batch, not erase the earlier import result.

**Recommendation:** retain the source record's stable identity and latest observed pointers separately from the append-only import-row ledger. A separate history table is preferable to storing unrestricted snapshots or arbitrary JSON payloads.

## 2. Proposed additional table

Candidate table: `identity.admission_import_record_results`.

| Column | Candidate PostgreSQL type | Null | Purpose |
|---|---|---:|---|
| `import_record_result_id` | UUID | NO | PK; UUIDv4 |
| `organization_id` | INTEGER | NO | Tenant scope |
| `admission_source_id` | UUID | NO | Source namespace |
| `import_batch_id` | UUID | NO | Batch execution |
| `source_config_id` | UUID | NO | Exact immutable field/status mapping version used |
| `admission_source_record_id` | UUID | YES | Stable source record if a valid external key was resolved; NULL for malformed/unidentifiable rows |
| `row_reference` | VARCHAR(128) | NO | Opaque row reference within the batch, e.g. source item reference or file row number; not a full row payload |
| `outcome` | VARCHAR(24) | NO | Candidate processing outcome vocabulary; exact values require workflow approval |
| `eligibility_result` | VARCHAR(16) | NO | Candidate: ELIGIBLE / INELIGIBLE / UNKNOWN; unknown must never authorize linking |
| `source_version` | VARCHAR(128) | YES | Source-provided version/ETag when available |
| `payload_digest` | BYTEA | YES | SHA-256 over approved normalized fields only; no raw personal data |
| `safe_error_code` | VARCHAR(64) | YES | Allow-listed machine-readable failure category; no raw row or source exception text |
| `observed_at` | TIMESTAMPTZ | NO | Time source record was observed |
| `created_at` | TIMESTAMPTZ | NO | Server persistence time |

Candidate constraints:
- `PK(import_record_result_id)`.
- Composite FK `(organization_id, admission_source_id, import_batch_id)` to the exact source batch.
- Composite FK `(organization_id, admission_source_id, source_config_id)` to the immutable source configuration version.
- Nullable composite FK `(organization_id, admission_source_id, admission_source_record_id)` to the stable source record, when resolved.
- `UNIQUE(organization_id, admission_source_id, import_batch_id, row_reference)` for idempotent row processing within one batch.
- `CHECK(payload_digest IS NULL OR octet_length(payload_digest)=32)`.
- A CHECK/enum for outcome and eligibility results only after their semantics are approved.
- Append-only: do not update a prior row result to rewrite its outcome; record corrections as a new audited result/administrative resolution event.

Add a matching candidate key to `AdmissionSourceRecord` if required for the composite FK:
`UNIQUE(organization_id, admission_source_id, admission_source_record_id)`.

The existing candidate keys for `AdmissionSourceConfig` and `AdmissionImportBatch` must also be present so the composite FKs are enforceable.

## 3. Idempotency and source version rules

- The same `row_reference` retried inside the same `import_batch_id` must not create duplicate row results.
- A retry of a completed batch must return its recorded result or be rejected as a duplicate batch request according to the approved import workflow; it must not silently reapply data.
- A new batch observing the same source record and same normalized payload digest may be recorded as UNCHANGED, preserving observation history without altering the current projection.
- A changed digest/source_version creates a new row result and updates the source-record projection only after validation and conflict rules pass.
- If a source provides no stable version/ETag, the digest of the explicitly allow-listed normalized fields is used for change detection. Do not compute a digest over an unrestricted raw record.
- A changed external record key or ownership collision is quarantined; it must not auto-reassign a Student/User identity.
- Source replay idempotency, batch retry semantics and row references must be explicit in the source integration contract before the importer is implemented.

## 4. Field allowlist and data minimization boundary

The row-result table intentionally does not contain:
- the complete CSV/XLSX row;
- arbitrary JSON source payloads;
- a national identifier;
- raw phone or email values;
- passwords, portal credentials, access tokens or session cookies;
- raw student documents or biometric data.

The actual mapped fields needed to resolve a Student identity are still not approved. A future field allowlist must specify, per source:
- field name and type;
- source authority;
- whether it is required/optional;
- canonicalization rule;
- personal-data classification;
- whether it may be persisted, transiently compared, or never ingested;
- retention period and legal basis;
- exact mapping version.

Until the registrar/data owner approves this allowlist and ownership evidence, no real admission records may be imported and no StudentIdentityLink may be created from a source row.

## 5. Operational and conflict model

Proposed row outcomes for discussion (not final enum values):
- ACCEPTED — row passed structural and policy validation;
- UNCHANGED — recognized row matches the prior normalized digest;
- QUARANTINED — row is syntactically readable but identity/status/source conflict needs authorized review;
- REJECTED — row fails structural or validation rules;
- SKIPPED — row is intentionally excluded by an approved import scope.

Proposed eligibility result:
- ELIGIBLE — exact source record and status mapping satisfy the approved registrar allowlist;
- INELIGIBLE — explicitly non-eligible status;
- UNKNOWN — unmapped or stale status, missing authority, or not enough evidence.

No outcome by itself creates a User, StudentIdentityLink, Membership, or attendance record. Linking remains a distinct authenticated workflow with ownership proof and reviewer authority.

## 6. New test obligations

| Test ID | Invariant |
|---|---|
| IMP-T01 | Every processed source row has one row-result record or a documented batch-level structural failure |
| IMP-T02 | Retrying a row within the same batch does not create a duplicate result |
| IMP-T03 | A source row result references the same Organization, source, batch and source config |
| IMP-T04 | A row result cannot reference another source's AdmissionSourceRecord |
| IMP-T05 | Unknown/unmapped/stale statuses never produce ELIGIBLE |
| IMP-T06 | Changing the source config version preserves the historical result under the previous config |
| IMP-T07 | A repeated new batch with identical digest is recorded as unchanged without duplicate Student/User links |
| IMP-T08 | A changed digest produces a new history result and does not silently overwrite conflict evidence |
| IMP-T09 | Missing/ambiguous external record key is quarantined/rejected without linking |
| IMP-T10 | Full source row, raw contact, national identifier and credentials are absent from persisted row-result data |
| IMP-T11 | Row-result/audit write failure rolls back the batch state change as defined by the approved transaction boundary |
| IMP-T12 | Two concurrent imports for the same source record are serialized or conflict safely; no last-write-wins identity reassignment occurs |
| IMP-T13 | No import row creates a StudentIdentityLink without the separately authorized ownership/reviewer flow |

These are proposal-local tests, not executed or canonical AC IDs.

## 7. Traceability and gate impact

| Action | Interface/screen status | Requirements/security | Test obligations |
|---|---|---|---|
| Configure academic/file source and field mappings | Owner approved dual-source product direction; source-management UI at Figma node 86:1882 is a proposal; no accepted OpenAPI operations/IF IDs yet | AUTH-OPEN-10; institution admin authority and audit controls remain open | SRC-01..08, IMP-T01..13 |
| Import/synchronize a source batch | No approved batch import HTTP operation or canonical IF identifier exists | AUTH-OPEN-10; source credential, privacy, rate/availability and retention policies must be approved | IMP-T01..13 |
| Review quarantined source record | Student reviewer UI is owner-accepted only for desktop Arabic RTL; reviewer authority and full workflow remain open | AUTH-OPEN-09/10/12 | Existing UI-RVW/AUTH-RVW plus IMP tests |
| Link Student/User | Existing claim/review contracts remain gated by admission ownership and authorization | AUTH-OPEN-07/09/10/12/15 | AC-007..009 plus ERD-T08..T10 and IMP-T13 |

Do not invent a new IF ID or expand the accepted 34-operation OpenAPI baseline from this review.

## 8. Review conclusion

**ROW-LEVEL IMPORT HISTORY TABLE RECOMMENDED — PHYSICAL ERD SHOULD BE UPDATED BEFORE ACCEPTANCE.**

HUD-BE-04.10's batch-level counts and current source-record projection alone do not fully explain row decisions across mapping versions. Add the candidate `admission_import_record_results` table to the physical model, subject to source/field policy approval.

AUTH-OPEN-10 remains OPEN/CRITICAL. No import, source connection, table creation, API, permission or runtime code is authorized. RG-04 remains BLOCKED.
