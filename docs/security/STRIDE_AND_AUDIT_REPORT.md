# RideConnect — STRIDE Threat Model, Dependency Audit & Vulnerability Register

---

## 1. STRIDE Threat Model (Prioritized Critical & High Risks)

| ID | Category | Target | Threat & Attack Scenario | Impact | Likelihood | Severity | Mitigation | Test Method |
|---|---|---|---|---|---|---|---|---|
| **T-01** | **Tampering / DoS** | Seat Allocation | Concurrent `accept` requests race to overbook `available_seats < 0`. | High | Medium | **CRITICAL** | `SELECT ... FOR UPDATE` row lock + `CHECK (available_seats >= 0)`. | Concurrent `asyncio` / thread test on last seat |
| **T-02** | **Info Disclosure** | Verification Docs & Cab PNRs | Unauthenticated or IDOR access to `student_verifications` or `external_booking_refs`. | High | Medium | **CRITICAL** | Private S3/MinIO bucket, 300s signed URLs, owner/admin-only DTO projection. | IDOR test requesting another user's doc/ride ref |
| **T-03** | **Spoofing / EoP** | Refresh Tokens | Attacker replays stolen refresh token after legitimate rotation. | High | Medium | **HIGH** | Refresh token rotation + reuse detection revoking all user sessions. | Pytest reuse-detection test (implemented & passing) |
| **T-04** | **Info Disclosure** | Live GPS (`ride_location_shares`) | Stalker queries location before ride starts, after completion, or without being a participant. | High | Medium | **HIGH** | Consent flag + active participant ACL + automatic `expires_at` on end/cancel. | Query `/location` as non-participant & post-completion |
| **T-05** | **Tampering / Repudiation** | Payment Webhooks | Attacker replays or forges Razorpay webhook to mark contribution `VERIFIED`. | High | Low | **HIGH** | HMAC signature verification + `UNIQUE(provider, external_event_id)`. | Replay identical webhook payload twice |
| **T-06** | **EoP** | Admin & Verification APIs | Student calls `/admin/*` or `/verification/admin/*/review` via tampered client role. | High | Low | **HIGH** | Server-side `require_roles("ADMIN")` from DB + Admin MFA + `AuditLog`. | Student JWT calling admin endpoint (`403`) |
| **T-07** | **Info Disclosure** | WebSocket Chat | Unauthorized user subscribes to `conv:{id}` or `ride:{id}` room. | Medium | Medium | **HIGH** | Handshake JWT + DB membership check before room subscription. | Connect WS with non-participant JWT |
| **T-08** | **DoS / Spoofing** | Auth / OTP | Brute-force login or OTP flooding against UPES student accounts. | Medium | High | **HIGH** | Redis sliding-window rate limit + 5-attempt OTP cap + suspicious login flag. | Burst >10 logins / >5 OTPs (`429`) |
| **T-09** | **Tampering / EoP** | AI/ML Chatbot | Prompt injection attempts to trick chatbot into approving join request or blocking SOS. | High | Medium | **MEDIUM** | AI service has zero write authority; SOS bypasses AI completely. | Prompt injection payload + stopped AI service SOS test |

---

## 2. OWASP API Security Top 10 (2023) Assessment

- **API1 (BOLA/IDOR)**: Mitigated on `/rides/{id}/cancel`, `/rides/{id}/publish`, `/vehicles`, `/verification`; **Gap found** on `GET /rides/{id}` for `DRAFT`/`female_only` rides (see `VULN-03`).
- **API2 (Broken Auth)**: Mitigated via Argon2id, 15m JWT, rotating refresh tokens; **Gap found** on missing `/auth/login` rate-limit enforcement (`VULN-02`) and dev secret fallback (`VULN-01`).
- **API3 (Broken Object Property Level Auth)**: Mitigated via strict Pydantic v2 input schemas and `_serialize_ride` projection; **Gap found** on `PATCH /rides/{id}` cost/date invariants (`VULN-04`).
- **API4 (Unrestricted Resource Consumption)**: Redis rate limiter specified, not yet wired in FastAPI middleware (`VULN-02`).
- **API5 (Broken Function Level Auth)**: Mitigated via `require_roles("ADMIN")` (verified by `test_student_verification_rbac_and_audit_log`).

---

## 3. Observed Vulnerability Register (Read-Only Audit of Current Repo)

> Every finding below was directly observed in the current repository files during this audit.

| ID | Severity | Finding & Evidence | Remediation Recommendation |
|---|---|---|---|
| **VULN-01** | **HIGH** | **Hardcoded Dev Secret Defaults Without Non-Dev Startup Guard** — `backend/app/core/config.py:16,22` sets default `JWT_SECRET_KEY` and `DATA_ENCRYPTION_KEY` without raising an error if `APP_ENV != "development"`. | Add Pydantic `@model_validator` in `Settings` that refuses startup in `staging`/`production` if default secrets are active. |
| **VULN-02** | **HIGH** | **Missing Rate Limiting on `/auth/login` & `/auth/verify-otp` IP Bursts** — `backend/app/modules/auth/router.py:124,164` flags `suspicious_flag` after 3 failures but does not throttle or return `429` on brute-force login bursts. | Add Redis/in-memory sliding-window rate limiter dependency (`10 req / 15 min` on login, `5 req / 10 min` on OTP). |
| **VULN-03** | **MEDIUM** | **Missing `DRAFT` & `female_only` Access Guard on `GET /api/v1/rides/{ride_id}`** — `backend/app/modules/rides/router.py:226-235` masks `external_cab` private ref for non-owners, but still returns `DRAFT` or `female_only` ride metadata to any authenticated student with the UUID. | Return `404`/`403` when `ride_status == "DRAFT"` and `not is_owner`, or when `preferences.female_only` and requester gender != `"FEMALE"`. |
| **VULN-04** | **MEDIUM** | **Missing Cross-Field & Future-Date Validation on `PATCH /api/v1/rides/{ride_id}`** — `backend/app/modules/rides/router.py:183-190` updates `departure_at` and `suggested_contribution` without verifying future timestamp or `suggested_contribution <= total_cost`. | Re-validate `departure_at > now()` and `suggested_contribution <= total_cost` after applying partial updates. |
| **VULN-05** | **MEDIUM** | **Permissive CORS Methods/Headers & Missing Security Headers** — `backend/app/main.py:22-28` sets `allow_methods=["*"]`, `allow_headers=["*"]` and lacks `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`. | Restrict `allow_methods` & `allow_headers` explicitly and add security headers middleware. |
| **VULN-06** | **MEDIUM** | **Unpinned `>=` Dependencies & Missing Security Scanners in CI** — `backend/requirements.txt` uses `>=`; `.github/workflows/ci.yml` lacks `pip-audit`, `bandit`, and `gitleaks`. | Generate pinned lockfile (`pip freeze` / `uv.lock`) and add `pip-audit` + `bandit` + `gitleaks` jobs to `ci.yml`. |
| **VULN-07** | **LOW** | **`.gitignore` Excludes `venv/` but Not `.venv/`** — `.gitignore` line 7 lists `venv/`, while local setup created `backend/.venv/`. | Add `.venv/` to `.gitignore`. |

---

## 4. Dependency & Supply-Chain Assessment

- **Python (`backend/requirements.txt`)**: Core security libraries (`argon2-cffi`, `PyJWT`, `cryptography`, `pydantic`, `sqlalchemy`) are current and appropriate; lockfile pinning + `pip-audit` needed in CI.
- **Frontend (`frontend/package.json`)**: Minimal dependency footprint (`react`, `react-dom`, `vite`, `typescript`); add `npm audit --audit-level=high` to CI once `package-lock.json` is generated.
- **Containers (`docker-compose.yml`)**: Uses official `postgis/postgis:16-3.4`, `redis:7-alpine`, `minio/minio:latest`; pin `minio` to a dated release tag and bind DB/Redis ports to `127.0.0.1` for local dev.
