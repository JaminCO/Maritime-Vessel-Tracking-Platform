

| MARITIME VESSEL TRACKING PLATFORM Full System Architecture Technical Design & Implementation Guide |
| :---- |
| AISStream Integration  |  Real-Time Position Tracking  |  Vessel Verification |
| **ARCHITECTURE DECISION** **DO NOT connect the frontend directly to AISStream.** All AIS data must flow through the backend services layer for security, rate control, and data enrichment. Document Classification: Internal Technical Reference Version 1.0 |

# **1\. Architecture Decision**

| Key Decision: Do NOT Connect Frontend Directly to AISStream API Key Exposure — AISStream API keys would be exposed in client-side code Rate Limiting — Uncontrolled frontend requests would exhaust AISStream quotas Data Enrichment — Backend must merge AIS data with verification status, user permissions, and fleet assignments Cost Control — Each frontend connection counts toward usage; the backend can cache and multiplex Security — MMSI tracking patterns could be exploited; the backend provides a proper access control layer |
| :---- |

# **2\. System Component Overview**

The platform is organized into four primary layers: Client, API Gateway, Application Services, and Data/External. Each layer has clearly defined responsibilities and communicates through controlled interfaces.

## **2.1 Client Layer**

The frontend consists of three client applications communicating with the backend via HTTPS REST and WSS WebSocket connections.

| Component | Technology | Responsibility |
| :---- | :---- | :---- |
| Map Dashboard | Leaflet / Mapbox GL \+ React | Display vessel positions, traffic density, fleet vs. other vessels |
| Fleet Management | React Table | List view of 'My Vessels' with real-time status updates |
| Vessel Details Modal | React | Vessel profile, operational intel, manifest download |
| Verification Flow | React Form | MMSI/Name submission with success modal feedback |
| Admin Portal | React | Pending cases list, approval/rejection actions |
| WebSocket Client | Native WebSocket | Receive real-time position updates via /ws/live endpoint |

*State Management: Redux Toolkit or Zustand for global state (user session, selected vessel, map viewport).*

## **2.2 API Gateway Layer**

| Component | Purpose |
| :---- | :---- |
| NGINX / Cloudflare | Reverse proxy, SSL termination, static file serving |
| Rate Limiter | 100 req/min per IP/user; burst allowance of 150 |
| JWT Middleware | Verify Bearer tokens before routing to services |
| CORS Configuration | Restrict to frontend domain only |

The application layer is composed of a unified FastAPI service with an integrated AISStream worker task. All services communicate internally and expose REST endpoints via the API Gateway.

# **3\. API Endpoint Reference**

## **3.1 Authentication Service**

POST   /api/v1/auth/register      → Create new user account  
POST   /api/v1/auth/login         → Returns JWT (24h expiry)  
POST   /api/v1/auth/refresh       → Refresh expired token  
GET    /api/v1/auth/me            → Current user profile & permissions  

## **3.2 Vessel Service**

GET    /api/v1/vessels/:mmsi                 → Full vessel details (DB + AISStream merge)  
GET    /api/v1/vessels/:mmsi/position        → Current position only (from Redis)  
GET    /api/v1/vessels/:mmsi/manifest        → Download PDF manifest  
GET    /api/v1/vessels/:mmsi/history         → Historical positions (last 7-30 days)

## **3.3 Fleet Service**

GET    /api/v1/fleet/my-vessels              → List of verified vessels under user  
GET    /api/v1/fleet/my-vessels/status       → Aggregated fleet status (counts by status)  
POST   /api/v1/fleet/assign                  → Admin: Assign vessel to user

## **3.4 Verification Service**

POST   /api/v1/verification/submit              → Submit MMSI/name for verification  
GET    /api/v1/verification/status/:id          → Check application status  
GET    /api/v1/admin/verification/pending       → Admin: List pending cases  
POST   /api/v1/admin/verification/:id/approve  → Admin: Approve vessel  
POST   /api/v1/admin/verification/:id/reject   → Admin: Reject with reason

## **3.5 Traffic Service**

GET    /api/v1/traffic/density               → Density for current map bounds  
GET    /api/v1/traffic/conditions            → Environmental data (wind, sea state)  
GET    /api/v1/traffic/other-vessels         → Non-fleet vessels in area  
GET    /api/v1/traffic/active-count          → Total active tracked vessels

## **3.6 WebSocket Service**

Endpoint: wss://api.maritime.com/api/v1/ws/live

Events:  
  position_update:      { mmsi, lat, lon, heading, speed, timestamp }  
  vessel_status_change: { mmsi, navigational_status }  
  fleet_alert:          { type, mmsi, message }

The AISStream Connector is a singleton background task (Python/FastAPI integrated) that maintains a persistent WebSocket connection to AISStream. It is the sole consumer of the AISStream API key and acts as the authoritative source of live vessel position data.

**Responsibilities:**

* Maintain persistent, auto-reconnecting WebSocket connection to wss://stream.aisstream.io/v0/stream

* Parse and validate incoming AIS message types (1, 2, 3 — Position; 5 — Static; 8 — Voyage)

* Write position updates to Redis cache with a 5-minute TTL

* Broadcast position\_update events to all connected WebSocket clients

* Batch-insert position records into PostgreSQL for historical audit

* Update vessel static and voyage data in PostgreSQL when Type 5 / Type 8 messages arrive

### **Subscription Configuration**

\# Subscribe to AIS messages in Nigerian waters  
{  
  "Apikey": "\<from AWS Secrets Manager\>",  
  "BoundingBoxes": \[\[\[4.0, 7.0\], \[10.0, 15.0\]\]\],  
  "FilterMessageTypes": \[1, 2, 3, 5, 8\]  
}

### **Reconnection Strategy**

The connector wraps the WebSocket loop in an outer retry loop. On any connection failure or exception, it logs the error and waits 5 seconds before reconnecting. Exponential backoff should be added in production to avoid thundering-herd issues.

# **5\. Data Layer**

## **5.1 PostgreSQL Schema**

All persistent data is stored in PostgreSQL 15 with the PostGIS extension for geospatial queries. Python's SQL Alchemy (Async) is used for ORM and Alembic for schema migrations. Key tables:

| Table | Primary Key | Purpose |
| :---- | :---- | :---- |
| users | id (UUID) | Authentication, roles (admin / fleet\_operator / viewer) |
| vessels | mmsi (VARCHAR 9\) | Verified vessels with IMO, name, type, dimensions, flag |
| verification\_applications | id (UUID) | Pending/approved/rejected verification requests |
| fleet\_assignments | id (UUID) | Maps users to their authorized vessels |
| position\_history | id (BIGSERIAL) | Timestamped positions for audit and playback |
| audit\_logs | id (BIGSERIAL) | Immutable record of all admin actions |

*A spatial index on position\_history (using PostGIS GIST on ST\_MakePoint) enables efficient bounding-box queries for traffic density calculations.*

## **5.2 Redis Cache Structure**

| Key Pattern | Type | TTL | Purpose |
| :---- | :---- | :---- | :---- |
| vessel:{mmsi}:position | Hash | 300s | Current position: lat, lon, heading, speed, timestamp |
| vessel:{mmsi}:static | Hash | 3600s | Cached static data to reduce DB lookups |
| traffic:density:{bounds\_hash} | String | 60s | Cached traffic density for map viewport |
| rate:limit:{user\_id} | String | 60s | Rate limiting counter |
| session:{user\_id} | String | 86400s | User session data |
| active:vessels | Set | N/A | MMSIs that reported in the last 10 minutes |
| ws:clients | Set | N/A | Active WebSocket client IDs |

# **6\. Key Data Flow Sequences**

## **6.1 User Views Map Dashboard**

* Frontend sends GET /api/traffic/density with viewport bounding box

* Traffic Service checks Redis for a cached density result (60s TTL)

* On cache miss, aggregates active vessel positions from Redis and computes density

* Frontend upgrades to WebSocket (wss://api/live) for real-time updates

* AISStream Connector receives position data, updates Redis, and broadcasts to all WS clients

* Frontend receives position\_update events and updates map markers in real time

## **6.2 Vessel Verification Submission**

* User submits MMSI and vessel name via the Verification Flow form

* Verification Service checks whether the MMSI is already verified in PostgreSQL

* Service queries AISStream Connector for current static data (name, IMO, type, flag)

* Submitted name is compared against AIS-reported name for discrepancy flagging

* Application record created in verification\_applications with status \= 'pending'

* User sees 'Application Received' confirmation modal

## **6.3 Admin Approval Flow**

* Admin fetches pending list from GET /api/admin/verification/pending

* Admin POSTs approval to /api/admin/verification/:id/approve

* Verification Service updates application status to 'approved'

* Vessel record inserted into the vessels table

* Fleet assignment created linking the vessel to the submitting user

* AISStream Connector is notified to add the MMSI to its active tracking set

# **7\. Security & Compliance**

| Concern | Implementation |
| :---- | :---- |
| API Key Protection | AISStream key stored in AWS Secrets Manager; never in source code or environment files |
| Authentication | JWT with 24-hour expiry; refresh token rotation on each use |
| Authorization | RBAC: Admin / Fleet Operator / Viewer roles enforced at service layer |
| Rate Limiting | Per-user: 100 req/min; burst allowance: 150 req/min |
| Data Encryption | TLS 1.3 in transit; AES-256 at rest via RDS encryption |
| Audit Trail | All admin actions written to audit\_logs table (append-only) |
| CORS | Origin restricted to the registered frontend domain only |
| Input Validation | Zod schema validation on all API inputs; parameterized queries prevent SQL injection |

# **8\. Technology Stack**

| Layer | Technology | Justification |
| :---- | :---- | :---- |
| Frontend | React 18 \+ TypeScript | Type safety, component reusability |
| Map | Leaflet / Mapbox GL | Lightweight; good AIS visualization support |
| Real-time | native WebSockets | Lightweight, high-performance real-time communication |
| Backend API | FastAPI (Python) | High-performance async Python framework; automatic OpenAPI docs |
| AISStream Worker | Python (Asyncio) | Integrated worker task using websockets library for upstream stream |
| Database | PostgreSQL 15 \+ PostGIS | Geospatial queries for density; ACID compliance |
| Cache | Redis 7 | High-performance position caching; pub/sub for broadcast |
| Orchestration | Kubernetes (EKS) | Scalability, self-healing, rolling deployments |
| Cloud | AWS | EKS, RDS, S3, Secrets Manager |
| Monitoring | Prometheus \+ Grafana | Metrics collection and dashboard visualization |
| Logging | ELK Stack | Centralized log aggregation for debugging and compliance |

# **9\. Deployment Architecture & Resources**

The platform runs on a Kubernetes cluster (EKS). The AISStream Worker is deployed as a singleton pod to ensure exactly one persistent connection to AISStream. All other services scale horizontally.

## **9.1 Pod Configuration**

| Service | Dev Replicas | Prod Replicas | RAM (Prod) |
| :---- | :---- | :---- | :---- |
| API Service (FastAPI) | 1 | 3 | 2 GB each |
| Frontend (Nginx + React) | 1 | 3 | 512 MB each |
| AISStream Task | Managed | N/A (Integrated in API) | Included in API |
| Redis (Sentinel) | 1 | 3-node cluster | 2 GB each |
| PostgreSQL (RDS) | 1 | Multi-AZ | 4 GB |

# **10\. Summary**

The backend-mediated architecture provides five key advantages over a direct frontend-to-AISStream connection:

| Benefit | Description |
| :---- | :---- |
| Security | AISStream API key is never exposed to the browser; all access is mediated by authenticated service calls |
| Data Enrichment | Raw AIS messages are merged with verification status, fleet assignments, and user permissions before delivery |
| Performance | Redis caching reduces redundant AISStream queries and database load; positions are served in milliseconds |
| Cost Control | A single persistent WebSocket to AISStream serves unlimited frontend users, preventing quota exhaustion |
| Real-time Broadcast | The WebSocket Service broadcasts position updates to all connected clients from a single upstream source |

AISStream remains the authoritative source for live vessel positions and static data. PostgreSQL maintains the authoritative record for all user, fleet, and verification state. Redis serves as the high-speed intermediary that makes real-time map updates practical at scale.