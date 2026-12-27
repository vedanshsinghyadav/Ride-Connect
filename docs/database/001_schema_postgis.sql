-- =============================================================================
-- RideConnect — PostgreSQL 16 + PostGIS 3.4 Schema (v1.1)
-- Student Ride Discovery & Sharing Platform (UPES & Dehradun Corridor)
-- Models supported: EXISTING_CAB (Model A) & PERSONAL_VEHICLE (Model B)
--
-- FUTURE DESIGN: do not run this against the application's database. The real
-- schema is defined by backend/app/models and created by the Alembic migrations.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS postgis;

-- -----------------------------------------------------------------------------
-- ENUM DEFINITIONS
-- -----------------------------------------------------------------------------
CREATE TYPE user_role_type AS ENUM ('PASSENGER', 'RIDE_OWNER', 'VERIFIED_STUDENT', 'ADMIN');
CREATE TYPE account_status_type AS ENUM ('ACTIVE', 'SUSPENDED', 'DELETED');
CREATE TYPE verification_status_type AS ENUM ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED');
CREATE TYPE vehicle_kind_type AS ENUM ('TWO_WHEELER', 'FOUR_WHEELER');

CREATE TYPE ride_type AS ENUM ('EXISTING_CAB', 'PERSONAL_VEHICLE');
CREATE TYPE ride_status_type AS ENUM (
    'DRAFT', 'PUBLISHED', 'FULL', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED', 'EXPIRED'
);
CREATE TYPE join_request_status_type AS ENUM (
    'PENDING', 'ACCEPTED', 'REJECTED', 'WITHDRAWN', 'CANCELLED'
);
CREATE TYPE participant_status_type AS ENUM (
    'CONFIRMED', 'BOARDED', 'COMPLETED', 'CANCELLED', 'NO_SHOW'
);

CREATE TYPE split_rule_type AS ENUM ('EQUAL', 'CUSTOM');
CREATE TYPE contribution_status_type AS ENUM ('PROPOSED', 'AGREED', 'SETTLED', 'DISPUTED', 'CANCELLED');
CREATE TYPE payment_method_type AS ENUM ('CASH', 'SANDBOX_UPI');
CREATE TYPE payment_status_type AS ENUM ('PENDING', 'RECORDED', 'VERIFIED', 'FAILED', 'REFUND_ELIGIBLE', 'REFUNDED');

CREATE TYPE conversation_kind_type AS ENUM ('DIRECT', 'RIDE_GROUP');
CREATE TYPE message_kind_type AS ENUM ('TEXT', 'QUICK_PICKUP', 'SYSTEM');
CREATE TYPE sos_status_type AS ENUM ('ACTIVE', 'ACKNOWLEDGED', 'RESOLVED');
CREATE TYPE ticket_status_type AS ENUM ('OPEN', 'IN_REVIEW', 'RESOLVED', 'CLOSED');

-- =============================================================================
-- MODULE A: IDENTITY & AUTHENTICATION
-- =============================================================================
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    phone_encrypted BYTEA NOT NULL,
    password_hash TEXT NOT NULL,
    is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_phone_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_verified_student BOOLEAN NOT NULL DEFAULT FALSE,
    two_factor_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    account_status account_status_type NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL
);

CREATE TABLE user_roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    role user_role_type NOT NULL,
    granted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    granted_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (user_id, role)
);

CREATE TABLE student_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
    full_name VARCHAR(150) NOT NULL,
    sap_id_hash VARCHAR(128) NOT NULL UNIQUE,
    department VARCHAR(100) NOT NULL,
    campus VARCHAR(30) NOT NULL CHECK (campus IN ('BIDHOLI', 'KANDOLI')),
    gender VARCHAR(20) NOT NULL CHECK (gender IN ('MALE', 'FEMALE', 'OTHER', 'PREFER_NOT_TO_SAY')),
    graduation_year SMALLINT NOT NULL CHECK (graduation_year BETWEEN 2020 AND 2035),
    trust_score NUMERIC(4,2) NOT NULL DEFAULT 5.00 CHECK (trust_score BETWEEN 0.00 AND 5.00),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_hash TEXT NOT NULL UNIQUE,
    device_info VARCHAR(255) NULL,
    ip_address INET NULL,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE login_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    email_attempted VARCHAR(255) NOT NULL,
    ip_address INET NULL,
    user_agent TEXT NULL,
    succeeded BOOLEAN NOT NULL,
    suspicious_flag BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE otp_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel VARCHAR(10) NOT NULL CHECK (channel IN ('EMAIL', 'SMS')),
    otp_hash TEXT NOT NULL,
    attempts SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0 AND attempts <= 5),
    consumed_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE student_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    id_doc_object_key TEXT NOT NULL,
    status verification_status_type NOT NULL DEFAULT 'PENDING',
    rejection_reason TEXT NULL,
    reviewed_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ NULL,
    expires_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE B: VEHICLES & VERIFICATION
-- =============================================================================
CREATE TABLE vehicles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    vehicle_kind vehicle_kind_type NOT NULL,
    reg_number_encrypted BYTEA NOT NULL,
    reg_number_hash VARCHAR(128) NOT NULL UNIQUE,
    make_model VARCHAR(100) NOT NULL,
    color VARCHAR(40) NOT NULL,
    max_passenger_seats SMALLINT NOT NULL CHECK (max_passenger_seats BETWEEN 1 AND 6),
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL
);

CREATE TABLE vehicle_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
    doc_type VARCHAR(30) NOT NULL CHECK (doc_type IN ('RC', 'DRIVING_LICENSE', 'INSURANCE')),
    doc_object_key TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE vehicle_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id UUID NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
    status verification_status_type NOT NULL DEFAULT 'PENDING',
    notes TEXT NULL,
    reviewed_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE C: RIDE MANAGEMENT (EXISTING_CAB & PERSONAL_VEHICLE)
-- =============================================================================
CREATE TABLE rides (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    vehicle_id UUID NULL REFERENCES vehicles(id) ON DELETE RESTRICT,
    ride_type ride_type NOT NULL,
    pickup_label VARCHAR(200) NOT NULL,
    destination_label VARCHAR(200) NOT NULL,
    pickup_point GEOGRAPHY(Point, 4326) NOT NULL,
    destination_point GEOGRAPHY(Point, 4326) NOT NULL,
    departure_at TIMESTAMPTZ NOT NULL,
    estimated_arrival_at TIMESTAMPTZ NULL,
    total_seats SMALLINT NOT NULL CHECK (total_seats > 0 AND total_seats <= 6),
    available_seats SMALLINT NOT NULL CHECK (available_seats >= 0 AND available_seats <= total_seats),
    total_cost NUMERIC(10,2) NOT NULL CHECK (total_cost >= 0),
    suggested_contribution NUMERIC(10,2) NOT NULL CHECK (suggested_contribution >= 0),
    ride_status ride_status_type NOT NULL DEFAULT 'DRAFT',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL,
    CONSTRAINT chk_personal_vehicle_requires_vehicle CHECK (
        (ride_type = 'PERSONAL_VEHICLE' AND vehicle_id IS NOT NULL) OR
        (ride_type = 'EXISTING_CAB')
    )
);

CREATE TABLE external_booking_refs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL UNIQUE REFERENCES rides(id) ON DELETE CASCADE,
    cab_provider VARCHAR(40) NOT NULL CHECK (cab_provider IN ('UBER', 'OLA', 'RAPIDO', 'LOCAL_CAB', 'OTHER')),
    booking_ref_encrypted BYTEA NULL,
    driver_vehicle_note_encrypted BYTEA NULL,
    extra_passengers_permitted BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_routes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL UNIQUE REFERENCES rides(id) ON DELETE CASCADE,
    route_geom GEOGRAPHY(LineString, 4326) NOT NULL,
    distance_meters INTEGER NOT NULL CHECK (distance_meters > 0),
    estimated_duration_sec INTEGER NOT NULL CHECK (estimated_duration_sec > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_stops (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    stop_order SMALLINT NOT NULL CHECK (stop_order >= 1),
    stop_label VARCHAR(200) NOT NULL,
    stop_point GEOGRAPHY(Point, 4326) NOT NULL,
    eta_at TIMESTAMPTZ NULL,
    UNIQUE (ride_id, stop_order)
);

CREATE TABLE ride_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL UNIQUE REFERENCES rides(id) ON DELETE CASCADE,
    female_only BOOLEAN NOT NULL DEFAULT FALSE,
    verified_students_only BOOLEAN NOT NULL DEFAULT TRUE,
    max_detour_meters INTEGER NOT NULL DEFAULT 1500 CHECK (max_detour_meters >= 0),
    instructions TEXT NULL
);

CREATE TABLE ride_attachments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL,
    purpose VARCHAR(40) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE D: JOIN REQUESTS & PARTICIPATION
-- =============================================================================
CREATE TABLE join_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    requester_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    seats_requested SMALLINT NOT NULL DEFAULT 1 CHECK (seats_requested >= 1 AND seats_requested <= 4),
    proposed_contribution NUMERIC(10,2) NULL CHECK (proposed_contribution >= 0),
    pickup_note VARCHAR(255) NULL,
    status join_request_status_type NOT NULL DEFAULT 'PENDING',
    responded_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_participants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    participation_code VARCHAR(24) NOT NULL UNIQUE,
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    join_request_id UUID NOT NULL UNIQUE REFERENCES join_requests(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    seats_allocated SMALLINT NOT NULL CHECK (seats_allocated >= 1),
    status participant_status_type NOT NULL DEFAULT 'CONFIRMED',
    confirmed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ NULL,
    UNIQUE (ride_id, user_id)
);

CREATE TABLE participation_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    participant_id UUID NOT NULL REFERENCES ride_participants(id) ON DELETE CASCADE,
    old_status participant_status_type NULL,
    new_status participant_status_type NOT NULL,
    changed_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_status_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    old_status ride_status_type NULL,
    new_status ride_status_type NOT NULL,
    changed_by UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE E: FARE CONTRIBUTIONS & PAYMENTS
-- =============================================================================
CREATE TABLE fare_contributions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    participant_id UUID NOT NULL UNIQUE REFERENCES ride_participants(id) ON DELETE RESTRICT,
    split_rule split_rule_type NOT NULL DEFAULT 'EQUAL',
    agreed_amount NUMERIC(10,2) NOT NULL CHECK (agreed_amount >= 0),
    status contribution_status_type NOT NULL DEFAULT 'PROPOSED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE contribution_agreements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contribution_id UUID NOT NULL REFERENCES fare_contributions(id) ON DELETE RESTRICT,
    proposed_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    proposed_amount NUMERIC(10,2) NOT NULL CHECK (proposed_amount >= 0),
    accepted_by_owner BOOLEAN NOT NULL DEFAULT FALSE,
    accepted_by_passenger BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    contribution_id UUID NOT NULL REFERENCES fare_contributions(id) ON DELETE RESTRICT,
    payer_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    method payment_method_type NOT NULL,
    amount NUMERIC(10,2) NOT NULL CHECK (amount >= 0),
    status payment_status_type NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payment_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_id UUID NOT NULL REFERENCES payments(id) ON DELETE RESTRICT,
    provider VARCHAR(30) NOT NULL,
    provider_order_id VARCHAR(120) NULL,
    provider_payment_id VARCHAR(120) NULL,
    status payment_status_type NOT NULL,
    raw_meta JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE refund_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_id UUID NOT NULL REFERENCES payments(id) ON DELETE RESTRICT,
    amount NUMERIC(10,2) NOT NULL CHECK (amount >= 0),
    reason TEXT NOT NULL,
    eligible BOOLEAN NOT NULL DEFAULT TRUE,
    processed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payment_webhook_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider VARCHAR(30) NOT NULL,
    external_event_id VARCHAR(150) NOT NULL,
    payload JSONB NOT NULL,
    processed BOOLEAN NOT NULL DEFAULT FALSE,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (provider, external_event_id)
);

CREATE TABLE receipts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    payment_id UUID NOT NULL UNIQUE REFERENCES payments(id) ON DELETE RESTRICT,
    receipt_number VARCHAR(50) NOT NULL UNIQUE,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE F: COMMUNICATION
-- =============================================================================
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    conversation_type conversation_kind_type NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE conversation_participants (
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (conversation_id, user_id)
);

CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    message_kind message_kind_type NOT NULL DEFAULT 'TEXT',
    body TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL
);

CREATE TABLE message_attachments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL,
    mime_type VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE message_receipts (
    message_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    delivered_at TIMESTAMPTZ NULL,
    read_at TIMESTAMPTZ NULL,
    PRIMARY KEY (message_id, user_id)
);

-- =============================================================================
-- MODULE G: LOCATION & SAFETY
-- =============================================================================
CREATE TABLE trusted_contacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    contact_name VARCHAR(120) NOT NULL,
    relationship VARCHAR(60) NOT NULL,
    phone_encrypted BYTEA NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ride_location_shares (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    current_point GEOGRAPHY(Point, 4326) NOT NULL,
    consent_granted BOOLEAN NOT NULL DEFAULT TRUE,
    expires_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (ride_id, user_id)
);

CREATE TABLE sos_alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    triggered_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    trigger_point GEOGRAPHY(Point, 4326) NOT NULL,
    status sos_status_type NOT NULL DEFAULT 'ACTIVE',
    note TEXT NULL,
    triggered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ NULL
);

CREATE TABLE safety_incidents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    sos_alert_id UUID NULL REFERENCES sos_alerts(id) ON DELETE SET NULL,
    reported_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    severity VARCHAR(20) NOT NULL CHECK (severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    description TEXT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ NULL
);

CREATE TABLE emergency_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sos_alert_id UUID NOT NULL REFERENCES sos_alerts(id) ON DELETE CASCADE,
    recipient_label VARCHAR(150) NOT NULL,
    channel VARCHAR(20) NOT NULL,
    dispatched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE user_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reported_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    reason VARCHAR(100) NOT NULL,
    details TEXT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (reporter_id <> reported_user_id)
);

CREATE TABLE blocked_users (
    blocker_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);

-- =============================================================================
-- MODULE H: REVIEWS & TRUST
-- =============================================================================
CREATE TABLE reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    reviewer_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    reviewee_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NULL,
    is_moderated BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ NULL,
    UNIQUE (ride_id, reviewer_id, reviewee_id),
    CHECK (reviewer_id <> reviewee_id)
);

CREATE TABLE cancellation_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    actor_role VARCHAR(20) NOT NULL CHECK (actor_role IN ('OWNER', 'PASSENGER')),
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE noshow_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE RESTRICT,
    reported_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    noshow_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    verified_by_admin BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE trust_metrics (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    completed_rides_count INTEGER NOT NULL DEFAULT 0,
    cancellations_count INTEGER NOT NULL DEFAULT 0,
    noshows_count INTEGER NOT NULL DEFAULT 0,
    avg_rating NUMERIC(3,2) NOT NULL DEFAULT 5.00,
    trust_score NUMERIC(4,2) NOT NULL DEFAULT 5.00,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE I: NOTIFICATIONS & SUPPORT
-- =============================================================================
CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notif_type VARCHAR(50) NOT NULL,
    title VARCHAR(150) NOT NULL,
    body TEXT NOT NULL,
    payload JSONB NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE notification_preferences (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    push_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ride_updates_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    chat_enabled BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE support_tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    subject VARCHAR(200) NOT NULL,
    status ticket_status_type NOT NULL DEFAULT 'OPEN',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE support_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id UUID NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
    sender_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    body TEXT NOT NULL,
    attachment_key TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE J: ADMINISTRATION
-- =============================================================================
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(60) NOT NULL,
    entity_id UUID NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE admin_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    target_user_id UUID NULL REFERENCES users(id) ON DELETE SET NULL,
    action_type VARCHAR(60) NOT NULL,
    reason TEXT NOT NULL,
    audit_log_id UUID NULL REFERENCES audit_logs(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE moderation_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    moderator_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    entity_type VARCHAR(40) NOT NULL,
    entity_id UUID NOT NULL,
    decision VARCHAR(40) NOT NULL,
    notes TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE system_announcements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    title VARCHAR(180) NOT NULL,
    body TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE K: AI/ML & RECOMMENDATIONS
-- =============================================================================
CREATE TABLE model_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_name VARCHAR(80) NOT NULL,
    version_tag VARCHAR(40) NOT NULL,
    is_synthetic_trained BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, version_tag)
);

CREATE TABLE model_evaluation_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE CASCADE,
    dataset_label VARCHAR(100) NOT NULL,
    metrics JSONB NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ai_recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL REFERENCES rides(id) ON DELETE CASCADE,
    requester_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    model_version_id UUID NULL REFERENCES model_versions(id) ON DELETE SET NULL,
    match_score NUMERIC(5,4) NOT NULL CHECK (match_score BETWEEN 0.0000 AND 1.0000),
    score_breakdown JSONB NOT NULL,
    explanation TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE demand_forecasts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    corridor_label VARCHAR(120) NOT NULL,
    forecast_window TIMESTAMPTZ NOT NULL,
    predicted_requests INTEGER NOT NULL CHECK (predicted_requests >= 0),
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE risk_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(40) NOT NULL,
    entity_id UUID NOT NULL,
    risk_score NUMERIC(5,4) NOT NULL CHECK (risk_score BETWEEN 0.0000 AND 1.0000),
    factors JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- MODULE L: REWARDS & SUSTAINABILITY
-- =============================================================================
CREATE TABLE reward_badges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(40) NOT NULL UNIQUE,
    title VARCHAR(100) NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE user_rewards (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    badge_id UUID NOT NULL REFERENCES reward_badges(id) ON DELETE CASCADE,
    awarded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, badge_id)
);

CREATE TABLE reward_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ride_id UUID NULL REFERENCES rides(id) ON DELETE SET NULL,
    points INTEGER NOT NULL,
    reason VARCHAR(120) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE sustainability_estimates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ride_id UUID NOT NULL UNIQUE REFERENCES rides(id) ON DELETE CASCADE,
    estimated_co2_saved_kg NUMERIC(8,3) NOT NULL CHECK (estimated_co2_saved_kg >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =============================================================================
-- INDEXES (PERFORMANCE & GEOSPATIAL)
-- =============================================================================
CREATE INDEX idx_rides_active_search ON rides (ride_status, ride_type, departure_at)
    WHERE deleted_at IS NULL AND available_seats > 0;
CREATE INDEX idx_rides_owner ON rides (owner_id, departure_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_rides_pickup_gist ON rides USING GIST (pickup_point);
CREATE INDEX idx_rides_drop_gist ON rides USING GIST (destination_point);
CREATE INDEX idx_ride_routes_geom_gist ON ride_routes USING GIST (route_geom);
CREATE INDEX idx_ride_stops_point_gist ON ride_stops USING GIST (stop_point);

CREATE UNIQUE INDEX uq_join_req_active ON join_requests (ride_id, requester_id)
    WHERE status IN ('PENDING', 'ACCEPTED');
CREATE INDEX idx_join_req_ride_status ON join_requests (ride_id, status, created_at);
CREATE INDEX idx_participants_ride ON ride_participants (ride_id, status);
CREATE INDEX idx_participants_user ON ride_participants (user_id, status);

CREATE INDEX idx_messages_conv_created ON messages (conversation_id, created_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_notif_user_unread ON notifications (user_id, created_at DESC)
    WHERE is_read = FALSE;
CREATE INDEX idx_payments_contrib ON payments (contribution_id, status);
CREATE INDEX idx_audit_actor_created ON audit_logs (actor_id, created_at DESC);
CREATE INDEX idx_location_shares_exp ON ride_location_shares (expires_at);
