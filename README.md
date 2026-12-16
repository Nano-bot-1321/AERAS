# AERAS: Adaptive Emergency Resource Allocation System 🚨

AERAS is an AI-powered emergency management and dispatch system designed to prioritize incoming disaster/emergency incidents, analyze situational risks using LLMs, and allocate optimal response resources (ambulances, fire engines, rescue teams, drones, boats) using the **Hungarian Algorithm** based on geographical distance and estimated travel time.

---

## 🌟 Key Features

1. **Dynamic Priority Scoring**:
   - Calculates priority (0–100) and classification (*Critical, High, Medium, Low*) based on severity, victim count, medical risk, urgency, vulnerability factors, and waiting time.

2. **AI & LLM Incident Analysis**:
   - Analyzes incident descriptions to identify exact resource requirements, extract summaries, and generate immediate civilian safety recommendations.
   - Dual-mode operation:
     - **Gemini AI**: High-fidelity generative reasoning.
     - **Rule-Based Engine**: Resilient offline fallback.

3. **Universal Global Location Detection**:
   - Supports **any location worldwide** (cities, landmarks, street addresses, pincodes, or countries) via OpenStreetMap Nominatim GIS + 28-city offline fallback.
   - Multiple instant detection methods:
     - **Address / Landmark Search**: Real-time multi-candidate geocoding.
     - **One-Click IP / GPS Detection**: Auto-detects the caller's live geographic location.
     - **Interactive Click-on-Map Picker**: Click anywhere on the map to reverse-geocode exact coordinates and street address.
     - **Natural-Language & Form Auto-Resolve**: Extracts locations from AI Assistant chat or plain incident descriptions and auto-stations regional emergency units if the incident is >50 km from existing fleet.

4. **Hungarian Optimization Algorithm**:
   - Utilizes `scipy.optimize.linear_sum_assignment` with a cost matrix combining Haversine distance and speed-adjusted travel time to guarantee globally optimal fleet assignments.

5. **Spatial Situation Map & Dispatch Vectors**:
   - Dual-layer Interactive Tactical Street + Satellite Aerial GIS Map (Folium) with automatic global viewport framing and dashed dispatch route vectors.

6. **Weather & Environmental Risk Modeling**:
   - Dynamic travel speed adjustments and ETA calculations factoring in adverse conditions (Heavy Rain, Floods, Cyclones).

7. **Operational Analytics & CSV Export**:
   - Real-time fleet utilization rates, resolution analytics, breakdown charts by location, category, and priority class, and 1-click CSV report exports.

8. **Role-Based Authentication (Admin vs User)**:
   - Built-in credentials and JWT token authentication.
   - **Admin Portal**: Command dispatch, fleet management, reallocations, situational map, diagnostics, and analytics.
   - **User / Citizen Portal**: SOS incident reporting, live dispatch tracking, survival manuals, and AI assistant.

9. **24/7 AI Emergency Assistant & First-Aid Guide**:
   - Conversational AI triage advisor assisting citizens with life-saving first-aid (CPR, bleeding, burns, choking, stroke FAST, flood/fire evacuation) and automatic location extraction.

10. **Multi-Service Architecture & Containerization**:
    - **FastAPI REST API**: High-performance backend on port `8000`.
    - **Streamlit Web UI**: Real-time dispatch console on port `8501`.
    - **SQLite Database**: Persistent relational storage with automated schema management.
    - **Docker & Compose**: Fully containerized for one-command deployment anywhere.

---

## 🔑 Default Login Credentials

| Role | Username | Password | Access Privileges |
| :--- | :--- | :--- | :--- |
| **Administrator (local demo only)** | `admin` | `admin123` | Full Command: Situational Map, Fleet Dispatch, Reallocate, Resolve, Diagnostics, Analytics |
| **Citizen / User (local demo only)** | `user` | `user123` | Citizen Portal: Report SOS, AI First-Aid Assistant, Track My Emergencies, Safety Guide |


---

## 🏗️ Project Structure

```text
D:\AERAS\
├── app.py                      # Master CLI & runner (Options 1, 2, 3, 4)
├── backend.py                  # Standalone FastAPI launcher
├── start_aeras.bat             # 1-Click Windows Explorer batch launcher
├── create_desktop_shortcut.ps1 # Helper script to create Desktop shortcut
├── Dockerfile                  # Container build instructions
├── docker-compose.yml          # Multi-container orchestration
├── requirements.txt            # Python package dependencies
├── .env                        # Environment configuration (LLM mode, Gemini key)
├── aeras.db                    # SQLite database file
├── backend\
│   ├── main.py                 # FastAPI endpoints, Batch Dispatch, Location & Benchmark APIs
│   ├── location.py             # Worldwide GIS geocoder, reverse lookup, IP & NLP extractor
│   ├── allocation.py           # Vectorized Partitioned Hungarian (<500ms for 100 concurrent)
│   ├── benchmark.py            # Solver priority-weight calibration & 500ms SLA benchmark
│   ├── priority.py             # Mathematical priority scoring
│   ├── distance.py             # Scalar + vectorized NumPy Haversine matrix calculation
│   ├── auth.py                 # JWT authentication & RBAC hashing
│   ├── assistant.py            # Conversational AI Emergency Assistant & first-aid engine
│   └── llm.py                  # Gemini / rule-based incident analyzer
├── database\
│   ├── db.py                   # Multi-backend Data Layer (PostgreSQL Pool / Supabase / WAL SQLite)
│   ├── supabase_adapter.py     # Supabase PostgREST batched CRUD & auth adapter
│   ├── schema_postgres.sql     # PostgreSQL & Supabase production DDL with indexes
│   └── schema.sql              # Local SQLite table specifications
├── frontend\
│   └── dashboard.py            # Streamlit Command Hub, Global Location Detector, GIS Map & BI
└── tests\
    └── test_aeras.py           # Automated unit, concurrency & data layer test suite
```

---

## 🚀 Getting Started

### 1. Prerequisites

Ensure Python 3.10+ is installed. Activate the project virtual environment:
```powershell
.\.venv\Scripts\Activate.ps1
```

### 2. Configuration (`.env`)
- **AI Mode**: Set `LLM_MODE=gemini` and `GEMINI_API_KEY=...` (or leave `LLM_MODE=mock` for offline rule engine).
- **Data Layer (PostgreSQL / Supabase / SQLite)**:
  - **PostgreSQL / Supabase Postgres URI**: set `DATABASE_URL=postgresql://user:password@host:5432/postgres` (uses SQLAlchemy connection pooling + `database/schema_postgres.sql`).
  - **Supabase REST API**: set `SUPABASE_URL=https://<project>.supabase.co` and `SUPABASE_KEY=<key>`.
  - **Default Fallback**: Leave unset to use high-concurrency local SQLite (WAL mode).

### 3. Running AERAS

You can launch AERAS in multiple ways:

#### **Method A: 1-Click Windows Launcher**
Double-click `start_aeras.bat` to launch both backend and frontend servers simultaneously.

#### **Method B: Interactive CLI Menu**
```powershell
python app.py
```
Select an option:
- `[1]` Run Streamlit Dashboard (`http://localhost:8501`)
- `[2]` Run FastAPI Backend (`http://127.0.0.1:8000`)
- `[3]` Run System Diagnostics & Unit Tests
- `[4]` Run Full Stack (Backend + Dashboard)

#### **Method C: Direct Commands**
```powershell
# Run Streamlit Dashboard
python app.py 1

# Run FastAPI Backend Server
python app.py 2

# Run Test Suite
python app.py 3
```

### 4. Deploying on Render

The repository includes a Render Blueprint in [`render.yaml`](./render.yaml). In Render, choose **New → Blueprint**, connect this GitHub repository, and apply the Blueprint. It creates the Streamlit dashboard and a PostgreSQL database. The dashboard uses the database and application logic directly; the FastAPI API is not exposed by this demo Blueprint.

The Blueprint uses the mock LLM mode and free plans where available. Render will prompt you for `AERAS_ADMIN_PASSWORD`; use a strong unique password. Free services may sleep when idle, and database plan availability or limits can change. Review Render's plan and billing details before applying it. Add `GEMINI_API_KEY` as a secret environment variable only if you switch `LLM_MODE` to `gemini`.

This deployment is for demos, not real emergency operations. Public registration creates citizen accounts only; the API is intentionally not exposed by this Blueprint. Do not use this app for real dispatch without a security review and operational hardening.

---

## 🧪 Running Tests, Calibration & 500 ms Concurrency Benchmark

Execute all 10 unit & integration tests (including PostgreSQL/Supabase data layer & 100-concurrent-emergency <500ms SLA):
```powershell
python -m unittest tests/test_aeras.py -v
```

Run the standalone calibration & scaling benchmark (`10 -> 100` concurrent emergencies):
```powershell
python -m backend.benchmark
```

---

## 📡 API Reference (`http://127.0.0.1:8000/docs`)

* `GET  /stats` - Overall incident and resource counts.
* `GET  /system/db` - Active data layer telemetry (PostgreSQL / Supabase / SQLite WAL).
* `POST /system/benchmark` - Run solver calibration & 100-concurrent-emergency SLA benchmark.
* `GET  /locations/search?q=...` - Search matching locations worldwide with coordinates.
* `GET  /locations/geocode?q=...` - Resolve coordinates and structured address for any place.
* `GET  /locations/reverse?lat=...&lon=...` - Reverse-geocode GPS coordinates to street address.
* `GET  /locations/detect` - Auto-detect current location via live IP geolocation.
* `GET  /emergencies` - List all emergencies ordered by priority.
* `POST /emergencies` - Register incident (auto-detects coordinates if omitted) and dispatch fleet.
* `POST /emergencies/batch-allocate` - Concurrently prioritize, allocate, and persist up to 100+ emergencies (<500ms).
* `POST /emergencies/{id}/allocate` - Reallocate resources to an incident.
* `POST /emergencies/{id}/resolve` - Mark incident resolved and release units.
* `GET  /resources` - Fleet inventory and availability.
* `GET  /assignments` - Active and historical dispatch records.
* `GET  /sos` - Active SOS alerts.
* `POST /auth/login` & `POST /auth/register` - Authenticate or register Admin/Citizen accounts.
* `POST /assistant/chat` - Conversational AI Emergency Assistant with location extraction.
