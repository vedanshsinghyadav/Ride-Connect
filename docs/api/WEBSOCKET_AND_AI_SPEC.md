# RideConnect — WebSocket & AI/ML Integration Specification

---

## 1. WebSocket Architecture (`wss://<host>/api/v1/ws`)

### 1.1 Authentication, Authorization & Room Structure
- **Handshake Auth**: Client connects with `Authorization: Bearer <access_token>` (or `?token=<access_token>` fallback for browser WS clients) validated on connect. Unauthenticated connections close with `4001`.
- **Channel / Room Naming & ACLs**:
  - `user:{user_id}` — personal notifications, join-request updates. Only `current_user.id == user_id`.
  - `ride:{ride_id}` — seat updates, ride status, location updates, SOS alerts. Allowed only for `ride.owner_id` or confirmed `ride_participants`.
  - `conv:{conversation_id}` — 1:1 or ride-group chat. Allowed only for `conversation_participants`.
  - `admin:safety` — live SOS dashboard feed. Allowed only for `ADMIN` role.
- **Reliability & Scale**:
  - Redis Pub/Sub bridges multiple FastAPI/Uvicorn workers.
  - Every event carries `event_id` (UUID), `event_type`, `timestamp` (UTC ISO-8601), and `payload`.
  - Clients deduplicate on `event_id`; on reconnect, clients pass `last_seen_at` to REST catch-up endpoints (`/conversations/{id}/messages`, `/notifications`).
  - Chat messages are persisted to PostgreSQL **before** broadcasting on Redis/WebSocket.
  - Rate limit: `20 events / 10s` per socket (typing/chat); `1 location frame / 3s`.

### 1.2 WebSocket Event Catalogue (All 16 Events)

| Event Type | Room | Payload Fields |
|---|---|---|
| `connection.authenticated` | `user:{id}` | `{ user_id, subscribed_rooms[] }` |
| `message.new` | `conv:{id}` | `{ message_id, conversation_id, sender_id, message_kind, body, created_at }` |
| `message.delivered` | `conv:{id}` | `{ message_id, user_id, delivered_at }` |
| `message.read` | `conv:{id}` | `{ message_id, user_id, read_at }` |
| `typing.started` | `conv:{id}` | `{ conversation_id, user_id }` |
| `typing.stopped` | `conv:{id}` | `{ conversation_id, user_id }` |
| `join_request.created` | `user:{owner_id}` | `{ join_request_id, ride_id, requester_id, seats_requested }` |
| `join_request.accepted` | `user:{req_id}` | `{ join_request_id, ride_id, participation_code }` |
| `join_request.rejected` | `user:{req_id}` | `{ join_request_id, ride_id, reason? }` |
| `ride.seats_updated` | `ride:{id}` | `{ ride_id, available_seats, ride_status }` |
| `ride.status_updated` | `ride:{id}` | `{ ride_id, old_status, new_status }` |
| `ride.cancelled` | `ride:{id}` | `{ ride_id, cancelled_by, reason }` |
| `participant.joined` | `ride:{id}` | `{ ride_id, participant_id, display_name, seats_allocated }` |
| `participant.left` | `ride:{id}` | `{ ride_id, participant_id, reason }` |
| `location.updated` | `ride:{id}` | `{ ride_id, user_id, lat, lng, heading?, updated_at }` |
| `sos.triggered` | `ride:{id}`, `admin:safety` | `{ sos_id, ride_id?, triggered_by, lat, lng, triggered_at }` |

---

## 2. Independent Python AI/ML Service Contracts (`/internal/v1/*`)

> **Hard Safety Boundary**: The AI/ML service (`ai_service/`, port `8001`) is **read-only advisory**. It never has write credentials to approve join requests, settle payments, suspend accounts, or intercept SOS alerts.

| Endpoint | Purpose | Timeout & Fallback |
|---|---|---|
| `POST /internal/v1/match/score` | Scores candidate rides using proximity, route overlap, departure delta, detour, and contribution fit; returns `match_score`, `score_breakdown`, and human-readable `explanation[]`. | `1.5s` timeout → fallback to backend deterministic SQL distance + departure sort. |
| `POST /internal/v1/recommendations` | Personalised ranking for a student based on campus & past routes. | `1.5s` timeout → fallback to weighted match score. |
| `POST /internal/v1/forecast/demand` | Predicts UPES/Dehradun corridor demand windows (synthetic-trained prototype initially). | `2.0s` timeout → return cached historical averages. |
| `POST /internal/v1/risk/cancellation` | Estimates cancellation probability (`0..1`) + top feature reasons. | `1.5s` timeout → return `null` (non-blocking). |
| `POST /internal/v1/risk/fraud` | Flags suspicious registration/request bursts for Admin review. | `2.0s` timeout → backend rule-based login/OTP counters remain active. |
| `POST /internal/v1/routing/pickup-suggestions` | Suggests safe UPES pickup nodes (e.g., Bidholi Gate, Kandoli, Prem Nagar Chowk). | `1.5s` timeout → return static campus anchor list. |
| `POST /internal/v1/routing/eta` | Traffic-aware ETA & alternative route summary. | `2.0s` timeout → OSRM baseline duration. |
| `POST /internal/v1/assistant/chat` | FAQ & RideConnect usage chatbot (completely isolated from SOS). | `3.0s` timeout → static FAQ response. |

Every AI response includes `model_name`, `version_tag`, `is_synthetic_trained`, and `explanation` so predictions remain auditable and never misrepresented as production-trained when using synthetic data.
