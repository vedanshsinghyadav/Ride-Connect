# RideConnect — Cybersecurity Architecture & Security Controls (v1.1)

> **Scope**: Student Ride Discovery & Sharing Platform (`EXISTING_CAB` & `PERSONAL_VEHICLE`).  
> **Security Posture**: Defense-in-depth across Identity, Resource-Level RBAC, Atomic Transactions, Consent-Scoped GPS, Private Object Storage, Independent SOS, and Isolated AI/ML.

---

## 1. Cybersecurity Architecture Overview

1. **Edge & Transport**: TLS 1.3 / HTTPS termination, strict CORS origin allowlist, security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `HSTS`), and Redis sliding-window rate limiting.
2. **Identity & Authentication**:
   - **Passwords**: Argon2id (`argon2-cffi`)—never plaintext or unsalted hashes.
   - **Tokens**: Short-lived JWT access tokens (`15 min`, HS256/RS256) + rotating refresh tokens (`7 days`, SHA-256 hashed in `user_sessions`). Reuse of a revoked refresh token immediately revokes **all** active sessions for that user and logs `REFRESH_TOKEN_REUSE_DETECTED`.
   - **OTP**: 6-digit CSPRNG (`secrets.randbelow`), SHA-256 hashed, `10 min` TTL, max `5` verification attempts.
   - **Admin MFA**: Mandatory TOTP 2FA for `ADMIN` accounts before accessing verification queues, user suspension, or audit logs.
3. **Authorisation Matrix (RBAC + Resource Ownership)**:

| Resource / Action | Passenger | Ride Owner | Verified Student | Admin |
|---|---|---|---|---|
| Search `PUBLISHED` rides | Own gender/verified gates | Own gender/verified gates | Full eligible search | Read + Moderate |
| Post `EXISTING_CAB` / `PERSONAL_VEHICLE` | Denied (unless verified) | Yes (verified required) | Yes | Moderate / Cancel |
| View `external_booking_refs` | Denied | Own ride only | Denied | Audit-logged read |
| Accept / Reject `JoinRequest` | Denied (`403`) | Own ride only | Denied | Denied |
| Withdraw `PENDING` `JoinRequest` | Own request only | Denied | Own request only | Denied |
| View Ride Group Chat | Confirmed participants only | Own ride only | Confirmed only | Incident audit only |
| Read `ride_location_shares` | Active confirmed only | Active ride only | Active confirmed only | Active SOS only |
| Approve Student ID / Suspend User | Denied (`403`) | Denied (`403`) | Denied (`403`) | Yes (MFA + `AuditLog`) |

4. **Document Storage Security (Student IDs, RC, DL, Incident Evidence)**:
   - Stored in private MinIO/S3 buckets (`rideconnect-private-docs`) with server-side encryption (SSE).
   - Strict server-side MIME + magic-byte validation (`image/jpeg`, `image/png`, `application/pdf`, max `5 MB`).
   - Accessed exclusively via short-lived (`300s`) pre-signed URLs after RBAC check + `AuditLog` write.
5. **GPS & Location Privacy**:
   - Explicit `consent_granted = TRUE` required; scoped strictly to `[ride_started_at, ride_completed_or_cancelled_at]`.
   - Rate-limited (`1 update / 3s`); automatic `expires_at` invalidation on ride completion/cancellation; auto-purged after 7 days unless attached to an open safety incident.
6. **Payment & Contribution Security**:
   - External cab fares are never settled by RideConnect.
   - Optional Razorpay sandbox UPI requires server-side HMAC-SHA256 webhook signature verification, `Idempotency-Key` headers, and `UNIQUE (provider, external_event_id)` deduplication. Zero card/CVV/UPI-PIN storage.
7. **WebSocket Security**:
   - JWT validated during WebSocket handshake (`4001` on failure); per-room ACL (`ride:{id}`, `conv:{id}`) verified against PostgreSQL membership; phone numbers masked; max payload `4 KB`, `20 events / 10s`.
8. **SOS & Emergency Workflow Security**:
   - **Zero AI Dependency**: `POST /api/v1/safety/sos` executes directly in the core backend, writes `sos_alerts` + `safety_incidents`, and notifies `trusted_contacts` + `admin:safety`.
   - Only the triggering user (with confirmation) or an `ADMIN` can resolve an active SOS alert.
   - *Honest Boundary*: RideConnect notifies trusted contacts and platform admins; it does not falsely claim automatic police/112 dispatch.
9. **AI/ML Security**:
   - `ai_service` runs as an isolated read-only advisory service with no DB write credentials, no access to private documents/booking refs, prompt-injection input sanitization, and deterministic backend fallbacks.
10. **Cloud & Infrastructure Security**:
    - Private VPC subnet for PostgreSQL+PostGIS and Redis (no public DB ports in staging/prod), encrypted automated backups with periodic restore drills, environment-injected secrets (never committed to Git).
