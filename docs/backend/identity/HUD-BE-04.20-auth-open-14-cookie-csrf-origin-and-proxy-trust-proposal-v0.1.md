# HUD-BE-04.20 — AUTH-OPEN-14 Cookie, CSRF, Origin and Proxy Trust Proposal

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Workstream | HUD-BE-04 / R-05 / AUTH-OPEN-14 |
| Version | 0.1 |
| Status | SECURITY DESIGN RECOMMENDATION — OWNER / SECURITY / DEPLOYMENT ACCEPTANCE REQUIRED |
| Branch | `feature/hudoorak-identity-domain-model-proposal` |
| Related policy | HUD-BE-04.19 session lifetime and revocation |
| Related architecture | Single responsive React application; FastAPI behind Nginx |
| Implementation boundary | No middleware, cookie, CORS, proxy or API change implemented |

## 1. Purpose and current architecture

The accepted product architecture is one responsive web application with React/TypeScript frontend and FastAPI backend, communicating only through versioned HTTP APIs. The pilot deployment design includes Nginx as the HTTPS edge/reverse proxy, with the API private behind that edge.

**Recommended deployment shape for browser authentication:** serve the React application and proxy `/api/v1/*` through the same public origin. This avoids unnecessary cross-origin cookie behavior and simplifies trusted-origin policy. Any future separate frontend/API origin or cloud CDN arrangement must be re-reviewed.

The accepted OpenAPI already marks cookie-authenticated state-changing operations with required CSRF declarations and includes a placeholder cookie name `SESSION_COOKIE_NAME_TBD`. That placeholder must not be deployed.

## 2. Recommended session cookie policy

For the same-origin pilot topology, recommend:

- Cookie name: `__Host-hudoorak_session` (candidate only; final name must be accepted).
- `Secure`: required.
- `HttpOnly`: required.
- `Path=/`: required by the `__Host-` prefix.
- `Domain`: omitted; the cookie is host-only.
- `SameSite=Lax`: candidate same-origin setting; review if legitimate identity flows require cross-site navigation or embedded contexts.
- Cookie expiry: aligned with the server-side absolute session expiry; browser expiry is a usability mechanism and never the security authority.
- No persistent “remember me” extension for the first pilot.
- No session secret in JavaScript, localStorage, sessionStorage, URL, analytics or logs.

The `__Host-` prefix is only valid when the browser-enforced requirements are met: Secure, host-only (no Domain attribute) and Path=/. If the deployment architecture requires subdomain cookie sharing, do not weaken this recommendation informally; perform a separate threat review and consider a different cookie prefix only with an explicit risk decision.

### 2.1 HTTPS and HSTS

- All authenticated traffic must remain on HTTPS, not only the sign-in request.
- Cookies carrying session secrets are never set or accepted over plain HTTP.
- HTTP may redirect to the canonical HTTPS origin, but the redirect endpoint must not process credentials or establish an authenticated session.
- Enable HSTS after HTTPS, certificate, subdomain and redirect coverage have been verified.
- Do not enable `includeSubDomains` or browser preload until every covered subdomain is confirmed to support HTTPS for all relevant clients.

The pilot certificate/DNS, public hostname and HSTS duration remain deployment inputs; this document does not invent them.

## 3. CSRF defense recommendation

Use a server-generated synchronizer token bound to the server-side session. SameSite and origin checks are defense-in-depth, not a replacement for token validation in the recommended design.

Candidate protocol:
1. After successful authentication and any required MFA, the server creates the session and a separate CSRF token.
2. The server returns the CSRF token to the authenticated SPA through an approved response payload or bootstrap response; it is not placed in the session cookie.
3. React keeps the token in memory and sends it in the existing `X-CSRF-Token` header for protected state-changing requests.
4. FastAPI validates the token against the token bound to that exact server-side session.
5. Rotate the CSRF token when the session secret is rotated or the authentication context is re-established.
6. Reject missing, invalid, stale, or cross-session CSRF tokens with a generic authorization/security error.
7. Never place the token in a URL, referrer-visible resource, browser persistent storage, analytics event or log.

Token properties:
- generated with a cryptographically secure random generator;
- at least 256 bits of entropy in its secret form;
- unique per session;
- stored/compared server-side in a safe verifier form;
- not accepted as proof of authentication, User identity, Membership or permission.

### 3.1 Which methods require CSRF validation

- Every cookie-authenticated state-changing operation using POST, PUT, PATCH or DELETE must validate CSRF.
- GET, HEAD and OPTIONS must not make state changes.
- The server must not infer safety from the route name; all operations are reviewed by actual side effect.
- Background jobs and device-to-server bearer-authenticated gate events use their own non-cookie authentication boundary and do not reuse the browser session CSRF token.

Login is a special pre-authentication case because no authenticated session CSRF token exists yet. It still requires strict Origin/Referer and browser request-context checks, and a dedicated pre-authentication defense must be selected before login CSRF testing is considered complete. Do not silently exempt login from all request-origin protections.

### 3.2 Avoid unsafe token bootstrapping

The current accepted OpenAPI contract requires `X-CSRF-Token` on protected cookie-authenticated mutations, but it does not fully define the response field/bootstrap/rotation flow for obtaining the token.

Record this as an explicit contract detail gap:
- Prefer including a CSRF token in the authenticated-session result or a reviewed same-origin bootstrap response.
- Do not invent a new canonical IF ID or endpoint in this proposal.
- Amend the existing response schema/traceability and test the exact field only after security and API contract review.
- The token must not be inserted into a JavaScript-readable authentication cookie as a substitute for the synchronizer pattern.

## 4. Origin and Referer validation

For browser-originated cookie-authenticated mutations:
- If an `Origin` header is present, compare its complete origin tuple (scheme, host and port) to the exact configured trusted origin.
- If Origin is absent, validate Referer against the exact same target origin as the approved fallback policy allows.
- Reject `Origin: null`, malformed values, suffix/prefix lookalikes and untrusted subdomains.
- If neither Origin nor Referer establishes an approved source origin, fail closed unless an explicitly approved alternative CSRF proof is valid.
- Do not treat CORS configuration or a successful OPTIONS preflight as CSRF protection.
- Never reflect arbitrary request Origin into `Access-Control-Allow-Origin`.

For the first pilot, prefer no cross-origin browser API access by serving frontend and backend APIs through the same Nginx origin. If a separate origin is later required, define an exact allowlist of known origins, credential rules and token handling; wildcard CORS with credentials is prohibited.

## 5. Host and reverse-proxy trust

Nginx is the only trusted public reverse-proxy boundary in the pilot architecture. The backend must not assume that arbitrary forwarded headers are authentic.

Required controls:
1. The application server is not directly reachable from public networks; only Nginx can reach its private listener.
2. Nginx removes/overwrites client-supplied `Forwarded`, `X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto` and equivalent headers before forwarding.
3. FastAPI/ASGI proxy-header middleware trusts forwarded headers only from the known Nginx proxy address/network.
4. The accepted Host header set is explicit; unknown Host values are rejected.
5. HTTPS origin reconstruction uses only trusted proxy metadata or a fixed configured public origin; never accept a caller-supplied forwarded host as authoritative.
6. Direct-to-application ingress, alternate load balancer paths, health probes and internal admin paths are reviewed for consistent trust boundaries.
7. DNS, TLS termination, certificate renewal and Nginx configuration are tested together before session cookies are enabled.

Exact IP/network ranges, hostnames, TLS versions and HSTS settings are deployment decisions and remain outside this proposal.

## 6. SameSite and cross-site behavior

The candidate `SameSite=Lax` setting is intended for the proposed same-origin first-pilot web application. It is a browser defense-in-depth control.

- Do not use `SameSite=None` without Secure and a documented cross-site architecture requirement.
- Do not set Domain broadly to `.oiu.edu.sd` or another parent domain without a full review of all subdomains and ownership.
- Do not rely on browser-default SameSite behavior.
- If an external identity provider, university portal redirect, embedded iframe or cross-site frontend is introduced, map the exact navigation/POST flows and re-review cookie and CSRF behavior.

No external university portal cookie or account is reused by Hudoorak.

## 7. Traceability to current API and UI contracts

| API operation | Current contract declaration | Required policy |
|---|---|---|
| `createAuthenticationSession` | SessionCookie is established; login does not yet define a complete pre-auth CSRF bootstrap | Strict trusted-origin/request-context protection; login-CSRF design required |
| `verifyMfaChallenge` | Completes MFA and establishes final session | Rotate/establish session secret and session-bound CSRF token after successful MFA |
| `selectMyMembershipContext` | PUT with required CsrfToken; IF-AUTH-003 | Validate CSRF, User ownership, active Membership, scope and session rotation/context freshness |
| `updateMyProfile` | PATCH with required CsrfToken; IF-USER-002 | Validate CSRF and verified-contact ownership/change rules |
| Password/session revocation and sensitive mutations | Existing operations declare cookie security and relevant CSRF parameters | Apply approved method/origin/CSRF policy to each mutation |

UI surfaces:
- HUD-03.6 sign-in, MFA, recovery and context selection;
- HUD-03.16 profile, security and active-session management;
- HUD-03.17 staff/membership administrative flows;
- HUD-03.18 authorization operations, which remain Draft/non-operational.

No canonical IF ID, operationId, permission key or additional UI action is created here. The CSRF bootstrap response detail requires a reviewed update to the existing contract and screen/error-state traceability.

## 8. Required test obligations

| Test ID | Expected invariant |
|---|---|
| WEBSEC-T01 | Session cookie contains Secure, HttpOnly, Path=/, host-only and approved SameSite value |
| WEBSEC-T02 | Cookie is not set on an HTTP request and authenticated traffic remains HTTPS |
| WEBSEC-T03 | Unknown Host values are rejected |
| WEBSEC-T04 | Forged X-Forwarded-Host/Proto/For values from an untrusted client cannot alter origin or client identity |
| WEBSEC-T05 | Only the configured Nginx proxy can supply trusted forwarded headers |
| WEBSEC-T06 | Origin exact-match accepts only the approved origin tuple |
| WEBSEC-T07 | Origin null/malformed/untrusted suffix/lookalike values are rejected |
| WEBSEC-T08 | Referer fallback validates the exact host/scheme/port and never performs substring matching |
| WEBSEC-T09 | Missing Origin and Referer fails closed unless a valid approved CSRF proof path exists |
| WEBSEC-T10 | Every cookie-authenticated unsafe HTTP method requires valid CSRF |
| WEBSEC-T11 | GET/HEAD/OPTIONS have no state-changing side effects |
| WEBSEC-T12 | CSRF token is unique, unpredictable, session-bound and rejected when replayed across sessions |
| WEBSEC-T13 | CSRF token rotates when the session identifier/context is renewed |
| WEBSEC-T14 | CSRF token is not exposed through URL, persistent browser storage, logs or analytics |
| WEBSEC-T15 | Wildcard CORS with credentials is rejected by deployment/security checks |
| WEBSEC-T16 | Login-CSRF attempts are blocked by the approved pre-auth origin/request-context defense |
| WEBSEC-T17 | Direct public access to FastAPI origin is impossible; only Nginx reaches private backend |
| WEBSEC-T18 | Cross-origin browser behavior is denied unless explicitly allow-listed and validated |
| WEBSEC-T19 | Logout, expiry and revoked sessions clear browser state and fail server-side on subsequent requests |
| WEBSEC-T20 | SameSite behavior is tested on real supported browsers and does not replace the CSRF token/origin checks |

These are proposal-local test obligations, not canonical AC IDs and not executed.

## 9. Decisions and dependencies remaining open

| Decision/dependency | Required authority | Effect |
|---|---|---|
| AUTH-OPEN-14 cookie flags/name/domain/path/SameSite | Security owner + deployment/network owner | Blocks browser session production implementation |
| CSRF synchronizer token/bootstrap/rotation details | Security + backend architect; API contract review | Blocks cookie-authenticated state-changing UI operations |
| Trusted public origin(s) and Host allowlist | Deployment/network owner | Blocks safe origin reconstruction and CORS decisions |
| Nginx forwarded-header trust and direct-ingress controls | Deployment/network owner | Blocks secure session operation behind the proxy |
| Cross-origin requirements, if any | Product + architecture + security | Determines whether same-origin pilot model can be kept |
| AUTH-OPEN-01 and AUTH-OPEN-16 | Security owner | Session lifetime/revocation and password-change/recovery behavior |
| AUTH-OPEN-03/12 | Security owner | MFA step-up and authorization decisions |

## 10. References

1. OWASP Cheat Sheet Series, **Cross-Site Request Forgery Prevention Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html (reviewed 2026-12-14). It recommends synchronizer tokens for stateful applications, custom request headers for API-driven sites, and exact Origin/Referer validation as defense in depth.
2. OWASP Cheat Sheet Series, **Session Management Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (reviewed 2026-12-14). It recommends Secure, HttpOnly, explicit SameSite policy and explains the `__Host-` prefix constraints.
3. OWASP Cheat Sheet Series, **Transport Layer Security Cheat Sheet** — https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html (reviewed 2026-12-14). It recommends Secure cookies and HTTPS across the complete authenticated session.

## 11. Review conclusion

**RECOMMEND SAME-ORIGIN HOST-ONLY SECURE SESSION COOKIE + SESSION-BOUND SYNCHRONIZER CSRF TOKEN + EXACT ORIGIN AND TRUSTED-PROXY VALIDATION.**

The recommendation is consistent with the approved single responsive web application and Nginx edge design. It does not authorize the cookie name, public hostname, CSRF bootstrap contract or middleware. AUTH-OPEN-14 remains OPEN.
