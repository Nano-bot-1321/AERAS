import csv
import json
import random
from pathlib import Path

from backend.priority import calculate_priority
from backend.llm import detect_required_resources
from backend.allocation import allocate_concurrent_emergencies
import database.db as db


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = BASE_DIR / "data"
SUPABASE_SEED_SQL_PATH = BASE_DIR / "database" / "seed_supabase_synthetic.sql"

CITY_HUBS = [
    # South India
    {"name": "Chennai, Tamil Nadu", "lat": 13.0827, "lon": 80.2707},
    {"name": "Coimbatore, Tamil Nadu", "lat": 11.0168, "lon": 76.9558},
    {"name": "Madurai, Tamil Nadu", "lat": 9.9252, "lon": 78.1198},
    {"name": "Tiruchirappalli, Tamil Nadu", "lat": 10.7905, "lon": 78.7047},
    {"name": "Bengaluru, Karnataka", "lat": 12.9716, "lon": 77.5946},
    {"name": "Mysuru, Karnataka", "lat": 12.2958, "lon": 76.6394},
    {"name": "Hyderabad, Telangana", "lat": 17.3850, "lon": 78.4867},
    {"name": "Visakhapatnam, Andhra Pradesh", "lat": 17.6868, "lon": 83.2185},
    {"name": "Kochi, Kerala", "lat": 9.9312, "lon": 76.2673},
    {"name": "Thiruvananthapuram, Kerala", "lat": 8.5241, "lon": 76.9366},
    # West India
    {"name": "Mumbai, Maharashtra", "lat": 19.0760, "lon": 72.8777},
    {"name": "Pune, Maharashtra", "lat": 18.5204, "lon": 73.8567},
    {"name": "Nagpur, Maharashtra", "lat": 21.1458, "lon": 79.0882},
    {"name": "Ahmedabad, Gujarat", "lat": 23.0225, "lon": 72.5714},
    {"name": "Surat, Gujarat", "lat": 21.1702, "lon": 72.8311},
    {"name": "Panaji, Goa", "lat": 15.4909, "lon": 73.8278},
    # North India
    {"name": "New Delhi, Delhi", "lat": 28.6139, "lon": 77.2090},
    {"name": "Jaipur, Rajasthan", "lat": 26.9124, "lon": 75.7873},
    {"name": "Lucknow, Uttar Pradesh", "lat": 26.8467, "lon": 80.9462},
    {"name": "Kanpur, Uttar Pradesh", "lat": 26.4499, "lon": 80.3319},
    {"name": "Varanasi, Uttar Pradesh", "lat": 25.3176, "lon": 82.9739},
    {"name": "Chandigarh, Punjab", "lat": 30.7333, "lon": 76.7794},
    {"name": "Dehradun, Uttarakhand", "lat": 30.3165, "lon": 78.0322},
    {"name": "Srinagar, Jammu & Kashmir", "lat": 34.0837, "lon": 74.7973},
    # Central, East & Northeast India
    {"name": "Bhopal, Madhya Pradesh", "lat": 23.2599, "lon": 77.4126},
    {"name": "Indore, Madhya Pradesh", "lat": 22.7196, "lon": 75.8577},
    {"name": "Raipur, Chhattisgarh", "lat": 21.2514, "lon": 81.6296},
    {"name": "Patna, Bihar", "lat": 25.5941, "lon": 85.1376},
    {"name": "Ranchi, Jharkhand", "lat": 23.3441, "lon": 85.3096},
    {"name": "Kolkata, West Bengal", "lat": 22.5726, "lon": 88.3639},
    {"name": "Bhubaneswar, Odisha", "lat": 20.2961, "lon": 85.8245},
    {"name": "Guwahati, Assam", "lat": 26.1445, "lon": 91.7362},
]

UNIT_TYPES = [
    ("Ambulance", "AMB", 60, 2),
    ("Fire Truck", "FIRE", 50, 10),
    ("Rescue Team", "RESCUE", 45, 10),
    ("Medical Team", "MED", 45, 5),
    ("Drone", "DRONE", 80, 1),
    ("Rescue Boat", "BOAT", 30, 8),
    ("Emergency Command Unit", "CMD", 40, 5),
]

INCIDENT_TEMPLATES = [
    ("Fire", "Multi-storey commercial fire with smoke plumes reported near {loc}."),
    ("Road Accident", "High-speed highway collision with injured commuters at {loc}."),
    ("Flood", "Flash flooding submerging low-lying residential streets in {loc}."),
    ("Medical Emergency", "Critical cardiac and trauma triage alert received from {loc}."),
    ("Building Collapse", "Partial structural collapse trapping occupants inside building at {loc}."),
    ("Chemical Leak", "Industrial hazardous vapor containment breach detected around {loc}."),
    ("Cyclone", "Severe cyclonic squall uprooting power lines and blocking roads at {loc}."),
    ("Industrial Accident", "Factory machinery fire and worker injury emergency near {loc}."),
    ("Landslide", "Heavy rain triggered slope failure blocking arterial access at {loc}."),
    ("Earthquake", "Seismic tremor causing structural cracks and medical distress in {loc}."),
]

WEATHERS = ["Clear / Normal", "Heavy Rain / Flooding", "Severe Storm / Cyclone"]


def generate_synthetic_fleet(n_resources: int = 120, seed: int = 2026) -> list[dict]:
    """Generate a realistic multi-hub synthetic emergency response fleet."""
    rng = random.Random(seed)
    fleet = []
    for i in range(1, n_resources + 1):
        rtype, prefix, speed, capacity = UNIT_TYPES[(i - 1) % len(UNIT_TYPES)]
        hub = CITY_HUBS[(i - 1) % len(CITY_HUBS)]
        lat = round(hub["lat"] + rng.uniform(-0.025, 0.025), 6)
        lon = round(hub["lon"] + rng.uniform(-0.025, 0.025), 6)
        unit_name = f"SYN-{prefix}-{i:03d}"
        fleet.append({
            "id": i,
            "resource_name": unit_name,
            "name": unit_name,
            "resource_type": rtype,
            "type": rtype,
            "location": hub["name"],
            "latitude": lat,
            "longitude": lon,
            "status": "AVAILABLE",
            "speed": speed,
            "capacity": capacity,
        })
    return fleet


def generate_synthetic_emergencies(n_emergencies: int = 100, seed: int = 2026) -> list[dict]:
    """Generate realistic multi-incident synthetic emergency reports spread across all India hubs."""
    rng = random.Random(seed + 17)
    emergencies = []
    for i in range(1, n_emergencies + 1):
        etype, desc_tmpl = INCIDENT_TEMPLATES[(i - 1) % len(INCIDENT_TEMPLATES)]
        hub = CITY_HUBS[(i - 1) % len(CITY_HUBS)]
        lat = round(hub["lat"] + rng.uniform(-0.03, 0.03), 6)
        lon = round(hub["lon"] + rng.uniform(-0.03, 0.03), 6)
        severity = rng.randint(1, 5)
        victim_count = rng.randint(1, 20)
        urgency = rng.randint(1, 5)
        medical_risk = rng.randint(1, 5)
        vulnerability = rng.randint(0, 5)
        waiting_time = rng.randint(0, 15)
        weather = WEATHERS[(i - 1) % len(WEATHERS)]

        score, classification = calculate_priority(
            severity=severity,
            victim_count=victim_count,
            urgency=urgency,
            vulnerability=vulnerability,
            waiting_time=waiting_time,
            medical_risk=medical_risk,
        )
        reqs = detect_required_resources(etype, victim_count=victim_count, severity=severity)
        summary = (
            f"{etype} incident at {hub['name']} involving {victim_count} victim(s), "
            f"severity {severity}/5 ({classification}, priority {score}/100)."
        )

        emergencies.append({
            "id": i,
            "emergency_type": etype,
            "location": hub["name"],
            "latitude": lat,
            "longitude": lon,
            "victim_count": victim_count,
            "severity": severity,
            "medical_risk": medical_risk,
            "urgency": urgency,
            "vulnerability": vulnerability,
            "waiting_time": waiting_time,
            "weather": weather,
            "description": desc_tmpl.format(loc=hub["name"]),
            "priority_score": score,
            "classification": classification,
            "llm_analysis": summary,
            "required_resources": ", ".join(reqs),
            "required_resources_list": reqs,
            "status": "PENDING",
        })
    return emergencies


def generate_synthetic_dataset(
    n_emergencies: int = 100,
    n_resources: int = 150,
    seed: int = 2026,
) -> dict:
    """
    Build a complete, relationally consistent synthetic dataset (resources, emergencies,
    Hungarian-computed optimal assignments, and SOS alerts) for training, demos, and Supabase import.
    """
    resources = generate_synthetic_fleet(n_resources=n_resources, seed=seed)
    emergencies = generate_synthetic_emergencies(n_emergencies=n_emergencies, seed=seed)

    # Compute mathematically optimal Hungarian dispatch across the synthetic batch
    batch_input = [
        {"emergency": e, "required_resources": e["required_resources_list"]}
        for e in emergencies
    ]
    alloc = allocate_concurrent_emergencies(
        batch_input,
        available_resources=resources,
        persist=False,
        strategy="partitioned_hungarian",
        priority_weight=50.0,
    )

    assignments = []
    dispatched_resource_ids = set()
    assign_id = 1
    for em in emergencies:
        matched = alloc["assignments_by_emergency"].get(em["id"], [])
        if matched:
            em["status"] = "DISPATCHED"
        for a in matched:
            dispatched_resource_ids.add(a["resource_id"])
            assignments.append({
                "id": assign_id,
                "emergency_id": em["id"],
                "resource_id": a["resource_id"],
                "resource_name": a["resource_name"],
                "resource_type": a["resource_type"],
                "distance": a["distance"],
                "eta_minutes": a["eta_minutes"],
                "assignment_cost": a["cost"],
                "status": "ASSIGNED",
            })
            assign_id += 1

    for r in resources:
        if r["id"] in dispatched_resource_ids:
            r["status"] = "DISPATCHED"

    sos_alerts = [
        {
            "id": idx + 1,
            "emergency_id": em["id"],
            "message": em["llm_analysis"],
            "priority": em["classification"],
            "status": "ACTIVE" if em["classification"] in ("Critical", "High") else "ACKNOWLEDGED",
        }
        for idx, em in enumerate(emergencies)
    ]

    class_counts = {}
    for em in emergencies:
        cls = em["classification"]
        class_counts[cls] = class_counts.get(cls, 0) + 1

    # Strip internal helper list before returning clean serializable rows
    clean_emergencies = []
    for em in emergencies:
        copy = dict(em)
        copy.pop("required_resources_list", None)
        clean_emergencies.append(copy)

    return {
        "resources": resources,
        "emergencies": clean_emergencies,
        "assignments": assignments,
        "sos_alerts": sos_alerts,
        "summary": {
            "total_resources": len(resources),
            "total_emergencies": len(clean_emergencies),
            "dispatched_emergencies": sum(1 for e in clean_emergencies if e["status"] == "DISPATCHED"),
            "total_assignments": len(assignments),
            "total_sos_alerts": len(sos_alerts),
            "classification_breakdown": class_counts,
            "solver_compute_ms": alloc["compute_ms"],
        },
    }


def _sql_str(val) -> str:
    return "'" + str(val).replace("'", "''") + "'"


def build_supabase_seed_sql(dataset: dict) -> str:
    """Render schema DDL + synthetic SQL INSERT script compatible with Supabase SQL Editor."""
    schema_ddl = db.POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
    lines = [
        schema_ddl.strip(),
        "",
        "-- =============================================================================",
        "-- AERAS Synthetic Dataset Seed Script (Supabase SQL Editor / PostgreSQL)",
        "-- =============================================================================",
        "",
        "INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity) VALUES",
    ]
    res_vals = []
    for r in dataset["resources"]:
        res_vals.append(
            f"  ({_sql_str(r['resource_name'])}, {_sql_str(r['name'])}, {_sql_str(r['resource_type'])}, "
            f"{_sql_str(r['type'])}, {_sql_str(r['location'])}, {r['latitude']}, {r['longitude']}, "
            f"{_sql_str(r['status'])}, {r['speed']}, {r['capacity']})"
        )
    lines.append(",\n".join(res_vals) + ";")
    lines.append("")
    lines.append(
        "INSERT INTO emergencies (emergency_type, location, latitude, longitude, victim_count, severity, medical_risk, urgency, vulnerability, waiting_time, description, priority_score, classification, llm_analysis, status) VALUES"
    )
    em_vals = []
    for e in dataset["emergencies"]:
        em_vals.append(
            f"  ({_sql_str(e['emergency_type'])}, {_sql_str(e['location'])}, {e['latitude']}, {e['longitude']}, "
            f"{e['victim_count']}, {e['severity']}, {e['medical_risk']}, {e['urgency']}, {e['vulnerability']}, "
            f"{e['waiting_time']}, {_sql_str(e['description'])}, {e['priority_score']}, "
            f"{_sql_str(e['classification'])}, {_sql_str(e['llm_analysis'])}, {_sql_str(e['status'])})"
        )
    lines.append(",\n".join(em_vals) + ";")
    lines.append("")
    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_synthetic_dataset(
    output_dir: Path | str = None,
    n_emergencies: int = 100,
    n_resources: int = 150,
    seed: int = 2026,
) -> dict:
    """Generate and save synthetic CSV, JSON, and Supabase SQL seed files to disk."""
    target_dir = Path(output_dir) if output_dir else DEFAULT_DATA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    dataset = generate_synthetic_dataset(
        n_emergencies=n_emergencies,
        n_resources=n_resources,
        seed=seed,
    )

    res_csv = target_dir / "synthetic_resources.csv"
    em_csv = target_dir / "synthetic_emergencies.csv"
    asg_csv = target_dir / "synthetic_assignments.csv"
    sos_csv = target_dir / "synthetic_sos_alerts.csv"
    json_path = target_dir / "synthetic_aeras_dataset.json"

    _write_csv(res_csv, dataset["resources"])
    _write_csv(em_csv, dataset["emergencies"])
    _write_csv(asg_csv, dataset["assignments"])
    _write_csv(sos_csv, dataset["sos_alerts"])
    json_path.write_text(json.dumps(dataset, indent=2), encoding="utf-8")

    sql_text = build_supabase_seed_sql(dataset)
    SUPABASE_SEED_SQL_PATH.write_text(sql_text, encoding="utf-8")

    return {
        "dataset": dataset,
        "files": {
            "resources_csv": str(res_csv),
            "emergencies_csv": str(em_csv),
            "assignments_csv": str(asg_csv),
            "sos_alerts_csv": str(sos_csv),
            "dataset_json": str(json_path),
            "supabase_seed_sql": str(SUPABASE_SEED_SQL_PATH),
        },
    }


def seed_synthetic_dataset_to_db(
    n_emergencies: int = 32,
    n_resources: int = 160,
    seed: int = 2026,
) -> dict:
    """
    Populate the active database (Supabase, PostgreSQL, or SQLite) with synthetic
    fleet units, emergencies, SOS alerts, and batched Hungarian dispatches.
    """
    db.init_db()
    fleet_rows = generate_synthetic_fleet(n_resources=n_resources, seed=seed)
    for r in fleet_rows:
        r["status"] = "AVAILABLE"
    em_rows = generate_synthetic_emergencies(n_emergencies=n_emergencies, seed=seed)

    created_res_ids = db.batch_add_resources(fleet_rows)
    created_em_ids = db.batch_create_emergencies(em_rows)

    prepared = []
    sos_items = []
    for idx, eid in enumerate(created_em_ids):
        em_copy = dict(em_rows[idx])
        em_copy["id"] = eid
        prepared.append({
            "emergency": em_copy,
            "required_resources": em_copy.get("required_resources_list"),
        })
        sos_items.append({
            "emergency_id": eid,
            "message": em_copy["llm_analysis"],
            "priority": em_copy["classification"],
            "status": "ACTIVE",
        })

    db.batch_create_sos_alerts(sos_items)
    alloc_res = allocate_concurrent_emergencies(prepared, persist=True)

    return {
        "backend": db.get_db_backend_info()["backend"],
        "resources_inserted": len(created_res_ids),
        "emergencies_inserted": len(created_em_ids),
        "sos_alerts_inserted": len(sos_items),
        "assignments_created": alloc_res.get("total_assignments", 0),
        "dispatched_emergencies": alloc_res.get("dispatched_emergencies", 0),
        "dispatch_total_ms": alloc_res.get("total_ms", 0.0),
    }


if __name__ == "__main__":
    out = export_synthetic_dataset(n_emergencies=128, n_resources=224, seed=2026)
    print("Synthetic Dataset Exported:")
    print(json.dumps({"summary": out["dataset"]["summary"], "files": out["files"]}, indent=2))
