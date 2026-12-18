# HUD-TEST-READY-001 — Local Test Readiness

**Status:** Prepared; local execution pending  
**Target repository:** MohamedOmer00/Hudoorak-SmartAttendance  
**Target branch:** chore/hudoorak-local-test-readiness  
**Baseline commit:** 87dd525a558ad89e1f99086de5188d51faaaac02

## 1. Purpose

Prepare a safe, repeatable first local test of Hudoorak before changing application code. This document separates environment verification from functional testing and defect repair.

## 2. Safety boundaries

Until the test baseline is approved:

- Do not run Alembic upgrade, downgrade, or any database migration.
- Do not delete, reset, seed, or overwrite the existing SQLite database or biometric files.
- Do not merge the 21-commit remote difference into the user's existing local branch.
- Do not use production or real student/employee data.
- Keep camera/face-recognition tests separate from API startup tests.
- The PostgreSQL migration chain is not the SQLite prototype migration path. The later PostgreSQL-only revisions must not be run against the local SQLite database.

## 3. First local preflight (read-only)

Run these commands in PowerShell. They inspect the current local checkout and environment; they do not change project files or database state.

```powershell
Set-Location 'D:\SmartAttendance'
Write-Host "`n=== GIT STATE ==="
git status --short --branch
git branch --show-current
git rev-parse HEAD
git remote -v

Write-Host "`n=== DISK SPACE ==="
Get-PSDrive -Name C,D | Select-Object Name,Free,Used

Write-Host "`n=== PYTHON ENVIRONMENT ==="
& 'C:\SmartAttendance-venv\Scripts\python.exe' --version
& 'C:\SmartAttendance-venv\Scripts\python.exe' -m pip --version

Write-Host "`n=== CORE IMPORT CHECK ==="
& 'C:\SmartAttendance-venv\Scripts\python.exe' -c "import fastapi, sqlalchemy, alembic; print('fastapi', fastapi.__version__); print('sqlalchemy', sqlalchemy.__version__); print('alembic', alembic.__version__)"

Write-Host "`n=== PROJECT ENTRYPOINT ==="
Test-Path '.\backend\main.py'
Test-Path '.\alembic.ini'
```

### Expected observations

- Git status should show whether the current checkout is clean. Do not proceed with a branch switch if there are uncommitted changes.
- The active branch and HEAD must be recorded before switching to the test-readiness branch.
- C: and D: free space must be visible before installing packages or starting a database service.
- The Python command should report the interpreter and package versions. An import failure is a test finding; do not fix it by installing packages until the environment and available disk space have been reviewed.
- Both entrypoint paths should return True.

## 4. Next test sequence (not yet executed)

1. **Checkout verification:** fetch the test-readiness branch and switch only after confirming a clean worktree; verify its HEAD equals the documented baseline plus the documentation commit.
2. **Dependency audit:** compare installed packages against the repository's declared dependency sources. Do not assume a missing requirements.txt or pyproject.toml can be replaced by an invented dependency list.
3. **API smoke test:** start the FastAPI app on loopback only, confirm the health endpoint and OpenAPI document, then stop the server cleanly.
4. **Automated tests:** identify the repository's actual test configuration and run the safe non-destructive test subset.
5. **Database inspection:** confirm the local database dialect and Alembic revision without upgrading or downgrading.
6. **Identity and authorization tests:** exercise membership resolution, session context, role boundaries, and cross-organization denial using disposable test data only.
7. **Attendance workflow tests:** test duplicate prevention, manual fallback, corrections, and missing-exit handling.
8. **Camera/biometric tests:** only after API and database checks pass; use consenting test subjects and non-production data.

## 5. Evidence to record

For each test, record:

- Test ID and date/time
- Exact command or user action
- Expected result
- Actual result
- Pass / Fail / Blocked
- Error output (redact tokens, passwords, connection strings, personal data)
- Whether the test changed persistent data

## 6. Current known blockers and review items

These are review findings, not claims that a live exploit has been demonstrated:

- Gate events need stronger database references to their attendance device and attendance point.
- Gate state last_event_id needs a composite integrity guarantee tying the event to the same organization, branch, and student.
- Current RLS policies have not demonstrated effective tenant isolation.
- The runtime INSERT grant on retention holds should not permit pre-populating release fields.
- Identity ORM models exist, but the reviewed branch did not yet contain the migration that creates the four identity tables.
- The later migration chain is PostgreSQL-oriented; SQLite is not a substitute for validating that chain.

## 7. Exit criteria before defect repair

Do not start code repair until:

- The exact local commit and branch are known.
- The worktree is clean or all local changes are safely preserved.
- Disk and Python environment checks are recorded.
- API startup and health checks have a reproducible result.
- Automated test results are captured.
- Database dialect and current Alembic revision are known without changing them.
- Findings are classified as confirmed, potential, or not yet tested.
