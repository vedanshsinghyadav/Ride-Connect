# RideConnect — Stage 1 Security Gate (Pre-Development Security Architecture Audit)

> **Gate Status**: **CONDITIONAL REVIEW** — Architecture controls are defined across `docs/security/`, and 7 real gaps (`VULN-01`..`VULN-07`) were identified in existing Phase 2–3 code. Do not proceed to Phase 4 coding until `VULN-01`..`VULN-05` remediation is approved and scheduled.  
> **Standards Referenced (Design Guidance — Not Formal Certification)**: OWASP Top 10 (2021), OWASP API Security Top 10 (2023), OWASP ASVS (v4.0.3), OWASP MASVS (v2.0 for Phase 8 Android), NIST SSDF.

---

## 1. Attack Surface Diagram

```mermaid
flowchart TB
    Internet["Untrusted Internet / Campus Wi-Fi"]
    ClientWeb["React SPA (Web)"]
    ClientMob["Android Expo App (Phase 8)"]

    Internet --> ClientWeb & ClientMob
    ClientWeb & ClientMob -- "HTTPS / TLS 1.3" --> Edge["Reverse Proxy + CORS + Rate Limiter"]
    ClientWeb & ClientMob -- "WSS + Bearer JWT" --> WS["WebSocket Gateway"]

    Edge --> AuthEP["/api/v1/auth & /verification (Identity Attack Surface)"]
    Edge --> RideEP["/api/v1/rides & /discovery (BOLA/IDOR Surface)"]
    Edge --> JoinEP["/api/v1/join-requests & /payments (Race/Webhook Surface)"]
    Edge --> SafeEP["/api/v1/safety & /location (GPS/SOS Surface)"]
    Edge --> AdminEP["/api/v1/admin (Privilege Escalation Surface)"]

    JoinEP --> PG["PostgreSQL + PostGIS (Private Subnet)"]
    SafeEP --> PG
    AuthEP --> Obj["Private MinIO/S3 (Signed URLs 300s)"]
    RideEP --> AI["Isolated Python AI/ML Service (Read-Only Advisory)"]
    WS <--> Redis["Redis Pub/Sub (Private Subnet)"]
```

---

## 2. Data Classification Matrix

| Classification | Examples in RideConnect | Storage & Access Control | Encryption & Retention |
|---|---|---|---|
| **Restricted (Critical PII / Auth / Secrets)** | Passwords, JWT/Fernet keys, OTPs, Student ID docs, RC/DL docs, `external_booking_refs`, `phone_encrypted`, `trusted_contacts` | Never in Git/logs/public DTOs; private S3/MinIO + 300s signed URLs; owner/admin-only | Argon2id (passwords), SHA-256 (OTP/SAP/tokens), AES/Fernet (`phone`, `booking_ref`); purged on deletion |
| **Confidential (Ride & Safety Operational)** | `ride_location_shares`, `sos_alerts`, `conversations`/`messages`, `fare_contributions`, `audit_logs` | Participant-scoped ACLs; `ride_location_shares` consent + active-ride window only | TLS 1.3 in transit, encrypted DB volume; GPS purged 7d post-ride |
| **Internal (Platform Metadata)** | `ai_recommendations`, `demand_forecasts` (synthetic), `login_history`, `model_versions` | Backend + Admin analytics only | Standard DB protection |
| **Public (Discoverable Ride Summaries)** | `PUBLISHED` ride `pickup_label`, `destination_label`, `departure_at`, `available_seats`, `suggested_contribution` | Authenticated UPES students (respecting `female_only` & `verified_students_only`) | None required beyond TLS |

---

## 3. Security Requirements Catalogue (SRC)

| ID | Requirement | Target Standard | Gate Status |
|---|---|---|---|
| **SRC-01** | Refuse startup in non-dev environments if default `JWT_SECRET_KEY` or `DATA_ENCRYPTION_KEY` is used. | ASVS V2 / SSDF | Pending (`VULN-01`) |
| **SRC-02** | Enforce sliding-window rate limits on `/auth/login`, `/auth/verify-otp`, `/auth/otp/resend`. | API4:2023 | Pending (`VULN-02`) |
| **SRC-03** | Enforce resource-level ownership/gender/status ACLs on `GET /rides/{id}`, `PATCH /rides/{id}`, and `JoinRequest` actions. | API1:2023 / API3:2023 | Partial (`VULN-03`, `VULN-04`) |
| **SRC-04** | Atomic `SELECT ... FOR UPDATE` seat allocation + `CHECK (available_seats >= 0)`. | Business Logic / ASVS V4 | Designed (`001_schema_postgis.sql`) |
| **SRC-05** | Consent-scoped `ride_location_shares` auto-expiring on `COMPLETED`/`CANCELLED`. | Privacy / MASVS-STORAGE | Designed |
| **SRC-06** | Independent `POST /safety/sos` with zero AI dependency and owner/admin-only resolution. | Availability / Safety | Designed |
| **SRC-07** | HMAC-verified payment webhooks + `Idempotency-Key` + zero card/CVV/UPI-PIN storage. | ASVS V11 | Designed |
| **SRC-08** | Android (Phase 8): Certificate/TLS pinning option, `EncryptedSharedPreferences`/SecureStore for refresh tokens, foreground service notice for live GPS. | OWASP MASVS v2.0 | Planned (Phase 8) |

---

## 4. Stage 1 Security Gate Approval Checklist

| Gate Criterion | Evidence Artifact | Status |
|---|---|---|
| Critical architecture risks identified & documented | [STRIDE_AND_AUDIT_REPORT.md](STRIDE_AND_AUDIT_REPORT.md) | **Ready** |
| High-risk issues have concrete mitigation plans | `VULN-01`..`VULN-05` remediation plan | **Ready (Needs Fix Before Phase 4)** |
| RBAC & resource access control defined | [CYBERSECURITY_ARCHITECTURE.md](CYBERSECURITY_ARCHITECTURE.md) | **Ready** |
| Sensitive data handling & classification documented | Section 2 above + [DB_ARCHITECTURE.md](../database/DB_ARCHITECTURE.md) | **Ready** |
| GPS & SOS privacy rules defined | [CYBERSECURITY_ARCHITECTURE.md](CYBERSECURITY_ARCHITECTURE.md) | **Ready** |
| Concurrency-safe seat allocation designed | [BACKEND_ARCHITECTURE.md](../api/BACKEND_ARCHITECTURE.md) | **Ready** |
| Security test cases & acceptance criteria defined | [SECURITY_TESTING_AND_STANDARDS.md](SECURITY_TESTING_AND_STANDARDS.md) | **Ready** |
