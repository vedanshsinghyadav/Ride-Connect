# RideConnect — API Testing Plan & Acceptance Criteria

| Category | Test Focus | Acceptance Criteria |
|---|---|---|
| **1. Unit Tests** | Matching weight formula, contribution equal/custom split, state transition guards, Argon2id/JWT helpers | Deterministic scores `0.00..1.00`; invalid transitions raise domain errors. |
| **2. Integration Tests** | SQLAlchemy + PostgreSQL/PostGIS queries, Redis Pub/Sub & rate-limiter, Alembic upgrade/downgrade | Migrations apply & roll back cleanly; `ST_DWithin` returns accurate Dehradun results. |
| **3. API Contract Tests** | Unified `{success, message, data, meta}` / `{success, message, error}` envelope, OpenAPI schema conformance | 100% of `/api/v1/` endpoints match envelope & status codes. |
| **4. Authentication Tests** | UPES email domain check, OTP expiry/attempt limit, refresh rotation, reuse detection | Reusing a rotated refresh token revokes all user sessions (`401`). |
| **5. Authorisation / RBAC Tests** | Passenger vs Ride Owner vs Verified Student vs Admin; private `external_booking_refs` masking | Non-owners cannot accept requests (`403`); non-admins cannot approve IDs (`403`). |
| **6. Concurrency Tests** | Two simultaneous `POST /join-requests/{id}/accept` calls on the last seat | Exactly 1 succeeds (`200`), 1 returns `409 SEATS_UNAVAILABLE`. |
| **7. Seat-Allocation Tests** | Accept, reject, withdraw, participant leave, ride cancellation | `available_seats` always equals `total_seats - SUM(confirmed seats_allocated)`. |
| **8. WebSocket Tests** | JWT handshake rejection (`4001`), room ACLs (`ride:{id}`, `conv:{id}`), event broadcast & deduplication | Unconfirmed users blocked from ride chat/location rooms. |
| **9. Payment Idempotency Tests** | Duplicate `Idempotency-Key` and duplicate Razorpay webhook `external_event_id` | At-most-once payment state transition; cached response returned safely. |
| **10. GPS Privacy Tests** | Location share without consent, non-participant `GET /location`, access after ride `COMPLETED`/`CANCELLED` | Returns `403` or empty outside active consented ride window. |
| **11. SOS Independence Tests** | `POST /safety/sos` while `ai_service` is stopped/unreachable | SOS still succeeds (`201`), records incident, and dispatches alerts. |
| **12. Rate-Limit Tests** | Burst OTP requests (`>5/10m`), burst login (`>10/15m`), SOS high-priority bypass | Auth/OTP bursts return `429 RATE_LIMITED`; SOS remains reachable. |
