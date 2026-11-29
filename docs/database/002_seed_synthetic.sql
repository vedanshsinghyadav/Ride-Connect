-- =============================================================================
-- RideConnect — SYNTHETIC DEMO SEED DATA (NON-PRODUCTION)
-- WARNING: All identities, emails, coordinates, and fares below are 100%
-- synthetic test fixtures for UPES & Dehradun academic demonstration.
-- =============================================================================

BEGIN;

-- 1. Synthetic Users (Argon2id placeholder hashes; never real passwords)
INSERT INTO users (id, email, phone_encrypted, password_hash, is_email_verified, is_phone_verified, is_verified_student)
VALUES
    ('11111111-1111-1111-1111-111111111101', 'synthetic.aarav@stu.upes.ac.in',  '\x73796e74685f70686f6e655f3031', '$argon2id$v=19$m=65536,t=3,p=4$SYNTHETIC_DEMO_HASH_1', TRUE, TRUE, TRUE),
    ('11111111-1111-1111-1111-111111111102', 'synthetic.diya@stu.upes.ac.in',   '\x73796e74685f70686f6e655f3032', '$argon2id$v=19$m=65536,t=3,p=4$SYNTHETIC_DEMO_HASH_2', TRUE, TRUE, TRUE),
    ('11111111-1111-1111-1111-111111111103', 'synthetic.rohan@stu.upes.ac.in',  '\x73796e74685f70686f6e655f3033', '$argon2id$v=19$m=65536,t=3,p=4$SYNTHETIC_DEMO_HASH_3', TRUE, TRUE, TRUE),
    ('11111111-1111-1111-1111-111111111199', 'synthetic.admin@upes.ac.in',      '\x73796e74685f70686f6e655f3939', '$argon2id$v=19$m=65536,t=3,p=4$SYNTHETIC_DEMO_ADMIN',  TRUE, TRUE, TRUE);

INSERT INTO user_roles (user_id, role) VALUES
    ('11111111-1111-1111-1111-111111111101', 'RIDE_OWNER'),
    ('11111111-1111-1111-1111-111111111101', 'VERIFIED_STUDENT'),
    ('11111111-1111-1111-1111-111111111102', 'PASSENGER'),
    ('11111111-1111-1111-1111-111111111102', 'VERIFIED_STUDENT'),
    ('11111111-1111-1111-1111-111111111103', 'RIDE_OWNER'),
    ('11111111-1111-1111-1111-111111111103', 'PASSENGER'),
    ('11111111-1111-1111-1111-111111111199', 'ADMIN');

INSERT INTO student_profiles (user_id, full_name, sap_id_hash, department, campus, gender, graduation_year)
VALUES
    ('11111111-1111-1111-1111-111111111101', 'Synthetic Aarav Sharma', 'SYNTH_SAP_HASH_001', 'School of Computer Science', 'BIDHOLI', 'MALE', 2027),
    ('11111111-1111-1111-1111-111111111102', 'Synthetic Diya Verma',   'SYNTH_SAP_HASH_002', 'School of Computer Science', 'BIDHOLI', 'FEMALE', 2027),
    ('11111111-1111-1111-1111-111111111103', 'Synthetic Rohan Negi',   'SYNTH_SAP_HASH_003', 'School of Engineering',      'KANDOLI', 'MALE', 2026),
    ('11111111-1111-1111-1111-111111111199', 'Synthetic Platform Admin','SYNTH_SAP_HASH_099', 'Administration',             'BIDHOLI', 'PREFER_NOT_TO_SAY', 2025);

-- 2. Synthetic Personal Vehicle (Model B)
INSERT INTO vehicles (id, owner_id, vehicle_kind, reg_number_encrypted, reg_number_hash, make_model, color, max_passenger_seats, is_verified)
VALUES (
    '22222222-2222-2222-2222-222222222201',
    '11111111-1111-1111-1111-111111111103',
    'FOUR_WHEELER',
    '\x554b303753594e54483031',
    'SYNTH_REG_HASH_UK07_01',
    'Maruti Swift (Synthetic)',
    'White',
    3,
    TRUE
);

-- 3. Synthetic Rides (Model A: EXISTING_CAB & Model B: PERSONAL_VEHICLE)
-- Coordinates (approximate Dehradun / UPES Bidholi / Kandoli / ISBT / Airport)
INSERT INTO rides (
    id, owner_id, vehicle_id, ride_type, pickup_label, destination_label,
    pickup_point, destination_point, departure_at, total_seats, available_seats,
    total_cost, suggested_contribution, ride_status
) VALUES
    (
        '33333333-3333-3333-3333-333333333301',
        '11111111-1111-1111-1111-111111111101',
        NULL,
        'EXISTING_CAB',
        'UPES Bidholi Main Gate',
        'Jolly Grant Airport (DED)',
        ST_SetSRID(ST_MakePoint(77.9668, 30.4159), 4326)::geography,
        ST_SetSRID(ST_MakePoint(78.1803, 30.1897), 4326)::geography,
        NOW() + INTERVAL '4 hours',
        3, 2,
        1200.00, 300.00, 'PUBLISHED'
    ),
    (
        '33333333-3333-3333-3333-333333333302',
        '11111111-1111-1111-1111-111111111103',
        '22222222-2222-2222-2222-222222222201',
        'PERSONAL_VEHICLE',
        'UPES Kandoli Campus',
        'ISBT Dehradun',
        ST_SetSRID(ST_MakePoint(77.9970, 30.3910), 4326)::geography,
        ST_SetSRID(ST_MakePoint(77.9985, 30.2896), 4326)::geography,
        NOW() + INTERVAL '2 hours',
        3, 3,
        450.00, 150.00, 'PUBLISHED'
    );

INSERT INTO external_booking_refs (ride_id, cab_provider, booking_ref_encrypted, extra_passengers_permitted)
VALUES ('33333333-3333-3333-3333-333333333301', 'UBER', '\x53594e54485f554245525f524546', TRUE);

INSERT INTO ride_preferences (ride_id, female_only, verified_students_only, max_detour_meters, instructions)
VALUES
    ('33333333-3333-3333-3333-333333333301', FALSE, TRUE, 1500, 'Synthetic Demo: Leaving Bidholi gate on time.'),
    ('33333333-3333-3333-3333-333333333302', FALSE, TRUE, 2000, 'Synthetic Demo: Passing via Prem Nagar and Ballupur.');

-- 4. Synthetic Join Request + Accepted Participant + Fare Contribution
INSERT INTO join_requests (id, ride_id, requester_id, seats_requested, proposed_contribution, status, responded_at)
VALUES (
    '44444444-4444-4444-4444-444444444401',
    '33333333-3333-3333-3333-333333333301',
    '11111111-1111-1111-1111-111111111102',
    1, 300.00, 'ACCEPTED', NOW()
);

INSERT INTO ride_participants (id, participation_code, ride_id, join_request_id, user_id, seats_allocated, status)
VALUES (
    '55555555-5555-5555-5555-555555555501',
    'RC-SYNTH-2026-0001',
    '33333333-3333-3333-3333-333333333301',
    '44444444-4444-4444-4444-444444444401',
    '11111111-1111-1111-1111-111111111102',
    1, 'CONFIRMED'
);

INSERT INTO fare_contributions (ride_id, participant_id, split_rule, agreed_amount, status)
VALUES (
    '33333333-3333-3333-3333-333333333301',
    '55555555-5555-5555-5555-555555555501',
    'EQUAL', 300.00, 'AGREED'
);

-- 5. Synthetic Baseline Rule-Based Model Entry
INSERT INTO model_versions (model_name, version_tag, is_synthetic_trained, is_active)
VALUES ('weighted_ride_matcher', 'v1.0-rule-baseline', TRUE, TRUE);

COMMIT;
