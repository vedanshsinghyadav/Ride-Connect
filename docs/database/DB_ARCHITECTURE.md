# RideConnect — Database Architecture Document (v1.1)

> **Future design.** This document and the SQL files beside it describe a planned schema that is larger than the current one and uses different column types. The real schema is defined by `backend/app/models` and created by the migrations in `backend/alembic`.

> **Project**: RideConnect — Student Ride Discovery & Sharing Platform (UPES & Dehradun Corridor)  
> **Database Engine**: PostgreSQL 16 + PostGIS 3.4 (Relational + Geospatial) + Redis 7 (Ephemeral Cache / PubSub / OTP TTL)  
> **Business Model Rule**: Strictly supports **Model A (`EXISTING_CAB`)** and **Model B (`PERSONAL_VEHICLE`)**. No cab booking, driver dispatch, taxi allocation, or commercial fleet tables exist.

---

## 1. Alignment with Approved SAD v1.1 & Technology Selection

- **Consistency Check**: Matches the approved [system_architecture_sad_v1_1.md](../system_architecture_sad_v1_1.md) and [technology_comparison_report.md](../technology_comparison_report.md).
- **Conflict Audit**: No database conflicts exist; `backend/app/main.py` currently has only `/api/v1/health` with no conflicting models or migrations.
- **Role of Redis vs PostgreSQL**:
  - **PostgreSQL + PostGIS**: System of record for all ACID entities, atomic seat allocation (`SELECT ... FOR UPDATE`), spatial queries (`GIST`), and immutable audit/financial trails.
  - **Redis**: Ephemeral store only (OTP rate-limit counters, short-lived search cache, WebSocket Pub/Sub channels, refresh-token revocation cache). Never used as primary persistent storage.

---

## 2. Logical Modules & Entity Consolidation (Modules A–L)

To avoid unnecessary table bloat while preserving 3NF integrity and auditability:

| Module | Tables Included | Consolidation / Design Rationale |
|---|---|---|
| **A. Identity & Auth** | `users`, `user_roles`, `user_sessions`, `login_history`, `otp_verifications`, `student_profiles`, `student_verifications` | A single `users` record can hold `PASSENGER` and `RIDE_OWNER` capabilities simultaneously via `user_roles` (plus `VERIFIED_STUDENT`, `ADMIN`). |
| **B. Vehicles & Verification** | `vehicles`, `vehicle_documents`, `vehicle_verifications` | `DriverVerifications` (DL) and `VehicleVerifications` (RC/Insurance) are unified into `vehicle_verifications` + `vehicle_documents` keyed to `vehicles` and `owner_id`, avoiding redundant approval workflows. |
| **C. Ride Management** | `rides`, `ride_stops`, `ride_routes`, `ride_preferences`, `ride_attachments`, `external_booking_refs` | `external_booking_refs` is isolated in its own 1:0..1 table with strict owner/admin-only access so public ride search queries never touch private cab PNRs. `ride_routes` isolates heavy `LINESTRING` geometries from lightweight ride metadata. |
| **D. Join Requests & Participation** | `join_requests`, `ride_participants`, `participation_history`, `ride_status_history` | Strict separation: `JoinRequest` = intent; `RideParticipant` = approved seat holder with unique `participation_code`. |
| **E. Fare Contributions & Payments** | `fare_contributions`, `contribution_agreements`, `payments`, `payment_transactions`, `refund_records`, `payment_webhook_events`, `receipts` | `contribution_agreements` preserves immutable negotiation history; `payments` & `payment_transactions` track cash ledger or optional Razorpay sandbox UPI without ever settling external cab bookings. |
| **F. Communication** | `conversations`, `conversation_participants`, `messages`, `message_attachments`, `message_receipts` | Supports both 1:1 pre-ride/coordination chats and ride-specific confirmed-participant group chats. |
| **G. Location & Safety** | `trusted_contacts`, `ride_location_shares`, `sos_alerts`, `safety_incidents`, `emergency_notifications`, `user_reports`, `blocked_users` | **Consolidation**: Unbounded `LocationHistory` is **omitted by design** for privacy; instead `ride_location_shares` stores only active consent-scoped coordinates with `expires_at` (auto-purged after ride completion + retention window), while `sos_alerts` captures point-in-time emergency coordinates. |
| **H. Reviews & Trust** | `reviews`, `cancellation_records`, `noshow_reports`, `trust_metrics` | **Consolidation**: `Ratings` (numeric) and `Reviews` (written) are merged into `reviews` (1 review per completed ride pair with `rating` 1–5 + optional `comment`) to prevent orphaned ratings without ride context. |
| **I. Notifications & Support** | `notifications`, `notification_preferences`, `support_tickets`, `support_messages` | `TicketAttachments` merged into `support_messages.attachment_key` (private S3/MinIO key) to avoid extra join tables. |
| **J. Administration** | `admin_actions`, `audit_logs`, `moderation_records`, `system_announcements` | `audit_logs` is append-only (`INSERT` only); `admin_actions` records high-level moderation/verification decisions linked to `audit_logs`. |
| **K. AI/ML & Recommendations** | `model_versions`, `model_evaluation_records`, `ai_recommendations`, `demand_forecasts`, `risk_assessments` | **Consolidation**: `MatchingScores` is stored as structured `score_breakdown` JSONB inside `ai_recommendations` per `(ride_id, requester_id)` so explanation factors stay atomic with the recommendation. |
| **L. Rewards & Sustainability** | `reward_badges`, `user_rewards`, `reward_transactions`, `sustainability_estimates` | Tracks estimated CO2 saved from shared UPES/Dehradun trips and non-monetary student badges. |

---

## 3. Data Dictionary & Key Constraints Summary

- **Primary Keys**: `UUID` (`gen_random_uuid()`) across all domain tables to prevent enumeration attacks on `/api/v1/rides/{id}` or `/users/{id}`.
- **Audit Timestamps**: Every table carries `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, and mutable tables carry `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **Soft Deletion**: `deleted_at TIMESTAMPTZ NULL` on `users`, `rides`, `vehicles`, `messages`, `reviews` so historical rides, contributions, and safety audits remain referentially intact.
- **Foreign Key Policy**: `ON DELETE RESTRICT` on financial, safety, and core identity references; `ON DELETE CASCADE` only on tightly owned child metadata (`ride_stops`, `ride_preferences`, `conversation_participants`).
- **Critical `CHECK` Constraints**:
  - `rides.total_seats > 0 AND rides.available_seats >= 0 AND rides.available_seats <= rides.total_seats`
  - `rides.total_cost >= 0 AND rides.suggested_contribution >= 0`
  - `join_requests.seats_requested >= 1`
  - `reviews.rating BETWEEN 1 AND 5`
  - `fare_contributions.agreed_amount >= 0`

---

## 4. PostGIS Geospatial Design

- **Coordinate Reference System**: **EPSG:4326 (WGS-84)** stored as `GEOGRAPHY(Point, 4326)` and `GEOGRAPHY(LineString, 4326)`.
  - *Why `GEOGRAPHY` over `GEOMETRY`?* `GEOGRAPHY` computes exact spheroidal distances in **meters** natively (`ST_DWithin(point, target, 2000)` = 2 km) without manual UTM zone projection (Dehradun is UTM 44N, but `GEOGRAPHY` remains accurate anywhere in India).
- **Spatial Operations Supported**:
  - **Pickup/Drop Radius Search**: `ST_DWithin(r.pickup_point, :user_pickup, :radius_m)` using `GIST` index.
  - **Route Corridor Overlap**: `ST_DWithin(rr.route_geom, :stop_point, :detour_m)` and `ST_LineLocatePoint` (cast to `geometry` for linear referencing fraction `0.0..1.0` to verify pickup precedes drop-off along the owner's route).

---

## 5. Indexing & Query Optimization Strategy

| Access Pattern | Index Definition | Rationale |
|---|---|---|
| Ride search by status, type, time | `CREATE INDEX idx_rides_active_search ON rides (ride_status, ride_type, departure_at) WHERE deleted_at IS NULL AND available_seats > 0;` | Partial index skips completed/cancelled/full rides, keeping hot search index tiny. |
| Pickup & drop proximity | `CREATE INDEX idx_rides_pickup_gist ON rides USING GIST (pickup_point);` and `idx_rides_drop_gist` | Sub-millisecond bounding-box + exact spheroidal filtering. |
| Route corridor matching | `CREATE INDEX idx_ride_routes_geom_gist ON ride_routes USING GIST (route_geom);` | Accelerates `ST_DWithin` against route polylines. |
| Owner's rides | `CREATE INDEX idx_rides_owner ON rides (owner_id, departure_at DESC) WHERE deleted_at IS NULL;` | Fast "My Rides" dashboard load. |
| Join requests per ride | `CREATE UNIQUE INDEX uq_join_req_active ON join_requests (ride_id, requester_id) WHERE status IN ('PENDING', 'ACCEPTED');` | Prevents duplicate active requests while allowing re-request after `WITHDRAWN`/`REJECTED`. |
| Participant lookup | `CREATE INDEX idx_participants_ride ON ride_participants (ride_id, status);` | Fast approved-passenger list & seat count verification. |
| Chat message pagination | `CREATE INDEX idx_messages_conv_created ON messages (conversation_id, created_at DESC) WHERE deleted_at IS NULL;` | Keyset pagination for real-time chat scrollback. |
| Unread notifications | `CREATE INDEX idx_notif_user_unread ON notifications (user_id, created_at DESC) WHERE is_read = FALSE;` | Partial index for notification badge count & inbox. |
| Payment webhook idempotency | `CREATE UNIQUE INDEX uq_webhook_provider_event ON payment_webhook_events (provider, external_event_id);` | Guarantees at-most-once webhook processing. |

---

## 6. Database Security, Privacy & Retention

1. **Private Document Keys**: `student_verifications.id_doc_object_key` and `vehicle_documents.doc_object_key` store opaque object keys in private MinIO/S3 buckets—never public URLs. Access requires backend authorization + short-lived signed URLs (300s TTL) + `audit_logs` entry.
2. **Encrypted Sensitive Fields**: `users.phone_encrypted`, `external_booking_refs.booking_ref_encrypted`, and `vehicles.reg_number_encrypted` are encrypted at rest (application-layer AES-GCM / Fernet + DB `pgcrypto` option) and masked in public DTOs.
3. **Never Stored**: Plaintext passwords (Argon2id only), raw card numbers, CVVs, or UPI PINs.
4. **Consent-Scoped Location**: `ride_location_shares` requires `consent_granted = TRUE` and `expires_at > NOW()`, automatically invalidated when `rides.ride_status` transitions to `COMPLETED` or `CANCELLED`.
5. **Retention & Deletion**:
   - `otp_verifications`: purged after 24 hours.
   - `ride_location_shares`: purged 7 days after `expires_at` (unless linked to an open `safety_incidents` record).
   - Account deletion: anonymizes PII (`email`, `phone_encrypted`, `full_name`) and revokes `user_sessions`, while retaining anonymized `payments` and `audit_logs` for statutory/safety integrity.

---

## 7. Migration Strategy

- Managed via **Alembic** (`backend/alembic/versions/`).
- `0001_initial_schema.py` enables `postgis` & `pgcrypto`, creates all `ENUM` types, tables, constraints, and initial indexes.
- Production index additions use `op.execute("CREATE INDEX CONCURRENTLY ...")` outside transaction blocks (`autocommit_block`) to avoid table locks.
- Every migration includes an explicit `downgrade()` path.

---

## 8. Database Design Decision Records (DB-ADRs)

- **DB-ADR-001 (UUID PKs)**: Chosen over `BIGSERIAL` to prevent IDOR enumeration across student rides, join requests, and documents.
- **DB-ADR-002 (PostGIS `GEOGRAPHY(4326)`)**: Chosen over `GEOMETRY` or Haversine SQL for meter-accurate radius & route-corridor queries in Dehradun.
- **DB-ADR-003 (Row-Locked Seat Allocation)**: `SELECT available_seats FROM rides WHERE id = :ride_id FOR UPDATE` paired with `CHECK (available_seats >= 0)` guarantees zero overbooking under concurrent owner approvals.
- **DB-ADR-004 (Isolated `external_booking_refs`)**: Prevents accidental serialization of private Uber/Ola/Rapido booking references into public ride discovery responses.
- **DB-ADR-005 (No Unbounded `LocationHistory`)**: Replaced continuous GPS archiving with TTL-scoped `ride_location_shares` + point-in-time `sos_alerts` snapshots to enforce privacy-by-design.
