# HUD-BE-04.14 — RG-04 Omdurman Islamic University Admissions Source Discovery Note

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 / AUTH-OPEN-10 |
| Version | 0.1 |
| Status | PUBLIC-SOURCE DISCOVERY — INSTITUTIONAL CONFIRMATION REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Research date | 2026-12-14 |
| Target institution | Omdurman Islamic University — Faculty of Human Development |
| Pilot scope | Al-Arda complex only |
| Data safety | No student records, personal data, credentials or portal content were collected |

## 1. Purpose

This note records publicly discoverable official university systems relevant to AUTH-OPEN-10. It narrows the technical discovery work but does not determine the authoritative admission source, eligible student statuses, data ownership proof, integration protocol, field-level precedence, or institutional reviewer authority.

Only public university pages and their linked service entry points were inspected. No authentication was attempted, no student data was searched, no endpoint was probed, and no integration credential was used.

## 2. Publicly visible official systems

The official OIU website links to several distinct student systems and identifies the Faculty of Human Development as an official college site.

| Public service | Official entry point | What the public page establishes | What it does not establish |
|---|---|---|---|
| University website | `https://www.oiu.edu.sd/` | The university publishes links to student registration, academic registration, results, student number lookup, and the student services portal; it lists the Faculty of Human Development | No machine integration contract, source-of-truth declaration or data-sharing permission |
| Student services portal | `https://portal.oiu.edu.sd/` | The login page identifies an electronic student services portal and describes a student dashboard | No public API, export format, or field authority |
| Academic admission/registration system | `https://reg.oiuictc.com/login` | The page identifies itself as the university's academic admission and registration system and presents a username/password login | No public API specification, supported export format, source vendor, or access authorization |
| Student registration-data completion | `https://student.oiuictc.com/` | The university home page links this as the student registration-data completion service | The current page did not expose its authenticated workflow during this read-only discovery |
| Student-number lookup | `https://stdnumber.oiu.edu.sd/` | The page asks for a student name and college to search for a student number | This is not an authoritative machine interface and must not be treated as proof of identity or scraped to populate Hudoorak |
| ICTC service hub | `https://oiuictc.com/` | Public search indexing describes student, academic, employee and HR-related service categories | Its current integration capability, system ownership and authoritative database boundaries need confirmation through OIU ICTC |

The official university site is the navigation source used to confirm these links. Service pages may be separately hosted subdomains; a public login page or visible link is not authorization to automate access or reuse credentials.

## 3. Current public login observations and privacy consequence

The public student services portal login page currently asks for:
- university student number;
- national number.

The page also indicates that a value of `0` may be entered when the student's details are incomplete.

The academic admission/registration login page is a separate interface and asks for username and password.

These are observations of public login forms only. They do not prove which identifiers are authoritative in the backend, whether the national number is stored or matched, or whether the portals share one database.

**Hudoorak must not copy the national number into its own User, Student or admission-source model based only on this login form.** A national identifier is highly sensitive. It is not an approved Hudoorak matching key or identity proof under the current requirements. Any proposal to collect it would require a separate explicit requirement, lawful-purpose/data-protection review, minimization decision and secure handling policy.

Likewise, the public name/college student-number lookup page must not be scraped, enumerated or used as identity verification. A public search form is not an authorized integration API.

## 4. Historical vendor reference — do not assume current responsibility

An official OIU publication titled “حفل إطلاق مشاريع التحول الرقمي والتوقيع على عقد تطوير نظم الجامعة الأكاديمية والإدارية” identifies a software company named `شركة إطمئن لهندسة البرمجيات` as the developer involved in a first-phase contract. The described scope included academic admission/registration, results and certificates, as well as several administrative systems.

This is historical public evidence only. The page content available in this discovery does not establish:
- that the same vendor currently operates or maintains the live academic registration portal;
- that the 2026/2027 portal uses the same product or deployment;
- that this vendor has authority to provide Hudoorak integration;
- that any API, database connection, export or service account is available.

Do not contact the historical vendor as the presumed current operator or design a direct database integration based on this announcement. The current system owner must be confirmed by OIU's General Administration of Information and Communications Technology and the Scientific Affairs / Admissions and Registration authority.

## 5. Engineering recommendation for AUTH-OPEN-10

Continue to support the already-approved dual-source product direction:
1. authorized CSV/XLSX import;
2. integration with an existing academic/admissions system.

For this institution, the public evidence suggests a candidate academic portal at `reg.oiuictc.com`, but the actual supported integration method remains unverified.

Recommended integration preference:

1. **Official supported API** — use only if OIU ICTC confirms the API, supported version, authentication method, permitted fields, rate limits, network controls and data-processing authority in writing.
2. **Authorized export/import** — use an institution-generated CSV/XLSX export from the authoritative system, delivered through an approved secure process, with versioned mappings and import audit.
3. **No browser automation or portal scraping** — do not automate the public login or student-number lookup pages, harvest student records, reuse a human account, or reverse-engineer undocumented endpoints.
4. **No direct database integration by default** — any direct database access would require a separately authorized architecture, read-only scoped service identity, data minimization, network/security review and a documented support contract. It is not the default recommendation.
5. **Manual supervised exception path** — ambiguous or unsupported student ownership remains quarantined for an authorized institutional reviewer; no automatic User merge, Student reassignment or membership activation.

The two source types may operate concurrently only after the institution establishes the authoritative source per field and explicit precedence rules. “Last update wins” is prohibited for identity-critical fields.

## 6. Institutional questions still required

The following must be answered by named OIU authorities, not inferred from public web pages:

| Question | Required authority | Why it matters |
|---|---|---|
| Is `reg.oiuictc.com` the current authoritative admissions/registration system for Faculty of Human Development at the Al-Arda pilot? | OIU Scientific Affairs / Admissions and Registration | Identifies the true source system and supported population |
| Who currently owns, operates and supports that system? | OIU ICTC | Confirms system owner and vendor/support responsibilities |
| Is a documented, supported API available? If not, which authorized CSV/XLSX export can be issued? | OIU ICTC + Admissions and Registration | Determines the approved integration method |
| Which exact source fields define the admitted/registered Student record and its stable external key? | Registrar/data owner | Defines source-scoped identity without relying on names |
| Which admission and registration status codes are eligible for Hudoorak linking? | Registrar | Establishes a policy allowlist; unknown statuses remain ineligible |
| What proves the claimant owns the exact admission record? | Registrar + security owner | Prevents account takeover and mistaken identity linking |
| Which source is authoritative for each field when import and academic integration disagree? | Registrar/data owner | Prevents conflicting sources from overwriting identity-critical facts |
| May Hudoorak process national identifiers at all? | Data-protection/legal authority + product owner | Default remains no collection/no ingestion absent approved purpose and controls |
| Who may review ambiguous/colliding claims, and who appoints that reviewer? | Admissions/Registrar + institution management | Needed for reviewer workflow and AUTH-OPEN-09/12 |

## 7. Existing requirement and workflow alignment

- The owner-approved dual-source strategy remains unchanged: CSV/XLSX and academic-system integration may be configured independently or together.
- This research does not add a source-management API operation or a canonical IF ID.
- The existing candidate `AdmissionSource`, `AdmissionSourceConfig`, `AdmissionImportBatch` and `AdmissionSourceRecord` tables in HUD-BE-04.10 remain proposals only.
- AUTH-OPEN-10 remains OPEN/CRITICAL.
- AUTH-OPEN-07 remains open for contact ownership/release/collision details.
- AUTH-OPEN-09 reviewer authority and AUTH-OPEN-12 RBAC remain open.
- No student records were imported, copied, searched, or retained.
- No API endpoint, credential, database connection, production vendor relationship or integration is approved by this note.

## 8. Sources reviewed (official university domains)

1. Omdurman Islamic University main website — `https://www.oiu.edu.sd/` — services directory and Faculty of Human Development listing.
2. OIU Student Services Portal — `https://portal.oiu.edu.sd/` — public login page.
3. OIU Academic Admission and Registration System — `https://reg.oiuictc.com/login` — public login page.
4. OIU Student Registration Data Completion — `https://student.oiuictc.com/` — official site entry point.
5. OIU Student Number Lookup — `https://stdnumber.oiu.edu.sd/` — public lookup form.
6. OIU digital transformation announcement — `https://fcsit.oiu.edu.sd/site/new-detail?id=1434` — historical first-phase academic/administrative systems contract announcement.
7. OIU ICTC service hub — `https://oiuictc.com/` — publicly indexed service categories.

## 9. Review conclusion

**PUBLIC SOURCE DISCOVERY COMPLETE — INSTITUTIONAL SOURCE AUTHORITY AND INTEGRATION CONTRACT NOT CONFIRMED.**

The research establishes that the university publicly exposes distinct student-services and academic admission/registration entry points. It does not establish the authoritative backend record, current vendor, API/export access, status eligibility, or legal authority to process student data.

AUTH-OPEN-10 remains OPEN/CRITICAL and RG-04 remains BLOCKED. No runtime, API, schema, migration, credential or data access was performed.


## 10. Updated public-source check — 2026-12-14

A second read-only review of the current official university pages confirmed and refined the public entry-point inventory:

- The current OIU home page's electronic-services section links separately to the student registration-data completion service, electronic academic registration, electronic results, student-number lookup, and the student services portal. It also lists the Faculty of Human Development among the university colleges.
- The academic registration login at `reg.oiuictc.com/login` identifies itself as the OIU Academic Admission and Registration System and presents a username/password login. No public API specification or machine integration instructions were visible in the reviewed page.
- The registration-data completion entry point `student.oiuictc.com` is linked from the official university site. Its publicly indexed login currently asks for a university number. Search indexing also surfaced a new-admission instruction describing a form-number-to-student-number prefix for one admission cohort. Treat that as cohort-specific presentation guidance only: do not hard-code the prefix, infer a stable identity key from it, or apply it to the Al-Arda pilot population without Registrar confirmation.
- The university's digital-services hub currently describes multiple student, academic, administrative and graduate service portals. This confirms a multi-system environment, not a single unified source or a supported integration API.
- An official OIU ICTC announcement about launching the student portal describes services such as profile/basic data, results, courses, fees/receipts, certificates, schedules and examinations. Those are student-portal capabilities; they do not establish that the portal is the authoritative admission source or exposes data to Hudoorak.
- Public announcements for special admission categories during academic year 2026/2027 are category-specific. They do not establish the regular Faculty of Human Development pilot's eligibility status mapping.

**Updated engineering conclusion:** retain `reg.oiuictc.com` as the first system for OIU ICTC/Registrar to confirm or reject as the authoritative source for the pilot. The official links prove the existence of separate entry points only. The currently visible login screens do not publish a machine API contract. Until a named university authority confirms the source, source-specific key, eligible statuses, field ownership and approved API/export, AUTH-OPEN-10 remains OPEN/CRITICAL.

Privacy controls remain unchanged:
- Do not automate browser login, scrape pages, enumerate student numbers or reuse a staff/student account.
- Do not collect national identifiers simply because another OIU service requests them for its own workflow.
- Do not use the student-number lookup as an identity-proofing or admission reconciliation interface.
- Do not treat a university-number prefix, name, college label or portal access as proof that the claimant owns a particular admission record.

No authenticated page was accessed, no API endpoint was probed, and no student record, credential or personal data was collected.

### Additional official pages reviewed

8. OIU home page — `https://oiu.edu.sd/?language=ar` — current navigation to distinct student/admission services and Faculty of Human Development listing.
9. OIU digital services hub — `https://oiuictc.com/` — public service-directory entry point.
10. OIU ICTC student portal launch announcement — `https://gaict.oiu.edu.sd/site/pages?id=4205` — published student-portal service summary.
11. OIU Student Services Portal — `https://portal.oiu.edu.sd/` — public authentication entry point.
12. OIU Student Registration Data Completion — `https://student.oiuictc.com/` — public indexed university-number entry screen.
13. OIU Academic Admission and Registration System — `https://reg.oiuictc.com/login` — public login entry point.
14. OIU 2026/2027 special-admission announcement — `https://www.fic.oiu.edu.sd/site/pages?id=5030` — category-specific notice; not treated as general pilot eligibility policy.


## 11. Second public-source comparison — current service directory and alternate registration host (2026-12-14)

A current public-source comparison was performed against the official university website and the public ICTC service directory.

### 11.1 Official OIU website navigation

The official OIU homepage currently lists the electronic services separately:
- student registration-data completion: `student.oiuictc.com`;
- academic electronic registration: `reg.oiuictc.com`;
- results: `result.oiuictc.com`;
- student-number lookup: `stdnumber.oiu.edu.sd`;
- student services portal: `portal.oiu.edu.sd`.

It also identifies the Faculty of Human Development as an official college. The site describes registration completion steps for new students, including form completion, health examination, college review, fee payment and student-card issuance. These steps suggest that a portal record or form submission alone may not mean that the student is fully registered; the registrar must define the exact eligibility state transition used by Hudoorak.

### 11.2 ICTC digital services directory

The public ICTC digital services directory currently describes itself as a unified university services gateway and lists 20 portals/services grouped under main gateways, website services, academic systems, administrative/financial systems and graduate services. The public directory includes categories for:
- the student academic-services portal;
- supervisor/administrative login;
- university-number lookup and registration completion;
- admission and registration;
- results and certificates;
- human resources.

This confirms that OIU operates a multi-system service landscape. It does **not** prove that all services share one database, that the same source is authoritative for admission and current enrollment, or that Hudoorak is permitted to access any system API.

### 11.3 Alternate registration-completion host

A publicly indexed OIU registration-completion page is also exposed at `https://ereg.oiu.edu.sd/`. Its indexed login screen asks for a university number and displays the same type of cohort-specific number-prefix example seen on the `student.oiuictc.com` service. The host was not independently accessible to the read-only browser during this check, and the public evidence does not establish whether it is an alias, replacement, duplicate entry point or a separate deployment.

**Do not treat `ereg.oiu.edu.sd` or `student.oiuictc.com` as the canonical integration endpoint based solely on their visible login forms.** OIU ICTC must confirm the current host, system owner, authoritative backend, supported API/export and source-record key. Do not hard-code the displayed admission-cohort prefix into Hudoorak; it may be cohort-specific and is not a globally stable identifier.

### 11.4 Updated system-source finding

The public-source evidence now shows at least three distinct functional domains: student-facing academic services, academic admission/registration, and registration-data completion. These domains may be connected operationally, but the public pages do not establish the authoritative point at which a person becomes an eligible Student for attendance purposes.

For the Al-Arda pilot, the Registrar must explicitly identify:
1. whether the academic admission/registration system or a later completed-registration/confirmation source is authoritative for student eligibility;
2. the exact status/event that qualifies a student for Hudoorak linking;
3. whether a stable, source-scoped external record key is available;
4. which source/field is authoritative when the admission and student-services portals disagree;
5. whether a documented API is available or whether OIU will issue a permitted CSV/XLSX export.

AUTH-OPEN-10 remains OPEN/CRITICAL. No portal was authenticated, scraped, probed or queried for student records, and no credential or personal information was collected.

### Additional public references reviewed

15. OIU official homepage current service directory — `https://www.oiu.edu.sd/` — distinct links to student registration-data completion, academic registration, results, student-number lookup and student-services portal.
16. OIU ICTC public digital-services directory — `https://oiuictc.com/` — 20 listed service portals grouped by functional domain.
17. OIU alternate indexed registration-completion host — `https://ereg.oiu.edu.sd/` — public login/search-index entry only; browser access was unavailable, so host equivalence remains unverified.
18. OIU academic admission/registration login — `https://reg.oiuictc.com/login` — username/password page, without a public machine API specification.
