# RideConnect — Development Roadmap, Tech Evaluation & Readiness Report

---

## 1. Phase-Wise Development Roadmap (Task H)

Built strictly incrementally: establish a secure, verified MVP before layering advanced AI/ML and Android features.

| Phase | Name | Core Deliverables | Exit / Acceptance Criteria |
|---|---|---|---|
| **1** | **Foundation & Architecture** | Repo scaffolding, environment config (`.env.example`), Docker Compose (PostgreSQL+PostGIS, Redis), migration framework, CI lint/test pipeline, base UI design tokens (deep navy / electric blue / white / green, dark+light themes, i18n setup). | Clean health checks, automated DB migrations run cleanly, CI passes on empty baseline tests. |
| **2** | **Auth & Student Verification** | Registration (`@stu.upes.ac.in` / college email check + OTP simulation/provider), Argon2id hashing, JWT access + rotating refresh tokens, login history, RBAC, student ID upload to private storage with signed-URL admin review & verified badge. | Unverified users cannot post/join verified-only rides; refresh reuse revokes session family; ID docs inaccessible via public URLs. |
| **3** | **Ride Posting & Discovery** | `EXISTING_CAB` & `PERSONAL_VEHICLE` creation flows (with `Vehicles` + `DriverVerifications` for Model B), private field masking (`external_booking_ref`), PostGIS spatial search (pickup/drop radius, route stops, time window, female-only filter), interactive Dehradun/UPES map. | Search returns accurate spatial + temporal matches; sensitive fields excluded from public payloads. |
| **4** | **Matching & Join Request Engine** | Rule-based weighted match scorer (proximity, route overlap, departure delta, detour, preference compatibility) with human-readable match explanations; atomic `JoinRequest` accept/reject/withdraw/waitlist + `RideParticipant` generation. | Concurrency test confirms zero overbooking under parallel accept calls; safety/owner rules never bypassed. |
| **5** | **Fare Contributions & Communication** | Equal/custom cost-split calculator, agreed contribution confirmation, cash ledger + optional sandbox UPI record, receipts/cancellation eligibility; authenticated WebSocket 1:1 & ride-group chat (timestamps, typing, read receipts, masked phone numbers). | Unauthorized users rejected from ride WebSocket rooms; contribution agreement locked prior to final confirmation. |
| **6** | **Safety Centre & Admin Dashboard** | Independent SOS emergency endpoint & alerts, `TrustedContacts`, consent-scoped `RideLocationShares` (auto-stops on completion/cancel), ride start/complete confirmations, ratings/reviews, report/block, Admin moderation & immutable `AuditLogs`. | SOS succeeds even if AI service is down; location sharing returns 403 outside active consented ride window. |
| **7** | **Independent AI/ML Module** | Standalone Python FastAPI AI service: route polyline overlap refinements, smart UPES pickup suggestions, traffic-aware ETA, synthetic UPES dataset generator (labeled synthetic), scikit-learn demand/cancellation/anomaly prototypes, isolated FAQ/chatbot. | Model metrics evaluated on labeled synthetic split; zero direct write authority over approvals, refunds, or SOS. |
| **8** | **Android Application** | Mobile client consuming `/api/v1/` and WebSockets, push notifications (FCM), native GPS location-sharing toggle, offline-tolerant ride pass view. | End-to-end ride discovery, join request, chat, and SOS verified against staging backend. |
| **9** | **Testing, Hardening & Docs** | Security audit (OWASP API checks, rate limits, secret scan), load/concurrency verification, SAD v1.1 finalization, UML/DFD/sequence diagrams, UPES B.Tech synopsis & report bundle, clean GitHub release. | Full unit + integration + E2E test suite passing; reproducible setup from `README.md`. |

> **MVP Cutline**: Completing **Phases 1–6** delivers a complete, secure, demonstrable student ride-sharing web application ready for academic evaluation before layering ML/Android in Phases 7–8.

---

## 2. Technical Decisions Requiring Comparison & Selection (Task I)

Evaluation criteria weighted for an **individual B.Tech developer**: performance, security, cost (free/student tier friendly), spatial/AI ecosystem, and maintenance simplicity.

### 2.1 Backend Framework
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **FastAPI (Python)** | Async-native (WebSockets + HTTP), Pydantic v2 strict validation, automatic OpenAPI docs, shares Python ecosystem with AI/ML service. | Auth/admin scaffolding requires explicit setup (unlike Django Admin). | **Recommended (Primary)** |
| **Django REST Framework** | Built-in ORM, migrations, admin panel. | Async/WebSockets require Django Channels + extra ASGI glue; heavier boilerplate for modern JSON APIs. | Viable alternative if rapid built-in Admin is prioritized |
| **Node.js (NestJS / Express)** | Shared TS language with React. | Splits backend away from Python AI/ML ecosystem; weaker native spatial/data tooling. | Not preferred |

### 2.2 Database & Spatial Engine
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **PostgreSQL + PostGIS** | ACID transactions (`FOR UPDATE` for atomic seats), industry-standard geospatial indexes (`GIST`, `ST_DWithin`, `ST_LineLocatePoint`), JSONB. | Slightly heavier local setup (solved with Docker). | **Recommended** |
| **Plain PostgreSQL** | Simple setup. | Requires custom Haversine/bounding-box SQL without true polyline route overlap. | Insufficient for route overlap |
| **MySQL 8** | Basic spatial support. | Weaker geospatial function set and indexing compared to PostGIS. | Not preferred |

### 2.3 Frontend Web Stack
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **React + TypeScript + Vite + Tailwind** | Fast DX, strong typing against OpenAPI schemas, huge ecosystem (Leaflet/MapLibre, i18next for EN/HI/Hinglish). | Requires disciplined folder/state structure. | **Recommended** |

### 2.4 Android Client (Phase 8)
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **React Native (Expo)** | Shares TypeScript types/API logic with React web frontend; fastest for 1 developer. | Native background GPS needs Expo config plugins / dev builds. | **Recommended for solo dev** |
| **Flutter** | Smooth UI, strong Android builds. | Introduces Dart alongside TS and Python (3rd language). | Good if you prefer Dart |
| **Kotlin (Jetpack Compose)** | Best native GPS/FCM/Android performance. | Doubles frontend effort; zero code reuse with web. | Choose only if native Android is a primary academic goal |

### 2.5 Maps & Routing Engine
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **OpenStreetMap + OSRM (or OpenRouteService)** | Free/open-source, self-hostable or generous free tier, no billing surprise, full route polyline geometry for PostGIS overlap. | Slightly less live traffic precision in Dehradun than Google Maps. | **Recommended (MVP & Route Geometry)** |
| **Mapbox** | Polished UI, good free tier. | Requires card/API quota management. | Optional tile layer upgrade |
| **Google Maps Platform** | Best Dehradun POI & live traffic data. | Strict usage billing & TOS limits on storing/caching route geometries. | Optional Phase 7/9 traffic-ETA add-on |

### 2.6 Real-Time, Push, Storage, Payments & Hosting
| Area | Candidates | Recommended Choice & Rationale |
|---|---|---|
| **Real-Time & Push** | WebSockets + Redis Pub/Sub + FCM | **FastAPI WebSockets + Redis Pub/Sub** for live chat/ride events; **FCM** for mobile/web push. |
| **Private File Storage** | S3 / Cloudflare R2 / MinIO | **MinIO locally + S3-compatible (Cloudflare R2 or AWS S3) in cloud** using pre-signed short-TTL URLs. |
| **Payments** | Cash ledger / Sandbox UPI / Razorpay | **Cash Contribution Ledger first** + **Razorpay Test/Sandbox UPI** as optional Phase 5/6 enhancement (never auto-settling external cabs). |
| **Hosting** | AWS / GCP / Render / Railway + Supabase/Neon | **Dockerized deployment on Railway/Render/Fly.io or AWS EC2/RDS** for predictable low student cost. |
| **AI/ML & LLM** | Rule-based + Scikit-learn + Pandas/NumPy + LLM API | **Rule-based engine (Phase 4)** -> **Scikit-learn (Phase 7)** -> **Optional Gemini/OpenAI API** strictly for FAQ/chat UX. |

---

## 3. Readiness, Gap Analysis & Build-First Report (Task J)

### 3.1 Status Summary
| Category | Status | Details |
|---|---|---|
| **Business Model & Domain Rules** | **Ready** | Clearly defined two-model architecture (`EXISTING_CAB` & `PERSONAL_VEHICLE`) with non-negotiable safety/privacy guardrails. |
| **System Architecture (SAD v1.1)** | **Ready (Pending Review)** | Modular monolith + Python AI/ML boundary, ER schema, and security model documented. |
| **Workspace / Existing Code** | **Missing / Unattached** | No active workspace is open; no RideConnect files exist in `scratch/`. |
| **Implementation & Tests** | **Not Started (Blocked on Approval)** | Intentionally paused per Section 16 until you confirm workspace location and approve architecture/stack. |

### 3.2 What Should Be Built First (Once Approved)
1. **Confirm Workspace**: Either open your existing RideConnect repository as the active workspace (so we audit and preserve it) OR approve creating `C:\Users\vedan\.gemini\antigravity\scratch\rideconnect` as a new repository.
2. **Lock Tech Stack Decisions** (confirm defaults above: FastAPI, PostgreSQL+PostGIS, React+TS, OSM/OSRM, React Native vs. Kotlin/Flutter).
3. **Execute Phase 1**: Initialize repository structure, `docker-compose.yml` (PostGIS + Redis + MinIO), `.env.example`, Alembic migrations, FastAPI skeleton, React+TS skeleton, and GitHub Actions CI.
4. **Execute Phase 2**: Build Authentication, UPES student verification workflow, and private document storage before touching ride features.
