from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List

from database.db import (
    init_db,
    seed_resources,
    seed_users,
    create_emergency,
    batch_create_emergencies,
    get_emergencies,
    get_emergency_by_id,
    get_resources,
    create_sos_alert,
    get_sos_alerts,
    update_sos_status,
    get_assignments,
    get_dashboard_stats,
    reset_or_release_emergency,
    ensure_local_resources_near,
    get_db_backend_info,
    authenticate_user,
    create_user,
    get_user_by_username,
    update_user_credentials
)
from backend.priority import calculate_priority
from backend.llm import analyze_emergency, detect_required_resources
from backend.allocation import allocate_resources, allocate_concurrent_emergencies
from backend.benchmark import run_full_benchmark_and_calibration
from backend.dataset import generate_synthetic_dataset, seed_synthetic_dataset_to_db
from backend.auth import create_access_token, verify_token
from backend.assistant import chat_with_assistant
from backend.location import (
    geocode_location,
    search_locations,
    reverse_geocode,
    detect_current_location,
    extract_location_from_text
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_resources()
    seed_users()
    yield


app = FastAPI(
    title="AERAS API",
    description="Adaptive Emergency Resource Allocation System with PostgreSQL/Supabase Data Layer, Concurrent <500ms Dispatch & Global Location Detection",
    version="2.2",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str = "user"
    full_name: str = ""


class ChangeCredentialsRequest(BaseModel):
    current_username: str
    current_password: str
    new_username: Optional[str] = None
    new_password: Optional[str] = None
    full_name: Optional[str] = None
    expected_role: Optional[str] = None


class ChatRequest(BaseModel):
    message: str
    chat_history: Optional[List[dict]] = None


class EmergencyRequest(BaseModel):
    emergency_type: str
    location: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    victim_count: int = Field(default=1, ge=0)
    severity: int = Field(default=3, ge=1, le=5)
    medical_risk: int = Field(default=3, ge=1, le=5)
    urgency: int = Field(default=3, ge=1, le=5)
    vulnerability: int = Field(default=0, ge=0, le=5)
    waiting_time: int = Field(default=0, ge=0)
    weather: str = "Clear / Normal"
    description: str = ""
    auto_provision_region: bool = True


class BatchEmergencyRequest(BaseModel):
    emergencies: List[EmergencyRequest]
    persist: bool = True


@app.get("/")
def home():
    db_info = get_db_backend_info()
    return {
        "message": "AERAS API is running",
        "status": "Online",
        "version": "2.2",
        "data_layer": db_info["target"],
        "features": [
            "Dynamic Priority",
            "PostgreSQL / Supabase / WAL SQLite Data Layer",
            "Concurrent Multi-Emergency Hungarian (<500ms SLA)",
            "Global Location Detection (Nominatim + IP GIS)",
            "RBAC Auth",
            "AI Assistant"
        ]
    }


# LOCATION DETECTION ENDPOINTS
@app.get("/locations/search")
def api_search_locations(q: str = Query(..., min_length=2), limit: int = 5):
    return {"query": q, "results": search_locations(q, limit=limit)}


@app.get("/locations/geocode")
def api_geocode_location(q: str = Query(..., min_length=2)):
    res = geocode_location(q)
    if not res:
        raise HTTPException(status_code=404, detail=f"Could not detect coordinates for location: {q}")
    return res


@app.get("/locations/reverse")
def api_reverse_geocode(lat: float, lon: float):
    return reverse_geocode(lat, lon)


@app.get("/locations/detect")
def api_detect_current():
    return detect_current_location()


# AUTHENTICATION ENDPOINTS
@app.post("/auth/login")
def login(creds: LoginRequest):
    user = authenticate_user(creds.username, creds.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }


@app.post("/auth/register")
def register(data: RegisterRequest):
    user_id = create_user(
        username=data.username,
        password=data.password,
        role="user",
        full_name=data.full_name
    )
    if not user_id:
        raise HTTPException(status_code=400, detail="Username already exists")

    new_user = get_user_by_username(data.username)
    token = create_access_token(new_user)
    return {
        "message": "User registered successfully",
        "access_token": token,
        "user": new_user
    }


@app.post("/auth/change-credentials")
def change_credentials(data: ChangeCredentialsRequest):
    ok, msg, updated = update_user_credentials(
        current_username=data.current_username,
        current_password=data.current_password,
        new_username=data.new_username,
        new_password=data.new_password,
        full_name=data.full_name,
        expected_role=data.expected_role,
    )
    if not ok or not updated:
        raise HTTPException(status_code=400, detail=msg)
    token = create_access_token(updated)
    return {
        "success": True,
        "message": msg,
        "access_token": token,
        "user": updated,
    }


@app.get("/auth/me")
def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Bearer token")

    token = authorization.split(" ")[1]
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token is expired or invalid")

    user = get_user_by_username(payload["username"])
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# AI EMERGENCY ASSISTANT ENDPOINT
@app.post("/assistant/chat")
def assistant_chat(data: ChatRequest):
    response = chat_with_assistant(data.message, data.chat_history)
    return response


# EMERGENCY & DISPATCH ENDPOINTS
@app.get("/stats")
def stats():
    return get_dashboard_stats()


@app.get("/emergencies")
def emergencies():
    return get_emergencies()


@app.get("/emergencies/{emergency_id}")
def emergency_detail(emergency_id: int):
    em = get_emergency_by_id(emergency_id)
    if not em:
        raise HTTPException(status_code=404, detail="Emergency not found")
    return em


@app.get("/resources")
def resources():
    return get_resources()


@app.get("/assignments")
def assignments(emergency_id: int = None):
    return get_assignments(emergency_id)


@app.get("/sos")
def sos_alerts(status: str = "ACTIVE"):
    return get_sos_alerts(status=status)


@app.post("/sos/{alert_id}/resolve")
def resolve_sos(alert_id: int):
    update_sos_status(alert_id, "RESOLVED")
    return {"success": True, "message": f"SOS Alert {alert_id} resolved"}


@app.post("/emergencies")
def report_emergency(data: EmergencyRequest):
    emergency_data = data.model_dump()

    # Auto-detect coordinates if omitted
    detected_source = "Manual Coordinates"
    if emergency_data.get("latitude") is None or emergency_data.get("longitude") is None:
        geo = geocode_location(data.location) or extract_location_from_text(data.description)
        if geo:
            emergency_data["latitude"] = geo["latitude"]
            emergency_data["longitude"] = geo["longitude"]
            detected_source = geo.get("source", "Auto Geocoded")
        else:
            curr = detect_current_location()
            emergency_data["latitude"] = curr["latitude"]
            emergency_data["longitude"] = curr["longitude"]
            detected_source = curr.get("source", "IP Fallback")

    # Station local regional resources if none exist within 50 km
    if data.auto_provision_region:
        ensure_local_resources_near(
            emergency_data["latitude"],
            emergency_data["longitude"],
            emergency_data["location"]
        )

    score, classification = calculate_priority(
        severity=data.severity,
        victim_count=data.victim_count,
        urgency=data.urgency,
        vulnerability=data.vulnerability,
        waiting_time=data.waiting_time,
        medical_risk=data.medical_risk
    )

    analysis = analyze_emergency(
        data.emergency_type,
        data.description,
        data.victim_count,
        data.severity
    )

    emergency_data["priority_score"] = score
    emergency_data["classification"] = classification
    emergency_data["llm_analysis"] = analysis["summary"]

    emergency_id = create_emergency(emergency_data)

    create_sos_alert(
        emergency_id,
        analysis["summary"],
        classification
    )

    emergency_data["id"] = emergency_id

    result = allocate_resources(
        emergency_data,
        analysis["required_resources"]
    )

    return {
        "emergency_id": emergency_id,
        "priority_score": score,
        "classification": classification,
        "detected_location": {
            "location": emergency_data["location"],
            "latitude": emergency_data["latitude"],
            "longitude": emergency_data["longitude"],
            "source": detected_source
        },
        "llm_analysis": analysis,
        "allocation": result
    }


@app.post("/emergencies/{emergency_id}/allocate")
def reallocate(emergency_id: int):
    emergency = get_emergency_by_id(emergency_id)
    if not emergency:
        raise HTTPException(status_code=404, detail="Emergency not found")

    analysis = analyze_emergency(
        emergency["emergency_type"],
        emergency["description"],
        emergency["victim_count"],
        emergency["severity"]
    )

    result = allocate_resources(
        emergency,
        analysis["required_resources"]
    )

    return result


@app.post("/emergencies/{emergency_id}/resolve")
def resolve_emergency(emergency_id: int):
    reset_or_release_emergency(emergency_id)
    return {"success": True, "message": f"Emergency {emergency_id} resolved and resources released"}


@app.post("/emergencies/batch-allocate")
def batch_allocate_emergencies(data: BatchEmergencyRequest):
    """
    Process and globally allocate optimal resources for up to 100+ concurrent
    emergencies within a single sub-500ms batched computation & DB pass.
    """
    prepared = []
    db_rows = []
    for item in data.emergencies:
        em = item.model_dump()
        if em.get("latitude") is None or em.get("longitude") is None:
            geo = geocode_location(em["location"]) or extract_location_from_text(em.get("description", ""))
            if geo:
                em["latitude"] = geo["latitude"]
                em["longitude"] = geo["longitude"]
            else:
                em["latitude"] = 12.9250
                em["longitude"] = 80.1000

        score, classification = calculate_priority(
            severity=em["severity"],
            victim_count=em["victim_count"],
            urgency=em["urgency"],
            vulnerability=em["vulnerability"],
            waiting_time=em["waiting_time"],
            medical_risk=em["medical_risk"],
        )
        em["priority_score"] = score
        em["classification"] = classification
        em["llm_analysis"] = f"{em['emergency_type']} at {em['location']} (Severity {em['severity']}/5)"
        em["status"] = "PENDING"
        reqs = detect_required_resources(em["emergency_type"], em["victim_count"], em["severity"])
        db_rows.append(em)
        prepared.append({"emergency": em, "required_resources": reqs})

    created_ids = []
    if data.persist and db_rows:
        created_ids = batch_create_emergencies(db_rows)
        for idx, eid in enumerate(created_ids):
            prepared[idx]["emergency"]["id"] = eid

    alloc_result = allocate_concurrent_emergencies(prepared, persist=data.persist)
    alloc_result["emergency_ids"] = created_ids
    return alloc_result


@app.get("/system/db")
def system_db_info():
    """Return active data layer telemetry (PostgreSQL / Supabase / WAL SQLite)."""
    return get_db_backend_info()


@app.post("/system/benchmark")
def system_benchmark():
    """Run solver calibration and 100-concurrent-emergency <500ms SLA benchmark."""
    return run_full_benchmark_and_calibration()


@app.get("/dataset/synthetic")
def api_get_synthetic_dataset(
    n_emergencies: int = Query(default=100, ge=1, le=500),
    n_resources: int = Query(default=150, ge=1, le=1000),
    seed: int = 2026,
):
    """Generate and return a structured AERAS synthetic dataset (fleet, emergencies, assignments, SOS alerts)."""
    return generate_synthetic_dataset(
        n_emergencies=n_emergencies,
        n_resources=n_resources,
        seed=seed,
    )


@app.post("/dataset/seed")
def api_seed_synthetic_dataset(
    n_emergencies: int = Query(default=30, ge=1, le=200),
    n_resources: int = Query(default=60, ge=1, le=400),
    seed: int = 2026,
):
    """Seed the active database (Supabase / PostgreSQL / SQLite) with synthetic fleet, emergencies & dispatches."""
    return seed_synthetic_dataset_to_db(
        n_emergencies=n_emergencies,
        n_resources=n_resources,
        seed=seed,
    )