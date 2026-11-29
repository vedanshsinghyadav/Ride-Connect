# RideConnect — Complete ER Diagrams (Mermaid)

> All 8 required ER & relationship diagrams for RideConnect (Model A: `EXISTING_CAB` & Model B: `PERSONAL_VEHICLE`).

---

## 1. Complete Conceptual ER Diagram

```mermaid
erDiagram
    USERS ||--o| STUDENT_PROFILES : "has"
    USERS ||--o{ USER_ROLES : "assigned"
    USERS ||--o{ STUDENT_VERIFICATIONS : "submits"
    USERS ||--o{ VEHICLES : "owns"
    VEHICLES ||--o{ VEHICLE_VERIFICATIONS : "verified_by"

    USERS ||--o{ RIDES : "owns_and_posts"
    VEHICLES ||--o{ RIDES : "used_in_personal_ride"
    RIDES ||--o| EXTERNAL_BOOKING_REFS : "optional_private_ref"
    RIDES ||--o| RIDE_ROUTES : "has_geometry"
    RIDES ||--o{ RIDE_STOPS : "includes"
    RIDES ||--o| RIDE_PREFERENCES : "defines"

    RIDES ||--o{ JOIN_REQUESTS : "receives"
    USERS ||--o{ JOIN_REQUESTS : "submits"
    RIDES ||--o{ RIDE_PARTICIPANTS : "confirms"
    JOIN_REQUESTS ||--o| RIDE_PARTICIPANTS : "creates_on_accept"

    RIDES ||--o{ FARE_CONTRIBUTIONS : "splits_cost"
    RIDE_PARTICIPANTS ||--o{ FARE_CONTRIBUTIONS : "agrees_to"
    FARE_CONTRIBUTIONS ||--o{ PAYMENTS : "paid_via"

    RIDES ||--o{ CONVERSATIONS : "hosts_chat"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    USERS ||--o{ TRUSTED_CONTACTS : "registers"
    RIDES ||--o{ RIDE_LOCATION_SHARES : "scopes_gps"
    RIDES ||--o{ SOS_ALERTS : "context_for"
    RIDES ||--o{ REVIEWS : "rated_after"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ AUDIT_LOGS : "audited_in"
    RIDES ||--o{ AI_RECOMMENDATIONS : "scored_in"
    USERS ||--o{ USER_REWARDS : "earns"
```

---

## 2. Logical ER Diagram (Core Entities)

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email UK
        string phone_encrypted
        string password_hash
        boolean is_verified_student
        string account_status
        timestamp deleted_at
    }
    STUDENT_PROFILES {
        uuid id PK
        uuid user_id FK
        string full_name
        string sap_id_hash UK
        string campus
        string gender
        decimal trust_score
    }
    RIDES {
        uuid id PK
        uuid owner_id FK
        uuid vehicle_id FK
        string ride_type
        geography pickup_point
        geography destination_point
        timestamp departure_at
        int total_seats
        int available_seats
        decimal total_cost
        decimal suggested_contribution
        string ride_status
        timestamp deleted_at
    }
    JOIN_REQUESTS {
        uuid id PK
        uuid ride_id FK
        uuid requester_id FK
        int seats_requested
        decimal proposed_contribution
        string status
        timestamp created_at
    }
    RIDE_PARTICIPANTS {
        uuid id PK
        string participation_code UK
        uuid ride_id FK
        uuid join_request_id FK
        uuid user_id FK
        int seats_allocated
        string status
    }
    FARE_CONTRIBUTIONS {
        uuid id PK
        uuid ride_id FK
        uuid participant_id FK
        decimal agreed_amount
        string split_rule
        string status
    }

    USERS ||--|| STUDENT_PROFILES : "profile"
    USERS ||--o{ RIDES : "posts"
    RIDES ||--o{ JOIN_REQUESTS : "receives"
    USERS ||--o{ JOIN_REQUESTS : "requests"
    JOIN_REQUESTS ||--o| RIDE_PARTICIPANTS : "accepted_into"
    RIDES ||--o{ RIDE_PARTICIPANTS : "participants"
    RIDE_PARTICIPANTS ||--|| FARE_CONTRIBUTIONS : "contribution"
```

---

## 3. Physical Database ER Diagram (Columns, Types & Constraints)

```mermaid
erDiagram
    users {
        uuid id PK "DEFAULT gen_random_uuid()"
        varchar email UK "NOT NULL"
        bytea phone_encrypted "NOT NULL"
        text password_hash "NOT NULL (Argon2id)"
        boolean is_verified_student "DEFAULT FALSE"
        varchar account_status "ACTIVE|SUSPENDED|DELETED"
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }
    rides {
        uuid id PK
        uuid owner_id FK "REFERENCES users(id)"
        uuid vehicle_id FK "NULLABLE REFERENCES vehicles(id)"
        ride_type ride_type "EXISTING_CAB|PERSONAL_VEHICLE"
        geography pickup_point "GEOGRAPHY(Point,4326)"
        geography destination_point "GEOGRAPHY(Point,4326)"
        timestamptz departure_at "NOT NULL"
        smallint total_seats "CHECK (> 0)"
        smallint available_seats "CHECK (>= 0 AND <= total_seats)"
        numeric total_cost "NUMERIC(10,2)"
        numeric suggested_contribution "NUMERIC(10,2)"
        ride_status ride_status "DRAFT..EXPIRED"
        timestamptz deleted_at
    }
    ride_routes {
        uuid id PK
        uuid ride_id FK "UNIQUE REFERENCES rides(id)"
        geography route_geom "GEOGRAPHY(LineString,4326)"
        integer distance_meters
        integer estimated_duration_sec
    }
    join_requests {
        uuid id PK
        uuid ride_id FK "REFERENCES rides(id)"
        uuid requester_id FK "REFERENCES users(id)"
        smallint seats_requested "CHECK (>= 1)"
        numeric proposed_contribution "NUMERIC(10,2)"
        join_request_status status "PENDING..CANCELLED"
        timestamptz created_at
    }
    ride_participants {
        uuid id PK
        varchar participation_code UK "NOT NULL"
        uuid ride_id FK "REFERENCES rides(id)"
        uuid join_request_id FK "UNIQUE REFERENCES join_requests(id)"
        uuid user_id FK "REFERENCES users(id)"
        smallint seats_allocated "CHECK (>= 1)"
        participant_status status "CONFIRMED..NO_SHOW"
    }

    users ||--o{ rides : "owner_id"
    rides ||--|| ride_routes : "ride_id"
    rides ||--o{ join_requests : "ride_id"
    users ||--o{ join_requests : "requester_id"
    join_requests ||--o| ride_participants : "join_request_id"
    rides ||--o{ ride_participants : "ride_id"
```

---

## 4. Authentication & Verification Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : "has_roles"
    USERS ||--o{ USER_SESSIONS : "holds_refresh_tokens"
    USERS ||--o{ LOGIN_HISTORY : "logs_attempts"
    USERS ||--o{ OTP_VERIFICATIONS : "verifies_email_mobile"
    USERS ||--|| STUDENT_PROFILES : "owns_profile"
    USERS ||--o{ STUDENT_VERIFICATIONS : "submits_id"
    USERS ||--o{ VEHICLES : "registers"
    VEHICLES ||--o{ VEHICLE_DOCUMENTS : "attaches_rc_dl"
    VEHICLES ||--o{ VEHICLE_VERIFICATIONS : "reviewed_by_admin"

    USER_ROLES {
        uuid id PK
        uuid user_id FK
        varchar role "PASSENGER|RIDE_OWNER|VERIFIED_STUDENT|ADMIN"
    }
    USER_SESSIONS {
        uuid id PK
        uuid user_id FK
        text refresh_token_hash UK
        boolean is_revoked
        timestamptz expires_at
    }
    OTP_VERIFICATIONS {
        uuid id PK
        uuid user_id FK
        varchar channel "EMAIL|SMS"
        varchar otp_hash
        smallint attempts
        timestamptz expires_at
    }
    STUDENT_VERIFICATIONS {
        uuid id PK
        uuid user_id FK
        text id_doc_object_key
        varchar status "PENDING|APPROVED|REJECTED|EXPIRED"
        uuid reviewed_by FK
    }
```

---

## 5. Ride & Join Request Relationship Diagram

```mermaid
erDiagram
    RIDES ||--o| EXTERNAL_BOOKING_REFS : "private_cab_ref"
    RIDES ||--o| RIDE_ROUTES : "polyline"
    RIDES ||--o{ RIDE_STOPS : "ordered_stops"
    RIDES ||--o| RIDE_PREFERENCES : "rules"
    RIDES ||--o{ RIDE_ATTACHMENTS : "optional_media"
    RIDES ||--o{ RIDE_STATUS_HISTORY : "transitions"
    RIDES ||--o{ JOIN_REQUESTS : "receives"
    JOIN_REQUESTS ||--o| RIDE_PARTICIPANTS : "accepted_creates"
    RIDE_PARTICIPANTS ||--o{ PARTICIPATION_HISTORY : "state_log"

    EXTERNAL_BOOKING_REFS {
        uuid id PK
        uuid ride_id FK "UNIQUE"
        varchar cab_provider "UBER|OLA|RAPIDO|OTHER"
        bytea booking_ref_encrypted "private"
        boolean extra_passengers_confirmed
    }
    RIDE_STOPS {
        uuid id PK
        uuid ride_id FK
        smallint stop_order
        varchar stop_label
        geography stop_point
        timestamptz eta_at
    }
    RIDE_PREFERENCES {
        uuid id PK
        uuid ride_id FK "UNIQUE"
        boolean female_only
        boolean verified_students_only
        integer max_detour_meters
        text instructions
    }
```

---

## 6. Fare Contribution & Payment Relationship Diagram

```mermaid
erDiagram
    RIDES ||--o{ FARE_CONTRIBUTIONS : "total_split"
    RIDE_PARTICIPANTS ||--|| FARE_CONTRIBUTIONS : "passenger_share"
    FARE_CONTRIBUTIONS ||--o{ CONTRIBUTION_AGREEMENTS : "negotiation_history"
    FARE_CONTRIBUTIONS ||--o{ PAYMENTS : "settled_by"
    PAYMENTS ||--o{ PAYMENT_TRANSACTIONS : "attempts"
    PAYMENTS ||--o{ REFUND_RECORDS : "refunds"
    PAYMENTS ||--o| RECEIPTS : "generates"
    PAYMENT_WEBHOOK_EVENTS }o--o| PAYMENTS : "idempotent_sync"

    FARE_CONTRIBUTIONS {
        uuid id PK
        uuid ride_id FK
        uuid participant_id FK
        numeric agreed_amount
        varchar split_rule "EQUAL|CUSTOM"
        varchar status "PROPOSED|AGREED|SETTLED|DISPUTED"
    }
    CONTRIBUTION_AGREEMENTS {
        uuid id PK
        uuid contribution_id FK
        uuid proposed_by FK
        numeric amount
        boolean accepted_by_owner
        boolean accepted_by_passenger
    }
    PAYMENTS {
        uuid id PK
        uuid contribution_id FK
        varchar method "CASH|SANDBOX_UPI"
        numeric amount
        varchar status "PENDING|RECORDED|VERIFIED|REFUNDED"
    }
    PAYMENT_WEBHOOK_EVENTS {
        uuid id PK
        varchar provider
        varchar external_event_id UK
        jsonb payload
        boolean processed
    }
```

---

## 7. Communication Relationship Diagram

```mermaid
erDiagram
    RIDES ||--o{ CONVERSATIONS : "ride_group_or_1to1"
    CONVERSATIONS ||--o{ CONVERSATION_PARTICIPANTS : "members"
    USERS ||--o{ CONVERSATION_PARTICIPANTS : "joins"
    CONVERSATIONS ||--o{ MESSAGES : "contains"
    USERS ||--o{ MESSAGES : "sends"
    MESSAGES ||--o{ MESSAGE_ATTACHMENTS : "has_files"
    MESSAGES ||--o{ MESSAGE_RECEIPTS : "delivery_read"

    CONVERSATIONS {
        uuid id PK
        uuid ride_id FK "NULLABLE"
        varchar conversation_type "DIRECT|RIDE_GROUP"
        timestamptz created_at
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        uuid sender_id FK
        text body
        varchar message_kind "TEXT|QUICK_PICKUP|SYSTEM"
        timestamptz created_at
        timestamptz deleted_at
    }
    MESSAGE_RECEIPTS {
        uuid message_id FK
        uuid user_id FK
        timestamptz delivered_at
        timestamptz read_at
    }
```

---

## 8. Safety & Location Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ TRUSTED_CONTACTS : "emergency_contacts"
    RIDES ||--o{ RIDE_LOCATION_SHARES : "consent_scoped"
    USERS ||--o{ RIDE_LOCATION_SHARES : "publishes_gps"
    RIDES ||--o{ SOS_ALERTS : "emergency_trigger"
    USERS ||--o{ SOS_ALERTS : "triggered_by"
    SOS_ALERTS ||--o{ EMERGENCY_NOTIFICATIONS : "dispatches"
    RIDES ||--o{ SAFETY_INCIDENTS : "incident_record"
    USERS ||--o{ USER_REPORTS : "files_report"
    USERS ||--o{ BLOCKED_USERS : "blocks"

    RIDE_LOCATION_SHARES {
        uuid id PK
        uuid ride_id FK
        uuid user_id FK
        geography current_point
        boolean consent_granted
        timestamptz expires_at "stops on ride end"
    }
    SOS_ALERTS {
        uuid id PK
        uuid ride_id FK "NULLABLE"
        uuid triggered_by FK
        geography trigger_point
        varchar status "ACTIVE|ACKNOWLEDGED|RESOLVED"
        timestamptz triggered_at
    }
    TRUSTED_CONTACTS {
        uuid id PK
        uuid user_id FK
        varchar contact_name
        bytea phone_encrypted
        boolean is_active
    }
```
