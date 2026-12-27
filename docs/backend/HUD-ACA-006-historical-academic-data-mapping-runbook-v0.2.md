# HUD-ACA-006 — Historical Academic Data Mapping Runbook v0.2

## Status

This runbook defines the release-gated method for mapping historical academic rows after the academic-stage schema is introduced. It does not perform a mapping, infer a stage, or authorize a production migration. The current runtime PR intentionally keeps historical stage/year fields unset.

**Production gate:** the stage-aware feature must not be enabled for a live institution until a reviewed preview/apply mapping workflow (administrative UI or controlled migration service) exists, is tested on a restored production snapshot, and has an approved mapping report. The current PR provides the validation rules below, not that end-user mapping screen.

## Non-negotiable rules

1. Never infer a stage from a study-level sequence, level name, group code, term code, student number, or date.
2. Preserve all original IDs, statuses, timestamps, attendance facts, and audit history.
3. A mapping is an explicit administrative decision tied to source row IDs, target IDs, operator, reason, timestamp, and review evidence.
4. Preview must not modify source academic rows. The runtime records a metadata-only preview batch so a second administrator can inspect the same fingerprint before application. Apply runs in one transaction per approved batch and aborts the whole batch on any mismatch.
5. Unresolved or ambiguous rows stay unmapped and are reported; they are not silently assigned to a default stage.
6. Do not generate students, registrations, courses, terms, or official calendar dates as a side effect of mapping.

## Mapping order and validation

### 1. Stable structure
Create/verify each department and its stable AcademicStage records first. Explicitly map each legacy StudyLevel to one stage and its department. The specialization's department must equal the selected stage's department. A level may map to only one stage.

### 2. Historical academic terms
For each legacy AcademicTerm, an authorized academic administrator explicitly selects the intended AcademicStage. Verify that the selected stage belongs to the same institution, the term dates are contained in its AcademicYear, and the term does not overlap another term for the same stage/year. The end date is inclusive.

### 3. Historical groups
After their StudyLevel has been mapped, validate every AcademicGroup against its specialization, study level, branch and academic year. Derive its stage only from that explicitly mapped StudyLevel. Do not use group codes or names to decide the stage.

### 4. Historical student term enrolments
A StudentTermEnrollment receives its year/stage scope only when its AcademicTerm and AcademicGroup are both mapped and their year/stage values agree. Verify the student and group remain in the same organization and branch. Preserve the current enrollment status and the existing enrollment history.

### 5. Historical course offerings
A CourseOffering receives its year/stage scope only when its AcademicTerm and StudyLevel have been mapped and agree on stage/year; its Specialization must own that StudyLevel and belong to the same department as its Course. A mismatched or unscoped offering remains blocked from new group/session links.

### 6. Offering-group and student-course links
Populate CourseOfferingGroup from a verified mapped offering and matching mapped group. Populate StudentCourseEnrollment only from a verified StudentTermEnrollment plus its matching CourseOfferingGroup. Preserve withdrawn/completed statuses. Historical withdrawn rows with no known withdrawal reason must never be reactivated automatically.

## Preview report required before apply

The mapping workflow must produce counts and row-level details for:
- mapped and unmapped stages, terms, levels, and groups;
- student term enrolments with missing, conflicting, or valid parent scope;
- course offerings with term/level mismatches;
- offering-group links and student-course links that cannot inherit a consistent scope;
- duplicate term codes, overlapping inclusive date ranges, and rows referencing inactive or missing parents.

Each proposed mapping must display the source record, the selected target, the validating relationships, and the administrator's reason. A second authorized reviewer must approve the preview report before apply.

## Apply, audit and rollback

Apply only the approved preview snapshot. Re-check the source row versions and all relationships inside the transaction to prevent a stale preview from being applied. Acquire the stage/year calendar lock for term mappings. Write a mapping audit record for each applied mapping. If any row has changed or fails validation, roll back the full batch and produce a conflict report. Do not delete historical records.

## Implemented administrative workflow (runtime revision 0.2)

The API and academic administration page now expose this workflow. All routes are scoped to the authenticated organization and active branch and require both `academic.structure.manage` and `academic.enrollments.manage`.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/admin/academic/historical-mappings/unmapped` | Lists unassigned levels and terms, target stages, and branch-level counts of dependent legacy rows. |
| `POST /api/v1/admin/academic/historical-mappings/preview` | Accepts explicit level/term selections, validates the complete dependency graph, and records a metadata-only preview batch. It does not change source academic rows. |
| `GET /api/v1/admin/academic/historical-mappings/{batch_id}` | Returns the exact selected mapping, fingerprint, row counts, blockers, and review status. |
| `POST /api/v1/admin/academic/historical-mappings/{batch_id}/apply` | Recomputes the plan under transaction locks, verifies the fingerprint, and applies all scope updates atomically. |
| `GET /api/v1/admin/academic/historical-mappings/{batch_id}/events` | Returns row-by-row before/after audit events for an applied batch. |

A preview batch is marked `ready` only when all currently unmapped StudyLevels and AcademicTerms in the institution are explicitly selected, and every dependent record in the selected branch can inherit one consistent stage/year scope. Otherwise it is `blocked` and cannot be applied. In subsequent branch batches, already mapped levels and terms need not be selected again; the workflow derives the remaining branch-specific group, enrolment, offering, offering-group, and student-course scopes from those verified parents.

Application is a two-person action: the user applying a batch must be different from the user who created its preview. The applying user becomes `reviewed_by`. The server re-reads all candidate rows, obtains the year/stage calendar locks, compares a deterministic fingerprint of source row values and the proposed changes, and marks a changed batch `stale` without applying any row. An applied batch writes one immutable before/after event for each row it changes. It preserves row IDs, statuses, timestamps/history where not modified by the scope update, and does not create students, terms, course records, or enrolments.

The academic administration page provides a JSON-based selection editor: it loads the legacy level/term IDs and stage catalogue, allows the operator to set each explicit stage, previews the dependency graph, and lets a second administrator load and apply the batch. The page intentionally does not infer a stage from legacy level names or sequence numbers.

## Release acceptance criteria

- Every row entering active stage-aware workflows has a complete year/stage scope.
- Unmapped historical rows remain readable but cannot be attached to stage-aware offers, groups, or lecture sessions.
- No partial-null year/stage pairs exist.
- Mapping preview and apply have dedicated API/UI tests, transaction rollback tests, permissions tests, and a restored-snapshot rehearsal.
- Academic Affairs signs off the row-level mapping report and the institution approves the official academic calendar separately.
