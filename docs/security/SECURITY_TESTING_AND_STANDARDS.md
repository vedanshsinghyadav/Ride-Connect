# RideConnect — Security Testing Plan, 22 Test Cases & Secure Coding Standards

---

## 1. Security Testing Toolchain Evaluation

| Tool | Purpose | Fit for RideConnect |
|---|---|---|
| **Pytest + FastAPI TestClient** | Automated auth, RBAC, IDOR, concurrency & privacy regression tests | **Primary (Active)** |
| **Bandit & Ruff (`S` rules)** | Python static application security testing (SAST) | **Recommended in CI** |
| **pip-audit / npm audit** | Known CVE scanning for Python & JS dependencies | **Recommended in CI** |
| **Gitleaks** | Pre-commit / CI secret scanning | **Recommended in CI** |
| **Trivy** | Container image & Dockerfile vulnerability scanning | **Recommended for Phase 9** |
| **OWASP ZAP / Burp Community** | Local authorized DAST against staging/localhost only | **Phase 9 Manual/DAST** |

---

## 2. All 22 Security Test Cases

| # | Test Case | Expected Secure Outcome | Current Status |
|---|---|---|---|
| 1 | **Invalid login attempts** | Returns `401`, logs `LoginHistory(succeeded=False)`, flags suspicious after 3 failures, throttles bursts (`429`). | Partial (logging tested; `429` pending `VULN-02`) |
| 2 | **OTP brute-force attempts** | Locks OTP after 5 wrong attempts (`429`) and expires after 10 min. | **Implemented** (tested in Phase 2) |
| 3 | **Expired access tokens** | Rejected with `401 Unauthorized`. | **Implemented** |
| 4 | **Revoked refresh tokens** | Reuse triggers revocation of ALL user sessions + `AuditLog` + `401`. | **Implemented & Tested** (`test_login_refresh_rotation_and_reuse_detection`) |
| 5 | **IDOR attempts** | Accessing/editing/cancelling another user's `DRAFT` ride, vehicle, or ID doc returns `403`/`404`. | Partial (`VULN-03` flagged on `GET /rides/{id}`) |
| 6 | **BOLA attempts** | Non-owner cannot view private `external_booking_refs` or ride join requests. | **Implemented** (`test_existing_cab_ride_masks_private_ref_in_discovery`) |
| 7 | **Privilege escalation** | Student JWT calling `/verification/admin/*/review` or `/vehicles/admin/*/approve` returns `403`. | **Implemented & Tested** |
| 8 | **SQL injection** | Parameterized SQLAlchemy ORM queries reject `' OR 1=1 --` payloads cleanly. | **Implemented** |
| 9 | **XSS** | React JSX escaping + strict `Content-Type: application/json` + CSP headers prevent script execution. | Planned (CSP in `VULN-05`) |
| 10 | **CSRF** | Bearer JWT in `Authorization` header (not cookies) + strict CORS allowlist. | **Implemented** (CORS tightening in `VULN-05`) |
| 11 | **Unauthorised file access** | Private MinIO/S3 bucket denies public access; signed URLs expire in 300s. | Planned (Phase 5/6 storage wiring) |
| 12 | **WebSocket room hijacking** | Non-participant JWT rejected from `conv:{id}` / `ride:{id}` rooms. | Planned (Phase 5) |
| 13 | **Seat overbooking** | Concurrent accept on last seat yields 1 success + 1 `409 SEATS_UNAVAILABLE`; `available_seats >= 0`. | Planned (Phase 4) |
| 14 | **Duplicate join requests** | Second `PENDING` request for same `(ride_id, requester_id)` returns `409`. | Planned (Phase 4) |
| 15 | **Duplicate payment webhooks** | Identical `(provider, external_event_id)` processed at most once. | Planned (Phase 5) |
| 16 | **Unauthorised GPS access** | Non-participant or post-completion `GET /location` returns `403` / empty. | Planned (Phase 6) |
| 17 | **Location replay** | Stale timestamps older than ride start or `> 30s` drift rejected. | Planned (Phase 6) |
| 18 | **Fake SOS requests** | Rate-limited (`5/min`), authenticated, audit-logged; cannot be cancelled by third parties. | Planned (Phase 6) |
| 19 | **Admin privilege misuse** | Every admin action requires `ADMIN` role + MFA and writes immutable `AuditLog`. | Partial (`AuditLog` active; MFA planned) |
| 20 | **Rate-limit bypass** | IP + user-ID composite key in Redis prevents header-spoof bypass. | Planned (`VULN-02`) |
| 21 | **Sensitive info leakage** | `password_hash`, `phone_encrypted`, `booking_ref_encrypted`, and OTPs never appear in API responses/logs. | **Implemented** |
| 22 | **Secrets committed to GitHub** | `.env` ignored; `.env.example` contains placeholders only; Gitleaks clean. | **Verified** (`.env.example` placeholders only) |

---

## 3. Secure Coding & Pre-Merge Developer Checklist

- [ ] All inputs validated via Pydantic v2 schemas (server-side; never trust client role/user IDs).
- [ ] Every resource endpoint enforces ownership or participant ACL (`403`/`404`).
- [ ] No secrets, API keys, OTPs, or PII in code, logs, or commits.
- [ ] All multi-step state mutations (seat allocation, payments) wrapped in atomic DB transactions.
- [ ] Error responses use safe codes/messages without stack traces.
- [ ] `ruff`, `bandit`, `pip-audit`, and `pytest` pass before merge.

---

## 4. Final MVP Security Acceptance Criteria

The MVP is **not** security-ready until:
1. `VULN-01` through `VULN-05` are remediated and covered by automated pytest tests.
2. Seat allocation concurrency (`DB-04`/`DB-05`), WebSocket room ACLs, consent-scoped GPS expiry, and independent SOS are implemented and tested.
3. Dependency/secret scans (`pip-audit`, `bandit`, `gitleaks`) pass in GitHub Actions CI.
