# HUD-BE-04.41 — Global User and Multiple Memberships Decision Record

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / RG-04 — Identity persistence design |
| Version | 0.1 |
| Status | ACCEPTED PRODUCT / DOMAIN DECISION — PERSISTENCE DESIGN ONLY |
| Accepted on | 2026-12-17 |
| Branch | feature/hudoorak-membership-resolver-fastapi-boundary |
| Related | HUD-BE-04.8, HUD-BE-04.10, HUD-BE-04.16, HUD-BE-04.39, HUD-BE-04.40 |
| Implementation effect | No ORM, migration, endpoint, permission grant, RLS policy, or runtime activation authorized by this record |

## 1. Decision

The product owner accepts the following identity-domain rule:

**One natural person has one global Hudoorak User account. That User may have multiple independent Membership relationships with different Organizations.**

The User account is not owned by, duplicated for, or embedded inside a single Organization. Membership represents the relationship through which that User participates in an Organization and, where applicable, a specific Branch.

This decision records the global identity and multiplicity principle only. It does not approve every field, identifier format, lifecycle transition, contact policy, role model, or physical database constraint in the referenced proposals.

## 2. Accepted invariants

1. **Global User:** one canonical Hudoorak User identity per person, subject to the approved account-recovery and identity-proofing process. Name, phone, email, student number, or fuzzy similarity alone must never trigger account merging.
2. **Multiple Memberships:** one User may hold separate Memberships in multiple Organizations.
3. **Membership ownership:** every Membership belongs to exactly one User and exactly one Organization.
4. **Optional Branch scope:** a Membership may be Organization-scoped or Branch-scoped. A Branch-scoped Membership must refer to a Branch belonging to the same Organization.
5. **Single selected context:** each protected request is evaluated against exactly one selected, server-revalidated Membership context. Memberships are never unioned to expand authority.
6. **Session selection is not authority:** a client-provided membership identifier is only a selection request. The server must resolve the authenticated User from the validated session and verify that the selected Membership belongs to that User and is currently eligible.
7. **Separate academic and employment records:** Student and Employee remain domain records, not User account types. Their identity-linking mechanisms require their own approved persistence design.
8. **No implicit permissions:** Membership establishes relationship and scope; it does not by itself grant permissions. Role/permission authorization remains subject to AUTH-OPEN-12 and the approved permission catalogue.
9. **Historical integrity:** suspending or ending a Membership must not delete the global User, Student, Employee, attendance history, or audit evidence.

## 3. Conceptual model

```text
                         +------------------+
                         |       USER       |
                         | global identity  |
                         +------------------+
                                  |
                    one User may have many
                                  |
              +-------------------+-------------------+
              |                   |                   |
       +-------------+     +-------------+     +-------------+
       | Membership |     | Membership |     | Membership |
       |     A      |     |     B      |     |     C      |
       +-------------+     +-------------+     +-------------+
              |                   |                   |
        Organization A      Organization B      Organization C
              |
       optional Branch scope
```

The conceptual relationship is one User to many Memberships. Each Membership has one Organization and at most one Branch scope.

## 4. Request-context rule

The existing application boundary remains the intended orchestration point:

- `backend/modules/identity/api/dependencies.py` — `get_identity_unit_of_work`
- `backend/modules/identity/application/request_context.py` — `resolve_request_authorization_subject`
- `backend/modules/identity/ports/contracts.py` — `SessionAuthenticatorPort`, `MembershipContextPort`, and `UnitOfWorkPort`

The required flow is:

```text
HTTP credential
  -> validate server-side Session
  -> obtain authenticated User and Session-selected Membership reference
  -> reload that Membership for the authenticated User
  -> verify current state and Organization/Branch relationship
  -> construct one AuthorizationSubject
  -> bind it to the same active UnitOfWork
  -> execute the protected operation
```

No independent Engine connection may be used for the identity bootstrap reads or protected repositories participating in that UnitOfWork. The existing FastAPI tests use deterministic fakes; they do not prove persistent Session or Membership adapters exist.

## 5. Decisions deliberately not made

The following remain open and must not be inferred from this acceptance:

- Physical primary-key format for new identity records and opaque-to-legacy identifier mapping (AUTH-OPEN-13).
- Verified phone/email normalization, uniqueness, recovery, and contact-release rules (AUTH-OPEN-07).
- Session credential channel, cookie/header policy, CSRF/origin controls, expiry, rotation, revocation, and context-version consistency (AUTH-OPEN-01, AUTH-OPEN-14, AUTH-OPEN-16).
- Membership lifecycle vocabulary, suspension/ending/reactivation, branch transfer, and institutional authority to grant or end a Membership (AUTH-OPEN-12 and related lifecycle decisions).
- Whether Organization-scoped and Branch-scoped Memberships may coexist for the same User within one Organization, and whether multiple Branch Memberships are permitted there. See HUD-BE-04.16; institutional acceptance is still required.
- Role assignment, permission combination, delegation, and effective RBAC.
- StudentIdentityLink and Employee persistence details and cardinality beyond the accepted separation of those domain concepts from User.
- Final PostgreSQL table definitions, indexes, constraints, migration ordering, and data backfill.

## 6. Implementation boundaries

This decision authorizes the next **design** increment to refine the User / Session / Membership persistence contract against the existing HUD-BE-04.8, HUD-BE-04.10, HUD-BE-04.16 and HUD-BE-04.40 documents.

It does **not** authorize:
- creating SQLAlchemy ORM models;
- writing or running Alembic migrations;
- modifying existing Organization, Branch, Student, or attendance tables;
- adding a production session credential extractor;
- activating the identity runtime or mounting protected routes;
- creating or granting roles/permissions;
- enabling RLS or changing database GRANTs;
- merging another branch or changing the current Git branch.

Those changes require their own reviewed design, explicit gate completion, and verification.

## 7. Acceptance and next gate

**Accepted:** global User identity with multiple independent Organization Memberships and exactly one server-revalidated Membership context per protected request.

**Next gate:** produce a field-level persistence contract for User, Session, and Membership, including identifiers, lifecycle state, ownership constraints, indexes, foreign keys, and the mapping to existing Organization/Branch records. Resolve the open decisions above before producing executable ORM models or migrations.

RG-04 remains in design; persistent identity is not implemented by this decision.
