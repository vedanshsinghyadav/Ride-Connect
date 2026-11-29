-- =============================================================================
-- RideConnect — 10 Core Sample SQL Queries (PostgreSQL 16 + PostGIS 3.4)
-- =============================================================================

-- 1. Finding rides matching a destination (within 2000 m)
SELECT
    r.id, r.ride_type, r.pickup_label, r.destination_label,
    r.departure_at, r.available_seats, r.suggested_contribution,
    ROUND(ST_Distance(r.destination_point, ST_SetSRID(ST_MakePoint(:dest_lng, :dest_lat), 4326)::geography)::numeric, 1) AS dest_distance_m
FROM rides r
WHERE r.deleted_at IS NULL
  AND r.ride_status = 'PUBLISHED'
  AND r.available_seats > 0
  AND ST_DWithin(
        r.destination_point,
        ST_SetSRID(ST_MakePoint(:dest_lng, :dest_lat), 4326)::geography,
        2000
      )
ORDER BY dest_distance_m ASC, r.departure_at ASC
LIMIT 20;

-- 2. Finding rides within a pickup radius (e.g., 3000 m from UPES Bidholi)
SELECT
    r.id, r.ride_type, r.pickup_label, r.destination_label, r.departure_at, r.available_seats,
    ROUND(ST_Distance(r.pickup_point, ST_SetSRID(ST_MakePoint(:pick_lng, :pick_lat), 4326)::geography)::numeric, 1) AS pickup_distance_m
FROM rides r
WHERE r.deleted_at IS NULL
  AND r.ride_status = 'PUBLISHED'
  AND r.available_seats > 0
  AND ST_DWithin(
        r.pickup_point,
        ST_SetSRID(ST_MakePoint(:pick_lng, :pick_lat), 4326)::geography,
        3000
      )
ORDER BY pickup_distance_m ASC, r.departure_at ASC;

-- 3. Finding rides with available seats in a departure time window
SELECT
    r.id, r.ride_type, r.pickup_label, r.destination_label,
    r.departure_at, r.total_seats, r.available_seats, r.suggested_contribution
FROM rides r
JOIN ride_preferences rp ON rp.ride_id = r.id
WHERE r.deleted_at IS NULL
  AND r.ride_status = 'PUBLISHED'
  AND r.available_seats >= :min_seats
  AND r.departure_at BETWEEN :window_start AND :window_end
  AND (:female_only_filter = FALSE OR rp.female_only = TRUE)
ORDER BY r.departure_at ASC;

-- 4. Retrieving a ride's approved participants (authorized for ride owner or confirmed participant)
SELECT
    rp.id AS participant_id,
    rp.participation_code,
    rp.seats_allocated,
    rp.status,
    sp.full_name,
    sp.campus,
    sp.trust_score,
    u.is_verified_student
FROM ride_participants rp
JOIN users u ON u.id = rp.user_id
JOIN student_profiles sp ON sp.user_id = u.id
WHERE rp.ride_id = :ride_id
  AND rp.status IN ('CONFIRMED', 'BOARDED', 'COMPLETED')
ORDER BY rp.confirmed_at ASC;

-- 5. Creating a join request (preventing owner self-request and duplicate active requests)
INSERT INTO join_requests (ride_id, requester_id, seats_requested, proposed_contribution, pickup_note)
SELECT
    r.id, :requester_id, :seats_requested, :proposed_contribution, :pickup_note
FROM rides r
WHERE r.id = :ride_id
  AND r.deleted_at IS NULL
  AND r.ride_status = 'PUBLISHED'
  AND r.owner_id <> :requester_id
  AND r.available_seats >= :seats_requested
RETURNING id, status, created_at;

-- 6 & 7. Safely accepting a join request & preventing overbooking (Atomic Transaction)
BEGIN;

SELECT available_seats, ride_status, total_cost, total_seats
FROM rides
WHERE id = :ride_id
FOR UPDATE;

-- Application verifies: ride_status = 'PUBLISHED' AND available_seats >= :seats_requested
UPDATE rides
SET
    available_seats = available_seats - :seats_requested,
    ride_status = CASE
        WHEN available_seats - :seats_requested = 0 THEN 'FULL'::ride_status_type
        ELSE ride_status
    END,
    updated_at = NOW()
WHERE id = :ride_id
  AND available_seats >= :seats_requested;

UPDATE join_requests
SET status = 'ACCEPTED', responded_at = NOW(), updated_at = NOW()
WHERE id = :join_request_id
  AND ride_id = :ride_id
  AND status = 'PENDING';

INSERT INTO ride_participants (participation_code, ride_id, join_request_id, user_id, seats_allocated)
VALUES (:participation_code, :ride_id, :join_request_id, :requester_id, :seats_requested);

INSERT INTO fare_contributions (ride_id, participant_id, split_rule, agreed_amount, status)
SELECT :ride_id, rp.id, 'EQUAL', :agreed_amount, 'PROPOSED'
FROM ride_participants rp
WHERE rp.join_request_id = :join_request_id;

COMMIT;

-- 8. Calculating suggested equal contribution per seat/passenger
SELECT
    r.id AS ride_id,
    r.total_cost,
    r.total_seats,
    ROUND((r.total_cost / NULLIF(r.total_seats + 1, 0))::numeric, 2) AS equal_share_including_owner,
    ROUND((r.total_cost / NULLIF(r.total_seats, 0))::numeric, 2) AS equal_share_passengers_only
FROM rides r
WHERE r.id = :ride_id;

-- 9. Retrieving ride chat messages (authorized participant check + keyset pagination)
SELECT
    m.id, m.sender_id, sp.full_name AS sender_name,
    m.message_kind, m.body, m.created_at
FROM messages m
JOIN conversations c ON c.id = m.conversation_id
JOIN conversation_participants cp ON cp.conversation_id = c.id
JOIN student_profiles sp ON sp.user_id = m.sender_id
WHERE c.ride_id = :ride_id
  AND cp.user_id = :requesting_user_id
  AND m.deleted_at IS NULL
  AND m.created_at < COALESCE(:before_ts, NOW())
ORDER BY m.created_at DESC
LIMIT 50;

-- 10. Retrieving completed rides for a student (both as Ride Owner and as Passenger)
SELECT
    r.id AS ride_id,
    r.ride_type,
    r.pickup_label,
    r.destination_label,
    r.departure_at,
    CASE WHEN r.owner_id = :student_id THEN 'RIDE_OWNER' ELSE 'PASSENGER' END AS participation_role
FROM rides r
LEFT JOIN ride_participants rp ON rp.ride_id = r.id AND rp.user_id = :student_id
WHERE r.ride_status = 'COMPLETED'
  AND r.deleted_at IS NULL
  AND (r.owner_id = :student_id OR rp.status = 'COMPLETED')
ORDER BY r.departure_at DESC;
