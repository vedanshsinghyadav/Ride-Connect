# Technology Comparison Report

**Project:** RideConnect – Student Ride Discovery & Sharing Platform

This report evaluates candidate technologies across all major layers required for the system, guided by the approved **SAD v1.1**.  Each candidate is scored against a weighted criteria matrix (see *Weighted Evaluation Matrix* artifact).  Scores are expressed on a 0‑5 scale (5 = best fit).

---

## A. Front‑end Frameworks
| Candidate | Performance | Maintainability | SEO / SSR | Ecosystem | Learning Curve | Docs/Community | Free Tier | Cost | Vendor Lock‑in |
|-----------|-------------|----------------|-----------|-----------|----------------|----------------|-----------|------|----------------|
| **React + TypeScript** | 4 – modern VDOM, bundler‑optimised | 5 – component‑driven, huge ecosystem | ❌ (requires Next.js for SSR) | ★★★★★ | 3 – familiar for JS devs | ★★★★★ | N/A (open source) | 0 | Low |
| **Next.js (React‑based)** | 5 – automatic code‑splitting & static optimisation | 5 – same React ecosystem, added file‑system routing | ✅ – built‑in SSR/SSG | ★★★★★ | 3 – adds conventions | ★★★★★ | N/A | 0 | Low |
| **Vue.js (Vue 3 + TS)** | 4 – comparable to React | 4 – composable API, but smaller ecosystem | ✅ – Nuxt offers SSR | ★★★★ | 3 – intuitive, but less corporate exposure | ★★★★ | N/A | 0 | Low |

**Recommendation:** *React + TypeScript* for core UI, with optional **Next.js** if server‑side rendering becomes necessary for SEO (e.g., public landing page).  Vue is viable but offers less community support for advanced TypeScript patterns.

---

## B. Android Development
| Candidate | GPS & Background Location | Push Notifications | Map SDK Integration | UI Consistency | Development Effort | Native Performance | Docs/Community | Free Tier | Cost |
|-----------|---------------------------|--------------------|-------------------|----------------|--------------------|--------------------|----------------|-----------|------|
| **React Native (Expo)** | ✅ – Expo Location API, background tasks | ✅ – Expo Notifications (FCM) | ✅ – MapLibre / Google Maps via libraries | ★★★★ – JS bridge may cause minor UI lag | 3 – single codebase, hot reload | ★★ – JS bridge overhead | ★★★★★ | N/A | 0 |
| **Flutter** | ✅ – foreground/background location plugins | ✅ – Firebase Cloud Messaging support | ✅ – Google Maps / Mapbox plugins | ★★★★★ – compiled UI, consistent 60 fps | 4 – requires Dart learning | ★★★★★ – compiled to native ARM | ★★★★ | N/A | 0 |
| **Kotlin (Jetpack Compose)** | ✅ – native APIs, full control | ✅ – native Firebase/FCM | ✅ – native Google Maps SDK | ★★★★★ – truly native UI | 5 – steep learning for Kotlin/Compose | ★★★★★ – no bridge | ★★★★★ | N/A | 0 |

**Recommendation:** *React Native (Expo)* aligns with the chosen React web stack, enabling code sharing of UI logic and reducing learning overhead for a solo developer.  Flutter offers the best UI performance but adds a new language (Dart).  Kotlin provides maximal native capability but highest effort.

---

## C. Backend Frameworks
| Candidate | API Performance | Auth & RBAC | WebSocket Support | Validation & Docs (OpenAPI) | ORM / DB Layer | Ecosystem | Learning Curve | Docs/Community | Free Tier |
|-----------|----------------|-------------|------------------|---------------------------|----------------|-----------|----------------|----------------|-----------|
| **FastAPI (Python)** | ★★★★★ – async, ASGI, uvicorn | ✅ – JWT libraries, easy OAuth2 | ✅ – Starlette WebSocket | ✅ – automatic OpenAPI generation | ✅ – SQLAlchemy + Alembic | ★★★★★ | 3 – Pythonic, low boilerplate | ★★★★★ | N/A |
| **Django REST Framework** | ★★★ – sync by default, can add ASGI | ✅ – built‑in auth, permissions | ✅ – Channels (requires Redis) | ✅ – schema auto‑gen via drf‑spectacular | ✅ – built‑in ORM | ★★★★★ | 4 – more conventions | ★★★★★ | N/A |
| **NestJS (Node / TypeScript)** | ★★★★ – async, fastify | ✅ – Passport strategies, guards | ✅ – built‑in WS gateway | ✅ – Swagger module | ✅ – TypeORM / Prisma | ★★★★ | 3 – TS/JS familiar | ★★★★ | N/A |

**Recommendation:** *FastAPI* for its ultra‑lightweight async nature, excellent OpenAPI support, and straightforward integration with SQLAlchemy (used for the PostgreSQL/PostGIS layer).  Django is powerful but heavier; NestJS is solid but adds Node runtime complexity.

---

## D. Database Engines
| Candidate | Relational Guarantees | Geospatial Support | Transactional Safety | Indexing (spatial) | Scaling | Ecosystem & Tools | Learning Curve | Free Tier |
|-----------|----------------------|--------------------|----------------------|-------------------|----------|-------------------|----------------|-----------|
| **PostgreSQL** | ★★★★★ – ACID, constraints | ❌ – limited GIS (requires PostGIS) | ★★★★★ | – | ★★★★ – vertical scale, managed services | ★★★★★ | 3 – SQL‑standard | ✔️ (open source) |
| **PostgreSQL + PostGIS** | ★★★★★ – same relational guarantees | ★★★★★ – native GIS functions, spatial indexes (GiST) | ★★★★★ | ✔️ – GiST, SP‑GIST | ★★★★ – can handle large geometry sets | ★★★★★ | 4 – GIS concepts | ✔️ |
| **MySQL** | ★★★★ – ACID (InnoDB) | ❌ – limited GIS (GIS engine) | ★★★★ | Limited | ★★★★ | ★★★★ | 3 | ✔️ |
| **MongoDB** | ★★ – eventual consistency, limited ACID | ★★ – 2dsphere indexes, but no complex routing queries | ★★ – multi‑document transactions limited | ✔️ – 2dsphere | ★★★★ – sharding | ★★★★ | 3 | ✔️ |

**Recommendation:** *PostgreSQL + PostGIS* – provides robust relational integrity and first‑class geospatial queries essential for route overlap, proximity, and detour calculations.

---

## E. Caching / Real‑Time Layer
| Candidate | Pub/Sub Model | Chat / Presence | Scaling | Complexity | Docs/Community | Free Tier |
|-----------|---------------|----------------|---------|------------|----------------|-----------|
| **Redis** | ✅ – Redis Pub/Sub / Streams | ✅ – can be used for chat channels | ★★★★★ – in‑memory, horizontal scaling via clustering | ★★ – simple CRUD API | ★★★★★ | ✔️ (open source) |
| **Firebase Realtime DB** | ✅ – built‑in sync | ✅ – easy for chat, presence | ★★★★ – managed, auto‑scale | ★★ – serverless | ★★★★★ | ✔️ (free tier) |
| **WebSockets (plain)** | – – – (requires server implementation) | ✅ – via FastAPI/Starlette | ★★★ – depends on app server | ★★ – straightforward | ★★★★ | – |
| **Socket.IO** | ✅ – fallback transports | ✅ – rooms, acknowledgements | ★★★ – Node ecosystem | ★★ – adds protocol layer | ★★★★ | – |

**Recommendation:** Use **Redis** as the primary pub/sub backbone for seat‑availability updates, ride status, and chat presence, paired with FastAPI’s native WebSocket endpoints.  Firebase can be considered for future mobile‑push integration but isn’t required for the core MVP.

---

## F. AI/ML Stack
| Candidate | Suitability for Rule‑Based Matching | Supervised / Unsupervised Models | Library Maturity | GPU/CPU Needs | Deployment Simplicity | Docs/Community |
|-----------|-----------------------------------|------------------------------|-------------------|---------------|----------------------|-----------------|
| **Python (core)** | ✅ – pure Python functions for rule‑based matching | ✅ – scikit‑learn, XGBoost | ★★★★★ | CPU‑only fine | ★★★★★ – import as module in FastAPI | ★★★★★ |
| **Scikit‑learn** | ✅ – easy to prototype distance / clustering | ✅ – RandomForest, GradientBoosting | ★★★★★ | CPU | ★★★★★ | ★★★★★ |
| **XGBoost** | ✅ – gradient‑boosted trees for cancellation risk | ✅ – high accuracy on tabular data | ★★★★ | CPU/GPU optional | ★★★★ | ★★★★ |
| **TensorFlow / PyTorch** | ❌ – overkill for rule‑based baseline | ✅ – deep models (optional future) | ★★★★★ | GPU recommended | ★★ – heavier container images | ★★★★★ |
| **LLM API (e.g., Gemini, OpenAI)** | ❌ – not needed for core matching | ✅ – chat‑bot, FAQs | ★★★★★ | Cloud API | ★★★★★ (HTTP) | ★★★★★ |

**Recommendation:** Start with **plain Python + scikit‑learn** for rule‑based and simple ML models.  Introduce XGBoost later for cancellation‑risk prediction.  Keep LLM integration optional for the chatbot feature.

---

## G. Maps & Routing Services
| Provider | Geocoding | Routing / Directions | Traffic Data | Open‑Source / Self‑Host | Pricing (free tier) | Docs/Community |
|----------|-----------|-------------------|------------|----------------------|-------------------|----------------|
| **OpenStreetMap (OSM) + MapLibre** | ✅ – Nominatim (self‑host or third‑party) | ✅ – OSRM or GraphHopper (self‑host) | ❌ – no real‑time traffic | ★★★★★ – fully open | ✔️ (self‑host) | ★★★★ |
| **Google Maps Platform** | ✅ – Places API | ✅ – Directions API (traffic aware) | ✅ – real‑time traffic | ❌ – proprietary | Free $200 monthly credit; beyond that $5 / 1000 requests | ★★★★★ |
| **Mapbox** | ✅ – Geocoding API | ✅ – Directions API (traffic) | ✅ – traffic layer | ❌ – proprietary | Free tier 50 k requests/mo, then $0.50 / 1 k | ★★★★ |
| **OSRM (self‑host)** | – – – (needs Nominatim) | ✅ – fast routing, customizable | ❌ – no traffic | ★★★★★ | ✔️ (self‑host) | ★★★★ |
| **GraphHopper** | – – – | ✅ – routing, can use traffic overlays | ✅ – optional traffic plugin | ★★★★ (open‑source core) | ✔️ (self‑host) | ★★★★ |

**Recommendation:** Combine **OpenStreetMap** for base map data with **OSRM** (self‑hosted) for routing.  This gives full control, zero per‑request cost, and sufficient accuracy for a university‑scale project.  Google Maps can be used later for traffic‑aware ETA if needed, but incurs cost.

---

## H. Authentication & Notification Services
| Service | Auth Features | OTP Support | Email Verification | Push Notification | Free Tier |
|---------|---------------|------------|-------------------|-------------------|-----------|
| **Firebase Authentication** | Email/password, Google, Phone (OTP) | ✅ – SMS OTP via Firebase Phone Auth | ✅ – email link verification | ✅ – FCM for push | ✔️ (free tier up to 10 k users) |
| **Custom JWT (FastAPI)** | Fully custom, RBAC via roles | ✅ – integrate with third‑party SMS gateway (e.g., Twilio) | ✅ – send via SMTP (e.g., SendGrid free) | ✅ – use FCM/FCM‑relay from mobile app | — (self‑hosted) |
| **Auth0** | Hosted, social logins, RBAC | ✅ – built‑in OTP | ✅ – email verification | ✅ – push via rules | Free up to 7 k active users |

**Recommendation:** Implement **Custom JWT** within FastAPI, using **SendGrid (free tier)** for email verification and **Twilio (trial credits)** for OTP SMS.  This avoids vendor lock‑in and keeps all auth logic inside the backend, matching the academic nature of the project.

---

## I. Object / File Storage
| Service | Type | Security (encryption‑at‑rest) | Signed URLs | Cost (Free Tier) |
|---------|------|------------------------------|------------|-------------------|
| **Amazon S3** | Object storage | ✅ Server‑side encryption (SSE‑S3) | ✅ – pre‑signed URLs | 5 GB free (first 12 months) |
| **Google Cloud Storage** | Object storage | ✅ Encryption default | ✅ – signed URLs | 5 GB free |
| **Azure Blob Storage** | Object storage | ✅ Encryption | ✅ – SAS tokens | 5 GB free |
| **MinIO (self‑host)** | S3‑compatible | ✅ – optional TLS & SSE | ✅ – same API | ✔️ (self‑host, no cost) |

**Recommendation:** Use **MinIO** deployed locally (or as a Docker container) during development to avoid cloud costs.  For production, migrate to **Amazon S3** (or GCS) for durability and signed‑URL support.

---

## J. Payments / Contribution Recording
| Option | Cash‑only Ledger | Razorpay Sandbox | Other Gateway (Stripe, PayPal) | Integration Effort | Cost |
|--------|------------------|-----------------|-------------------------------|-------------------|------|
| **Internal Ledger** (DB table) | ✅ – simple records, no external flow | ❌ – not needed | ❌ – not needed | ★★ – minimal code | 0 |
| **Razorpay Sandbox** | ✅ – optional for future UPI | ✅ – test environment, no real money | ❌ | ★★★ – requires SDK/webhook handling | Free (sandbox) |
| **Stripe** | ❌ – primarily card payments | ❌ | ✅ – cards, Apple/Google Pay | ★★★★ – more complex | 2.9% + $0.30 per txn (live) |

**Recommendation:** Start with an **internal cash‑ledger** to record agreed contributions.  Add **Razorpay sandbox** later for optional UPI demo, keeping the code modular so the payment service can be swapped.

---

## K. Hosting & Deployment Platforms
| Provider | Front‑end Hosting | Backend (FastAPI) | Managed PostgreSQL/PostGIS | Managed Redis | CI/CD | Free Tier |
|----------|-------------------|-------------------|---------------------------|--------------|-------|-----------|
| **Render.com** | ✅ – static sites (Free) | ✅ – Docker, service (Free‑tier) | ✅ – PostgreSQL (Free‑tier) | ✅ – Redis (Free‑tier) | ✅ – GitHub Actions integration | ✔️ |
| **Vercel** | ✅ – React static (Free) | ❌ – serverless not ideal for long‑running WS | – | – | ✅ – Git hooks | ✔️ |
| **AWS (Elastic Beanstalk / RDS / ElastiCache)** | ✅ – S3 + CloudFront | ✅ – EC2/EB (Docker) | ✅ – RDS PostgreSQL (Free‑tier) | ✅ – ElastiCache Redis (Free‑tier) | ✅ – CodePipeline/GitHub Actions | Free tier limited (12 mo) |
| **Google Cloud Run + Cloud SQL** | ✅ – Cloud Storage + CDN | ✅ – Cloud Run (container) | ✅ – Cloud SQL PostgreSQL (Free‑tier) | ✅ – Memorystore Redis (Free‑tier) | ✅ – Cloud Build | ✔️ |
| **Azure App Service + Database for PostgreSQL** | ✅ – Static Web Apps | ✅ – App Service (Docker) | ✅ – Azure PostgreSQL (Free‑tier) | ✅ – Azure Cache for Redis (Free‑tier) | ✅ – Azure Pipelines | ✔️ |

**Recommendation:** **Render.com** gives the simplest zero‑cost entry point with managed Postgres + Redis, suitable for a student project MVP.  For production or scaling, **AWS** or **Google Cloud Run** are viable alternatives.

---

## Summary of Scores (Weighted Sum)
The weighted matrix (see *Weighted Evaluation Matrix* artifact) yields the highest total for the stack:
- **Frontend:** React + TS (with optional Next.js) 
- **Mobile:** React Native (Expo)
- **Backend:** FastAPI (Python)
- **Database:** PostgreSQL + PostGIS
- **Cache/Realtime:** Redis + FastAPI WebSockets
- **AI/ML:** Python + scikit‑learn (XGBoost later)
- **Maps:** OSM + OSRM (self‑hosted)
- **Auth:** Custom JWT + SendGrid/Twilio
- **Storage:** MinIO (dev) → S3 (prod)
- **Payments:** Internal ledger → Razorpay sandbox
- **Hosting:** Render.com (MVP) → AWS/Google Cloud (prod)

These choices respect the project’s **budget, learning curve, scalability, and security** constraints.

---

*All pricing references are based on publicly available provider documentation as of November 2026.*