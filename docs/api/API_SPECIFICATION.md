# RideConnect — Complete REST API Specification (`/api/v1/`)

> **Unified Response Envelope**: All endpoints return `{ "success": true, "message": "...", "data": ..., "meta": {} }` or `{ "success": false, "message": "...", "error": { "code": "...", "details": [] } }`.  
> **Note**: Phase 2 `/auth` & `/verification` routes currently return direct DTOs and will adopt the unified envelope in Phase 3.

---

## 1. Authentication & Account (`/api/v1/auth`)

| Method | URL | Purpose | Auth / Role | Key Validation & Errors |
|---|---|---|---|---|
| `POST` | `/auth/register` | Register UPES student (`PASSENGER` + `RIDE_OWNER`) | Public | UPES email domain, unique email/SAP ID; `409`, `422` |
| `POST` | `/auth/verify-otp` | Verify Email or SMS OTP | Public (Rate-limited) | 6-digit OTP, TTL 10m, max 5 attempts; `400`, `429` |
| `POST` | `/auth/otp/resend` | Resend Email/SMS OTP | Public (Rate-limited) | Max 5 / 10m; `429` |
| `POST` | `/auth/login` | Password login + `LoginHistory` | Public | Argon2id verify, flags >=3 failures; `401`, `403` |
| `POST` | `/auth/google` | Optional Google OAuth ID-token login | Public | Verifies UPES hosted domain (`hd`); `401`, `403` |
| `POST` | `/auth/refresh` | Rotate refresh token | Public (Token) | Reuse of revoked token revokes all user sessions; `401` |
| `POST` | `/auth/logout` | Revoke current refresh session | Bearer JWT | Revokes matching `UserSession`; `401` |
| `POST` | `/auth/forgot-password` | Request password reset OTP | Public (Rate-limited) | Generic 200 to avoid email enumeration |
| `POST` | `/auth/reset-password` | Reset password with OTP | Public | Revokes all active sessions on reset; `400` |
| `GET` | `/auth/me` | Current user & roles | Bearer JWT | Excludes `password_hash` & encrypted phone; `401` |
| `GET` | `/auth/sessions` | List active/past sessions | Bearer JWT | User-scoped |
| `DELETE` | `/auth/sessions/{session_id}` | Revoke specific device session | Bearer JWT | Owner-scoped; `404` |
| `GET` | `/auth/login-history` | Recent login attempts | Bearer JWT | Last 20 attempts |
| `DELETE` | `/auth/account` | Request account deletion & PII anonymization | Bearer JWT | Requires password re-confirmation; `403` |

---

## 2. Student Verification & Profiles (`/api/v1/verification`, `/api/v1/profiles`, `/api/v1/vehicles`)

| Method | URL | Purpose | Auth / Role | Notes |
|---|---|---|---|---|
| `POST` | `/verification/student-id` | Submit private student ID object key | Bearer JWT | Never accepts public URL; `409` if pending |
| `GET` | `/verification/status` | View own verification history | Bearer JWT | Returns status & rejection reason |
| `POST` | `/verification/reverify` | Submit updated ID for expired/rejected status | Bearer JWT | Resets to `PENDING` |
| `DELETE` | `/verification/documents/{id}` | Delete unapproved/expired doc from private store | Bearer JWT | Owner-scoped; `403` if audit-locked |
| `GET` | `/profiles/me` / `PATCH /profiles/me` | View or update campus/department/preferences | Bearer JWT | Phone masked in public view |
| `POST` | `/vehicles` | Register personal 2W/4W for Model B | Bearer JWT | Encrypts reg number; `409` duplicate |
| `POST` | `/vehicles/{id}/documents` | Attach private RC/DL/Insurance keys | Bearer JWT | Owner-scoped |
| `GET` | `/vehicles/mine` | List own registered vehicles | Bearer JWT | Masks raw reg number |

---

## 3. Ride Management (`/api/v1/rides`) — `EXISTING_CAB` & `PERSONAL_VEHICLE`

### Example: `POST /api/v1/rides`
- **Auth**: `Bearer JWT` + `VERIFIED_STUDENT` (or configurable campus policy).
- **Request Body (`EXISTING_CAB`)**:
  ```json
  {
    "ride_type": "EXISTING_CAB",
    "publish_immediately": true,
    "pickup_label": "UPES Bidholi Main Gate",
    "pickup_lat": 30.4159,
    "pickup_lng": 77.9668,
    "destination_label": "Jolly Grant Airport (DED)",
    "destination_lat": 30.1897,
    "destination_lng": 78.1803,
    "departure_at": "2026-12-01T09:00:00+05:30",
    "total_seats": 3,
    "total_cost": 1200.00,
    "suggested_contribution": 300.00,
    "external_cab": {
      "cab_provider": "UBER",
      "booking_ref": "UBER-9921-PRIVATE",
      "extra_passengers_permitted": true
    },
    "preferences": { "female_only": false, "verified_students_only": true, "max_detour_meters": 1500 }
  }
  ```
- **Response (`201 Created`)**:
  ```json
  {
    "success": true,
    "message": "Ride published successfully",
    "data": {
      "id": "33333333-3333-3333-3333-333333333301",
      "ride_type": "EXISTING_CAB",
      "ride_status": "PUBLISHED",
      "available_seats": 3,
      "suggested_contribution": 300.00
    },
    "meta": {}
  }
  ```
  *(Note: `external_cab.booking_ref` is encrypted and omitted from public search responses.)*

| Method | URL | Purpose | Auth / Permissions |
|---|---|---|---|
| `POST` | `/rides` | Create ride as `DRAFT` or `PUBLISHED` | Verified Student |
| `POST` | `/rides/{ride_id}/publish` | Transition `DRAFT` → `PUBLISHED` | Ride Owner |
| `PATCH` | `/rides/{ride_id}` | Update stops/time/notes (not after `IN_PROGRESS`) | Ride Owner |
| `POST` | `/rides/{ride_id}/cancel` | Cancel ride & notify confirmed participants | Ride Owner |
| `GET` | `/rides/{ride_id}` | View ride details (private fields masked for non-participants) | Bearer JWT |
| `GET` | `/rides/mine` | List rides posted by me (`?status=...`) | Bearer JWT |
| `GET` | `/rides/upcoming` | Upcoming rides (owner or confirmed passenger) | Bearer JWT |
| `GET` | `/rides/history` | Completed/cancelled/expired ride history | Bearer JWT |

---

## 4. Ride Discovery & Matching (`/api/v1/discovery`)

| Method | URL | Purpose | Key Query Params |
|---|---|---|---|
| `GET` | `/discovery/search` | Spatial + temporal search | `pickup_lat`, `pickup_lng`, `dest_lat`, `dest_lng`, `radius_m`, `departure_after`, `departure_before`, `min_seats`, `ride_type`, `female_only`, `max_contribution`, `sort_by`, `page`, `page_size` |
| `GET` | `/discovery/nearby` | Nearby departing rides | `lat`, `lng`, `radius_m` |
| `POST` | `/discovery/match` | Weighted match scoring + AI explanation | `{ pickup_lat, pickup_lng, dest_lat, dest_lng, departure_at, seats_needed }` |
| `GET` | `/discovery/alternatives/{ride_id}` | Similar rides when a ride is `FULL` | `window_minutes` |

---

## 5. Join Requests & Atomic Seat Allocation (`/api/v1/join-requests`)

| Method | URL | Purpose | Auth / Guard |
|---|---|---|---|
| `POST` | `/rides/{ride_id}/join-requests` | Request seat(s) (`Idempotency-Key` supported) | Verified Student; cannot be owner; `409` duplicate |
| `GET` | `/join-requests/mine` | View requests sent by me | Bearer JWT |
| `GET` | `/rides/{ride_id}/join-requests` | View incoming requests for a ride | Ride Owner only |
| `POST` | `/join-requests/{id}/accept` | Atomically accept (`SELECT ... FOR UPDATE`), allocate seat, issue `participation_code` | Ride Owner only; `409 SEATS_UNAVAILABLE` |
| `POST` | `/join-requests/{id}/reject` | Reject pending request | Ride Owner only |
| `POST` | `/join-requests/{id}/withdraw` | Withdraw own `PENDING` request | Requester only |
| `POST` | `/rides/{ride_id}/participants/leave` | Cancel confirmed participation & release seat atomically | Confirmed Participant |
| `GET` | `/rides/{ride_id}/participants` | View approved participants | Ride Owner or Confirmed Participant |

---

## 6. Fare Contributions & Payments (`/api/v1/contributions`, `/api/v1/payments`)

| Method | URL | Purpose | Notes |
|---|---|---|---|
| `GET` | `/rides/{ride_id}/contributions/suggest` | Compute transparent equal/custom split | Zero hidden platform fee |
| `POST` | `/contributions/{id}/propose` | Propose/counter agreed contribution | Logs `contribution_agreements` |
| `POST` | `/contributions/{id}/agree` | Lock agreed contribution (requires both owner & passenger) | Immutable once `AGREED` |
| `POST` | `/payments/cash` | Record cash contribution settled directly with owner | Status `RECORDED` |
| `POST` | `/payments/sandbox-upi/order` | Create optional Razorpay sandbox UPI order | Clearly labeled sandbox |
| `POST` | `/payments/webhooks/razorpay` | Idempotent webhook handler (`external_event_id` unique) | Verifies HMAC signature |
| `GET` | `/payments/{id}/receipt` | Generate contribution receipt | Owner or Payer |
| `GET` | `/contributions/history` | User's contribution & refund eligibility history | Bearer JWT |

---

## 7. Chat, GPS/Location, Safety/SOS, Notifications, Reviews, Support, Admin & Rewards

| Module | Key Endpoints | Critical Rules |
|---|---|---|
| **Chat** (`/conversations`) | `POST /conversations`, `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/read`, `POST /conversations/{id}/attachments` | Restricted to `conversation_participants`; phone numbers masked |
| **Location & Ride Lifecycle** (`/rides/{id}/location`, `/rides/{id}/start`, `/rides/{id}/complete`) | `POST /rides/{id}/location/start`, `PUT /rides/{id}/location`, `POST /rides/{id}/location/stop`, `GET /rides/{id}/location`, `POST /rides/{id}/start`, `POST /rides/{id}/complete` | Requires `consent_granted=true`; auto-stops on `COMPLETED`/`CANCELLED` |
| **Safety & SOS** (`/safety`) | `POST /safety/sos`, `GET /safety/trusted-contacts`, `POST /safety/trusted-contacts`, `POST /safety/reports`, `POST /safety/block/{user_id}`, `DELETE /safety/block/{user_id}` | **SOS has zero AI dependency**; triggers trusted contacts + Admin immediately |
| **Notifications** (`/notifications`) | `GET /notifications`, `PATCH /notifications/{id}/read`, `PUT /notifications/preferences` | In-app + FCM push |
| **Reviews & Trust** (`/reviews`) | `POST /rides/{id}/reviews`, `GET /users/{id}/ratings`, `POST /reviews/{id}/report`, `POST /rides/{id}/noshow` | Only participants of `COMPLETED` rides may review |
| **Support** (`/support`) | `POST /support/tickets`, `GET /support/tickets`, `POST /support/tickets/{id}/messages` | Private attachment keys |
| **Admin** (`/admin`) | `GET /admin/verifications/pending`, `POST /admin/verifications/{id}/review`, `GET /admin/vehicles/pending`, `POST /admin/users/{id}/suspend`, `POST /admin/users/{id}/restore`, `GET /admin/safety-incidents`, `GET /admin/audit-logs`, `POST /admin/announcements`, `GET /admin/analytics` | `ADMIN` role required; every action writes `audit_logs` |
| **Rewards** (`/rewards`) | `GET /rewards/me`, `GET /rewards/sustainability` | Non-monetary badges & CO2 saved |
