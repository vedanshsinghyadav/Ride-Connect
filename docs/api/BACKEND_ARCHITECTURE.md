# RideConnect — Backend & API Architecture Document (v1.1)

> **Project**: RideConnect — Student Ride Discovery & Sharing Platform (UPES & Dehradun)  
> **Scope**: Model A (`EXISTING_CAB`) & Model B (`PERSONAL_VEHICLE`). Zero cab-booking, driver-dispatch, or fleet-management endpoints.  
> **Status**: Architecture & API Specification for Review (Pre-Phase 3 Implementation).

---

## 1. Existing Repository Inspection & Consistency Audit

- **Approved Baseline Inspected**: [system_architecture_sad_v1_1.md](../system_architecture_sad_v1_1.md), [technology_comparison_report.md](../technology_comparison_report.md), [DB_ARCHITECTURE.md](../database/DB_ARCHITECTURE.md), and [001_schema_postgis.sql](../database/001_schema_postgis.sql).
- **Existing Code Preserved**: Phase 2 (`backend/app/core/*`, `backend/app/models/auth.py`, `backend/app/modules/auth/*`, `backend/app/modules/verification/*`, and 5 passing pytest tests) is intact and verified.
- **Identified Contradiction / Gap to Align in Phase 3**:
  - Current Phase 2 `/api/v1/auth/*` and `/api/v1/verification/*` endpoints return raw DTOs (`TokenResponse`, `UserOut`).
  - Section 3 of this specification standardizes a **Unified Response Envelope** (`{success, message, data, meta}` and `{success, message, error: {code, details}}`).
  - **Resolution**: Introduce a shared `app/core/responses.py` helper and global exception handler in Phase 3, migrating Phase 2 auth/verification routes cleanly without breaking their business logic.

---

## 2. Backend Architecture Style: Modular Monolith + Independent AI/ML Service

| Architecture | Evaluation for Solo B.Tech Developer | Decision |
|---|---|---|
| **Modular Monolith (FastAPI) + Independent Python AI/ML Service** | Single deployable core API with strict module boundaries (`routers`, `services`, `repositories`, `schemas`), shared ACID PostgreSQL+PostGIS transactions, zero distributed-transaction overhead, plus an isolated Python AI/ML service over HTTP. | **Selected** |
| **Microservices (10+ services)** | Requires service discovery, distributed sagas for seat/payment atomicity, and heavy DevOps overhead. | Rejected |
| **Serverless (AWS Lambda)** | Cold starts and stateless connection limits complicate long-lived WebSockets and PostGIS connection pooling. | Rejected |

### 2.1 Backend Modules (20 Logical Modules), Boundaries & Dependencies

| # | Module | Responsibility | Key Dependencies |
|---|---|---|---|
| 1 | `auth` | Registration, UPES domain check, email/SMS OTP, Argon2id, JWT access/refresh rotation, sessions, login history, account deletion | `core.security`, `Redis` (OTP/rate limit), `Email/SMS` |
| 2 | `verification` | Student ID private object-key submission, status, admin approve/reject, re-verification | `auth`, `storage` (signed URLs), `admin` |
| 3 | `profiles` | Student profile CRUD, campus/gender/preferences, public vs private profile projection | `auth` |
| 4 | `vehicles` | Personal 2W/4W registration, RC/DL document keys, vehicle verification status | `auth`, `storage` |
| 5 | `rides` | `EXISTING_CAB` & `PERSONAL_VEHICLE` lifecycle (`DRAFT`..`EXPIRED`), private `external_booking_refs`, stops, preferences | `profiles`, `vehicles`, `OSRM` |
| 6 | `discovery` | PostGIS radius/corridor search, date/seat/female-only/contribution filters, sorting, pagination | `rides`, `PostGIS`, `Redis` (cache) |
| 7 | `matching` | Deterministic filter gate + weighted scoring + proxy to `ai_service` with rule-based fallback | `discovery`, `ai_client` |
| 8 | `join_requests` | Send, list, accept, reject, withdraw, cancel participation, waitlist promotion | `rides`, `seat_allocation`, `notifications` |
| 9 | `seat_allocation` | Transactional `SELECT ... FOR UPDATE` seat decrement/increment & unique `participation_code` | `PostgreSQL` |
| 10 | `contributions` | Equal/custom split calculation, negotiation history (`contribution_agreements`), final agreement lock | `join_requests` |
| 11 | `payments` | Cash ledger recording, optional Razorpay sandbox UPI, idempotent webhooks, refund eligibility, receipts | `contributions` |
| 12 | `chat` | 1:1 & confirmed ride-group conversations, REST history, attachment keys, WebSocket fan-out | `join_requests`, `Redis Pub/Sub` |
| 13 | `notifications` | In-app notification inbox, preferences, FCM push & email dispatch | `Redis/Worker`, `FCM` |
| 14 | `location` | Consent-scoped `ride_location_shares`, ride start/complete confirmation, auto-expiry on end/cancel | `rides`, `join_requests`, `WS` |
| 15 | `safety` | **Independent SOS trigger**, trusted contacts, emergency alerts, safety incidents, user report & block | `profiles`, `notifications` (Zero AI dep) |
| 16 | `reviews` | Post-completion ratings/reviews, no-show & cancellation reports, explainable trust score updates, appeals | `rides`, `join_requests` |
| 17 | `support` | Support tickets, messages, private attachment keys | `auth`, `storage` |
| 18 | `admin` | Verification queues, user suspension/restoration, ride/review moderation, announcements, analytics, `AuditLogs` | All modules (read/moderate) |
| 19 | `ai_client` | Async HTTP client to `ai_service` with strict timeouts (1.5–3s) and deterministic fallbacks | `ai_service` |
| 20 | `rewards` | Non-monetary badges & CO2 sustainability estimates on ride completion | `rides`, `join_requests` |

### 2.2 Backend Module Diagram

```mermaid
flowchart LR
    API["FastAPI /api/v1 Router & Middleware (CORS, RateLimit, Envelope)"]
    API --> Auth["auth + verification + profiles + vehicles"]
    API --> Rides["rides + discovery + matching"]
    API --> Join["join_requests + seat_allocation"]
    API --> Money["contributions + payments"]
    API --> RT["chat + location + notifications"]
    API --> Safe["safety (Independent SOS) + reviews + support"]
    API --> Admin["admin + audit_logs + rewards"]

    Join --> Money
    Rides --> AI["ai_client -> Python AI/ML Service (Read-Only Advisory)"]
    RT <--> Redis["Redis (Pub/Sub, Rate Limit, Cache)"]
    Auth & Rides & Join & Money & Safe & Admin <--> PG["PostgreSQL + PostGIS"]
```

---

## 3. API Design Standards & Security

### 3.1 Unified Response Envelope
- **Success**:
  ```json
  {
    "success": true,
    "message": "Ride created successfully",
    "data": {},
    "meta": { "page": 1, "page_size": 20, "total": 42 }
  }
  ```
- **Error**:
  ```json
  {
    "success": false,
    "message": "Validation failed",
    "error": {
      "code": "VALIDATION_ERROR",
      "details": [{ "field": "departure_at", "issue": "Must be in the future" }]
    }
  }
  ```
- **Standard Error Codes**: `VALIDATION_ERROR` (422), `UNAUTHORIZED` (401), `FORBIDDEN` (403), `NOT_FOUND` (404), `CONFLICT` (409), `SEATS_UNAVAILABLE` (409), `RATE_LIMITED` (429), `IDEMPOTENCY_CONFLICT` (409), `INTERNAL_ERROR` (500).
- **Pagination, Filtering & Sorting**: Cursor/page pagination (`page`, `page_size <= 50`), query filters (`ride_type`, `departure_after`, `female_only`, `max_contribution`), and `sort_by` (`departure_at`, `match_score`, `suggested_contribution`).
- **Idempotency**: Required via `Idempotency-Key` header on `POST /join-requests`, `POST /join-requests/{id}/accept`, `POST /payments/*`, and `POST /safety/sos`.
- **Rate Limiting (Redis sliding window)**:
  - OTP send/verify: `5 req / 10 min` per user/IP.
  - Login: `10 req / 15 min` per IP+email.
  - Search/Discovery: `60 req / min` per user.
  - SOS trigger: `5 req / min` (never blocked by normal API throttling; high-priority bypass).

---

## 4. Core Business Workflows & Sequence Diagrams

### 4.1 Authentication & Refresh Token Rotation

```mermaid
sequenceDiagram
    participant C as Student Client
    participant API as FastAPI Auth
    participant DB as PostgreSQL
    C->>API: POST /api/v1/auth/login (email, password)
    API->>DB: Verify Argon2id hash & log LoginHistory
    API->>DB: Store hashed refresh_token in user_sessions
    API-->>C: 200 {access_token (15m), refresh_token (7d)}
    C->>API: POST /api/v1/auth/refresh (refresh_token)
    API->>DB: Lookup session by sha256(refresh_token)
    alt session.is_revoked == true (Reuse Attack)
        API->>DB: Revoke ALL user_sessions + write AuditLog
        API-->>C: 401 UNAUTHORIZED
    else valid session
        API->>DB: Mark old session revoked + issue rotated pair
        API-->>C: 200 {new access_token, new refresh_token}
    end
```

### 4.2 Ride Creation & Discovery (`EXISTING_CAB` & `PERSONAL_VEHICLE`)
- **Rule**: `EXISTING_CAB` validates `external_cab_provider` and `extra_passengers_permitted=true`, storing `booking_ref_encrypted` in `external_booking_refs` (never returned in search). `PERSONAL_VEHICLE` requires an owned, verified `vehicle_id`.
- **Weighted Matching Score Formula (0.00 – 1.00)**:
  - `0.25 * pickup_proximity` + `0.25 * destination_proximity` + `0.20 * route_overlap` + `0.15 * time_compatibility` + `0.10 * detour_fit` + `0.05 * contribution_fit`.
  - **Hard Gates Applied Before Scoring**: `ride_status = 'PUBLISHED'`, `available_seats >= seats_requested`, `female_only` safety check, `verified_students_only` check, `blocked_users` exclusion. AI never overrides these gates.

### 4.3 Join Request & Atomic Seat Allocation Pseudocode

```python
def accept_join_request(db: Session, ride_id: str, join_request_id: str, owner_id: str):
    with db.begin():  # Serializable / row-locked transaction
        ride = db.execute(
            select(Ride).where(Ride.id == ride_id).with_for_update()
        ).scalar_one_or_none()
        if not ride or ride.owner_id != owner_id:
            raise ForbiddenError("Only the ride owner can accept requests")
        if ride.ride_status != "PUBLISHED":
            raise ConflictError("Ride is not open for new participants")

        req = db.execute(
            select(JoinRequest)
            .where(JoinRequest.id == join_request_id, JoinRequest.ride_id == ride_id)
            .with_for_update()
        ).scalar_one_or_none()
        if not req or req.status != "PENDING":
            raise ConflictError("Join request is not pending")
        if ride.available_seats < req.seats_requested:
            raise ConflictError("SEATS_UNAVAILABLE")

        ride.available_seats -= req.seats_requested
        if ride.available_seats == 0:
            ride.ride_status = "FULL"
        req.status = "ACCEPTED"
        req.responded_at = utcnow()

        participant = RideParticipant(
            participation_code=generate_code(),
            ride_id=ride.id,
            join_request_id=req.id,
            user_id=req.requester_id,
            seats_allocated=req.seats_requested,
        )
        db.add(participant)
        db.flush()
        db.add(FareContribution(
            ride_id=ride.id,
            participant_id=participant.id,
            agreed_amount=req.proposed_contribution or ride.suggested_contribution,
            status="PROPOSED",
        ))
    # Post-commit: emit WebSocket events (join_request.accepted, ride.seats_updated) & push notification
```

### 4.4 Independent SOS Emergency Workflow

```mermaid
sequenceDiagram
    participant U as Student (Owner/Passenger)
    participant API as FastAPI Safety Module
    participant DB as PostgreSQL
    participant Push as FCM / SMS / Email
    participant Admin as Admin Safety Desk
    Note over U,Admin: Zero dependency on AI/Chatbot service
    U->>API: POST /api/v1/safety/sos (ride_id?, lat, lng, note)
    API->>DB: Insert sos_alerts + safety_incidents (CRITICAL)
    API->>DB: Query active trusted_contacts for user
    par Immediate Dispatch
        API->>Push: Notify Trusted Contacts with SOS coords
        API->>Admin: Broadcast sos.triggered to Admin Safety WS
    end
    API-->>U: 201 {sos_id, status: "ACTIVE"}
```

---

## 5. Recommended Backend Folder Structure

```text
backend/
├─ alembic/
│  ├─ env.py
│  └─ versions/
├─ app/
│  ├─ main.py
│  ├─ core/ (config.py, database.py, security.py, responses.py, exceptions.py, rate_limit.py)
│  ├─ models/ (auth.py, vehicle.py, ride.py, join_request.py, payment.py, chat.py, safety.py, review.py, admin.py)
│  └─ modules/
│     ├─ auth/
│     ├─ verification/
│     ├─ profiles/
│     ├─ vehicles/
│     ├─ rides/
│     ├─ discovery/
│     ├─ matching/
│     ├─ join_requests/
│     ├─ contributions/
│     ├─ payments/
│     ├─ chat/
│     ├─ notifications/
│     ├─ location/
│     ├─ safety/
│     ├─ reviews/
│     ├─ support/
│     ├─ admin/
│     └─ rewards/
└─ tests/
```
