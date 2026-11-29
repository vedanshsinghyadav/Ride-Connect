# RideConnect — System Architecture Document (SAD v1.1)

> **Project**: RideConnect — Student Ride Discovery & Sharing Platform (UPES & Dehradun Corridor)  
> **Scope Status**: Architecture & Planning Baseline (Pre-Implementation)  
> **Affiliation Disclaimer**: Independent B.Tech Computer Science student project focused on UPES students and the Dehradun region; not officially affiliated with or endorsed by UPES.

---

## 1. Workspace Inspection & Current State (Tasks A–D)

### A & B. Current Workspace & Project Structure
During workspace inspection at session start:
- **Active Workspace**: None configured (`no active workspace` attached to the session).
- **Accessible Scratch Directory** (`C:\Users\vedan\.gemini\antigravity\scratch`): Contains only unrelated items (`traffic_coordinator/`, `_tools/`, `LunarLens-master.zip`). No `RideConnect` source tree, database schema, package manifest, or documentation exists in the accessible workspace.
- **Tooling Note**: `git` was not available on the default sandbox `PATH`.

### C. Business Model Alignment Assessment
Because no RideConnect repository or source files are currently attached to the workspace, existing code cannot yet be audited line-by-line.

> [!IMPORTANT]
> If you already have an existing RideConnect repository on disk or GitHub, open that folder as the active workspace before approving implementation so we can inspect existing code, preserve useful assets, and flag model conflicts directly against actual files.

Once a codebase exists (or during new development), every module must pass the **Ride Discovery & Sharing Compliance Check**:

| Domain Concept | RideConnect (Correct Model) | Cab Aggregator (Forbidden Anti-Pattern) |
|---|---|---|
| Core Purpose | Discover existing journeys & share seats/costs | Dispatch drivers or create new cab bookings |
| `EXISTING_CAB` (Model A) | Student already booked Uber/Ola/Rapido externally and shares spare seats | App calls cab APIs to book/assign a cab or driver |
| `PERSONAL_VEHICLE` (Model B) | Student driving own 2W/4W shares empty seats on planned trip | Commercial fleet/taxi operator onboarding |
| Approval Flow | Explicit Ride Owner accept/reject of `JoinRequest` | Auto-matching / auto-dispatching passengers to drivers |
| Payments | Transparent cost-sharing ledger (cash or optional sandbox UPI contribution) | Platform-controlled taxi meter, surge pricing, or external cab settlement |
| Primary Entities | `Ride` → `JoinRequest` → `RideParticipant` → `FareContribution` | `BookingRequest` → `DriverAllocation` → `TripDispatch` |

### D. Missing Components & Potential Architecture Conflicts
**Currently Missing (100% unbuilt in accessible workspace):**
- Backend API (`/api/v1/*`), database migrations, and PostGIS spatial schema.
- Authentication, OTP/email verification, JWT rotation, RBAC, and student ID verification storage.
- Ride posting (`EXISTING_CAB` / `PERSONAL_VEHICLE`), discovery, matching engine, and atomic seat allocation.
- Fare contribution ledger, real-time WebSocket chat, and push notifications.
- Safety module (independent SOS, trusted contacts, consent-scoped location sharing, incident reporting).
- Admin dashboard, audit logging, and moderation workflows.
- Independent Python AI/ML service (rule-based scorer baseline + ML/LLM modules).
- Web frontend (React + TypeScript), Android client, CI/CD, tests, and university documentation suite.

**Architecture Conflicts to Guard Against (when inspecting an existing repo or scaffolding):**
1. **Cab-dispatch terminology or flows** (`bookCab`, `assignDriver`, `dispatchQueue`, `fleetManager` role).
2. **Non-atomic seat decrements** (race conditions allowing overbooking when two `JoinRequest` approvals execute concurrently).
3. **PII / booking leakage** (exposing external cab PNR/booking reference, phone numbers, or student ID documents to unapproved users).
4. **AI authority overreach** (AI auto-approving join requests, executing refunds, suspending accounts, or gating SOS).
5. **Unbounded GPS tracking** (location sharing remaining active before ride start or after completion/cancellation).

---

## 2. Revised System Architecture Document — SAD v1.1 (Task E)

### 2.1 Architectural Style: Modular Monolith + Independent AI/ML Service
For an individual student developer delivering an academically rigorous yet maintainable production-grade platform, a **Modular Monolith Backend + Dedicated Python AI/ML Service** avoids microservices sprawl while preserving clean domain boundaries:

1. **Client Layer**:
   - **Web App**: Mobile-first responsive SPA (React + TypeScript) with interactive Dehradun/UPES campus map, dark/light themes, and EN/HI/Hinglish i18n.
   - **Android App** (Phase 8): Dedicated mobile client consuming the same `/api/v1/` and WebSocket contracts.
2. **Core Application Server (Modular Monolith)**:
   - Single deployable backend hosting strictly separated domain modules: `auth`, `verification`, `rides`, `matching_proxy`, `join_requests`, `contributions`, `chat`, `notifications`, `safety`, `ratings`, `admin`.
   - Enforces RBAC (`PASSENGER` / `RIDE_OWNER` capabilities per student account, `VERIFIED_STUDENT` badge/gate, `ADMIN`), atomic DB transactions (`SELECT ... FOR UPDATE`), rate limiting, and audit logging.
3. **Real-Time Layer**:
   - Authenticated WebSocket gateway (JWT handshake + ride/conversation channel ACLs) backed by Redis Pub/Sub for horizontal fan-out (chat, join-request state changes, seat updates, live location frames, SOS alerts).
4. **Independent Python AI/ML Service**:
   - Stateless internal HTTP/RPC service (FastAPI/Python) called by the Core Backend for route similarity, weighted match scoring (rule-based foundation first), smart pickup suggestions (e.g., UPES Bidholi Gate, Kandoli, Prem Nagar Chowk, Pondha), ETA/detour estimation, demand/cancellation prediction, anomaly flags, and FAQ/assistant chatbot.
   - **Strict Isolation**: Cannot mutate ride approvals, execute financial actions, suspend users, or intercept SOS triggers.
5. **Data & Storage Layer**:
   - **PostgreSQL + PostGIS**: Relational integrity + geospatial queries (pickup/drop radius, route corridor overlap, detour bounding).
   - **Redis**: Rate limiting, OTP TTLs, refresh-token revocation/session cache, WebSocket Pub/Sub, short-lived geo-cache.
   - **Private Object Storage**: Encrypted-at-rest student IDs, vehicle docs, and incident attachments accessed exclusively via short-lived signed URLs.

### 2.2 UPES & Dehradun Domain Context
- **Key Anchor Nodes**: UPES Bidholi Campus, UPES Kandoli Campus, Prem Nagar, Sudhowala, Pondha, Ballupur Chowk, Clock Tower, Dehradun Railway Station, ISBT Dehradun, Jolly Grant Airport (DED), Rajpur Road / Jakhan.
- **Commute Patterns**: Morning/evening campus clusters, weekend town/station/airport runs, and hostel-to-campus corridors—ideal for `EXISTING_CAB` splitting (airport/ISBT cabs) and `PERSONAL_VEHICLE` daily carpooling.

### 2.3 Security, Privacy & Safety Boundaries
- **Passwords & Tokens**: Argon2id password hashing; short-lived JWT access tokens + rotating refresh tokens with reuse detection and per-session revocation.
- **Verification & Documents**: Student IDs stored in a non-public bucket; admin review uses time-limited signed URLs and writes immutable `AuditLogs`.
- **Contact Privacy**: Personal phone numbers are masked; coordination occurs via in-app 1:1 and confirmed-participant group chats.
- **SOS & Location Sharing**:
  - SOS endpoint triggers immediate alerts to `TrustedContacts`, active ride participants (where appropriate), and Admin Safety Desk—**zero dependency on AI/LLM or chat services**.
  - `RideLocationShares` are strictly consent-bound and scoped to `[ride_started_at, ride_completed_or_cancelled_at]`; token/stream automatically invalidates on ride completion or cancellation.

### 2.4 Feature Lifecycle Classification
- **Implemented**: *None yet (pre-Phase 1)*.
- **Simulated (MVP/Academic Demo)**: Synthetic UPES Dehradun demand/user seed datasets (explicitly labeled synthetic), simulated mobile OTP / sandbox UPI contribution flow (if external SMS/UPI gateway keys are absent).
- **Planned (Phases 1–8)**: Core platform, WebSockets, safety centre, admin dashboard, rule-based + scikit-learn AI/ML service, Android client.
- **Future Scope**: Production SMS/UPI merchant settlement, live traffic API integration, voice assistant.

---

## 3. Proposed High-Level Architecture Diagram (Task F)

```mermaid
flowchart TB
    subgraph Clients["Client Applications"]
        Web["Web App (React + TS, Responsive)"]
        Android["Android App (Phase 8)"]
    end

    subgraph Edge["Edge & Security"]
        Gateway["HTTPS Reverse Proxy / TLS / WAF / Rate Limiter"]
    end

    subgraph Core["Core Backend (Modular Monolith - /api/v1)"]
        Auth["Auth & RBAC Module"]
        Verify["Student & Vehicle Verification"]
        Rides["Rides & Discovery Module"]
        Join["Join Requests & Atomic Seat Engine"]
        Fare["Fare Contribution Ledger"]
        Chat["Chat & Notifications"]
        Safety["Safety & Independent SOS Engine"]
        Ratings["Ratings, Trust & Disputes"]
        Admin["Admin & Audit Module"]
    end

    subgraph Realtime["Real-Time & Async"]
        WS["Authenticated WebSocket Server"]
        Redis["Redis (Pub/Sub, OTP, Rate Limits, Cache)"]
        Worker["Background Jobs (Notifications, Expiry, Retention)"]
    end

    subgraph AI["Independent AI/ML Service (Python)"]
        Matcher["Route & Weighted Match Scorer"]
        Models["ML Models (ETA, Demand, Cancel Risk, Anomaly)"]
        Bot["FAQ / Chatbot (Isolated from SOS)"]
    end

    subgraph Data["Data & External Services"]
        PG["PostgreSQL + PostGIS"]
        Obj["Private Object Storage (Signed URLs)"]
        MapSvc["Maps & Routing (OSM / OSRM)"]
        Push["FCM / Email / OTP / Sandbox UPI"]
    end

    Web --> Gateway
    Android --> Gateway
    Gateway --> Core
    Gateway --> WS

    WS <--> Redis
    Core <--> Redis
    Core --> Worker
    Worker --> Push

    Core <--> PG
    Verify --> Obj
    Safety --> Obj
    Rides --> MapSvc
    Core <--> AI
    Safety -. "Independent Alert Path (Bypasses AI)" .-> Push
```

---

## 4. Initial Database ER Diagram & Schema Design (Task G)

### 4.1 Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o| STUDENT_PROFILES : "has"
    USERS ||--o{ STUDENT_VERIFICATIONS : "submits"
    USERS ||--o{ VEHICLES : "owns"
    VEHICLES ||--o{ DRIVER_VERIFICATIONS : "undergoes"
    USERS ||--o| USER_PREFERENCES : "configures"
    USERS ||--o{ TRUSTED_CONTACTS : "defines"
    USERS ||--o{ REWARDS : "earns"

    USERS ||--o{ RIDES : "owns_and_posts"
    VEHICLES ||--o{ RIDES : "used_in_personal_ride"
    RIDES ||--o{ RIDE_STOPS : "includes"
    RIDES ||--o{ JOIN_REQUESTS : "receives"
    USERS ||--o{ JOIN_REQUESTS : "requests"

    RIDES ||--o{ RIDE_PARTICIPANTS : "confirms"
    USERS ||--o{ RIDE_PARTICIPANTS : "participates"
    JOIN_REQUESTS ||--o| RIDE_PARTICIPANTS : "converts_to"

    RIDES ||--o{ FARE_CONTRIBUTIONS : "has_shares"
    RIDE_PARTICIPANTS ||--o{ FARE_CONTRIBUTIONS : "owes_or_agrees"
    FARE_CONTRIBUTIONS ||--o{ PAYMENTS : "settled_via"

    RIDES ||--o{ CONVERSATIONS : "hosts"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    USERS ||--o{ MESSAGES : "sends"
    USERS ||--o{ NOTIFICATIONS : "receives"

    RIDES ||--o{ RIDE_LOCATION_SHARES : "scopes"
    USERS ||--o{ RIDE_LOCATION_SHARES : "shares"
    RIDES ||--o{ SAFETY_INCIDENTS : "linked_to"
    USERS ||--o{ SAFETY_INCIDENTS : "triggers_or_reports"

    RIDES ||--o{ REVIEWS : "contextualizes"
    USERS ||--o{ REVIEWS : "authors_or_receives"
    USERS ||--o{ REPORTS : "files_or_receives"
    USERS ||--o{ SUPPORT_TICKETS : "opens"
    USERS ||--o{ AUDIT_LOGS : "recorded_for"
    RIDES ||--o{ AI_RECOMMENDATIONS : "scored_for"

    USERS {
        uuid id PK
        string email UK
        string phone_encrypted
        string password_hash
        enum role "STUDENT | ADMIN"
        boolean is_verified_student
        enum account_status "ACTIVE | SUSPENDED | DELETED"
        timestamp deleted_at
    }
    STUDENT_PROFILES {
        uuid id PK
        uuid user_id FK
        string full_name
        string sap_id_hash
        string department
        string campus "BIDHOLI | KANDOLI"
        enum gender
        decimal trust_score
    }
    STUDENT_VERIFICATIONS {
        uuid id PK
        uuid user_id FK
        string id_doc_object_key
        enum status "PENDING | APPROVED | REJECTED | EXPIRED"
        uuid reviewed_by FK
        timestamp reviewed_at
    }
    VEHICLES {
        uuid id PK
        uuid owner_id FK
        enum vehicle_type "TWO_WHEELER | FOUR_WHEELER"
        string reg_number_encrypted
        string make_model
        int max_passenger_seats
        boolean is_verified
    }
    DRIVER_VERIFICATIONS {
        uuid id PK
        uuid vehicle_id FK
        string rc_doc_object_key
        string dl_doc_object_key
        enum status "PENDING | APPROVED | REJECTED"
        uuid reviewed_by FK
    }
    RIDES {
        uuid id PK
        uuid owner_id FK
        uuid vehicle_id FK "nullable for EXISTING_CAB"
        enum ride_type "EXISTING_CAB | PERSONAL_VEHICLE"
        string external_cab_provider "nullable"
        string external_booking_ref_encrypted "private, nullable"
        boolean extra_passengers_permitted
        geography pickup_point
        geography dropoff_point
        geography route_linestring
        timestamp departure_at
        int total_seats
        int available_seats
        decimal total_cost
        decimal suggested_contribution
        enum status "OPEN | FULL | IN_PROGRESS | COMPLETED | CANCELLED"
        timestamp deleted_at
    }
    RIDE_STOPS {
        uuid id PK
        uuid ride_id FK
        int stop_order
        string label
        geography stop_point
        timestamp eta_at
    }
    JOIN_REQUESTS {
        uuid id PK
        uuid ride_id FK
        uuid passenger_id FK
        int seats_requested
        decimal proposed_contribution
        enum status "PENDING | WAITLISTED | ACCEPTED | REJECTED | WITHDRAWN | EXPIRED"
        timestamp created_at
    }
    RIDE_PARTICIPANTS {
        uuid id PK
        string participation_code UK
        uuid ride_id FK
        uuid join_request_id FK
        uuid passenger_id FK
        int seats_allocated
        enum status "CONFIRMED | BOARDED | COMPLETED | CANCELLED | NO_SHOW"
    }
    FARE_CONTRIBUTIONS {
        uuid id PK
        uuid ride_id FK
        uuid participant_id FK
        decimal agreed_amount
        enum split_rule "EQUAL | CUSTOM"
        enum agreement_status "PROPOSED | AGREED | DISPUTED"
    }
    PAYMENTS {
        uuid id PK
        uuid contribution_id FK
        enum method "CASH | SANDBOX_UPI"
        decimal amount
        enum status "PENDING | RECORDED | VERIFIED | REFUND_ELIGIBLE | REFUNDED"
        string receipt_ref
    }
```

### 4.2 Key Database Integrity, Spatial & Governance Rules
- **Atomic Seat Allocation**: Accepting a `JoinRequest` runs inside a serializable/row-locked transaction (`SELECT available_seats FROM rides WHERE id = :ride_id FOR UPDATE`), verifies `available_seats >= seats_requested`, decrements `available_seats`, inserts `RideParticipant` with unique `participation_code`, and creates the initial `FareContribution`. `CHECK (available_seats >= 0 AND available_seats <= total_seats)`.
- **Uniqueness & Anti-Duplication**:
  - Unique partial index on `JOIN_REQUESTS (ride_id, passenger_id)` where `status IN ('PENDING', 'WAITLISTED', 'ACCEPTED')` to prevent duplicate active requests.
  - Unique constraint on `RIDE_PARTICIPANTS (ride_id, passenger_id)` for active participations.
- **Spatial & Composite Indexes**:
  - `GIST` spatial indexes on `RIDES.pickup_point`, `RIDES.dropoff_point`, `RIDES.route_linestring`, and `RIDE_STOPS.stop_point`.
  - Composite B-tree index on `RIDES (status, ride_type, departure_at)` where `deleted_at IS NULL`.
  - B-tree index on `AUDIT_LOGS (actor_id, created_at)` and `SAFETY_INCIDENTS (status, severity, created_at)`.
- **Privacy, Soft Deletion & Retention**:
  - `external_booking_ref_encrypted`, `phone_encrypted`, and `reg_number_encrypted` encrypted at application/column level; never returned in public search DTOs.
  - Soft delete (`deleted_at`) on user-facing records (`USERS`, `RIDES`) with scheduled PII anonymization/purge policy upon verified account deletion requests (preserving anonymized financial/safety audit trails where legally required).
  - All schema changes managed via versioned migrations (e.g., Alembic / Django Migrations / Prisma).
