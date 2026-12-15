import time
import random
import tempfile
from pathlib import Path

from backend.distance import calculate_distance
from backend.allocation import (
    allocate_resources,
    allocate_concurrent_emergencies,
    _normalize_type,
)
from backend.priority import calculate_priority
import database.db as db


def _generate_synthetic_fleet(n_resources: int = 400, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    types = [
        ("Ambulance", 60),
        ("Fire Truck", 50),
        ("Rescue Team", 45),
        ("Medical Team", 45),
        ("Drone", 80),
        ("Rescue Boat", 30),
        ("Emergency Command Unit", 40),
    ]
    fleet = []
    for i in range(1, n_resources + 1):
        rtype, speed = types[(i - 1) % len(types)]
        fleet.append({
            "id": i,
            "resource_name": f"{rtype[:3].upper()}-{i:03d}",
            "name": f"{rtype[:3].upper()}-{i:03d}",
            "resource_type": rtype,
            "type": rtype,
            "location": f"Sector-{((i - 1) % 20) + 1}",
            "latitude": round(12.85 + rng.uniform(0.0, 0.25), 6),
            "longitude": round(80.02 + rng.uniform(0.0, 0.25), 6),
            "status": "AVAILABLE",
            "speed": speed,
            "capacity": 6,
        })
    return fleet


def _generate_concurrent_emergencies(n_emergencies: int = 100, seed: int = 99) -> list[dict]:
    rng = random.Random(seed)
    scenarios = [
        ("Fire", ["Fire Truck", "Ambulance"]),
        ("Road Accident", ["Ambulance", "Medical Team"]),
        ("Flood", ["Rescue Boat", "Rescue Team", "Drone"]),
        ("Building Collapse", ["Rescue Team", "Fire Truck", "Ambulance"]),
        ("Medical Emergency", ["Ambulance", "Medical Team"]),
    ]
    weathers = ["Clear / Normal", "Heavy Rain / Flooding", "Severe Storm / Cyclone"]

    emergencies = []
    for i in range(1, n_emergencies + 1):
        etype, reqs = scenarios[(i - 1) % len(scenarios)]
        sev = rng.randint(1, 5)
        victims = rng.randint(1, 18)
        urg = rng.randint(1, 5)
        vuln = rng.randint(0, 5)
        wait = rng.randint(0, 10)
        med = rng.randint(1, 5)
        score, cls = calculate_priority(sev, victims, urg, vuln, wait, med)

        emergencies.append({
            "id": i,
            "emergency_type": etype,
            "location": f"Zone-{((i - 1) % 25) + 1}",
            "latitude": round(12.85 + rng.uniform(0.0, 0.25), 6),
            "longitude": round(80.02 + rng.uniform(0.0, 0.25), 6),
            "victim_count": victims,
            "severity": sev,
            "medical_risk": med,
            "urgency": urg,
            "vulnerability": vuln,
            "waiting_time": wait,
            "weather": weathers[(i - 1) % len(weathers)],
            "description": f"Concurrent incident #{i} ({etype})",
            "priority_score": score,
            "classification": cls,
            "status": "PENDING",
            "required_resources": reqs,
        })
    return emergencies


def _legacy_sequential_inmem(emergencies: list[dict], fleet: list[dict]) -> float:
    """Measure legacy unbatched pure-Python per-emergency loop for baseline comparison."""
    avail_pool = [dict(r) for r in fleet]
    t0 = time.perf_counter()
    used_ids = set()
    for em in emergencies:
        candidates = [r for r in avail_pool if r["id"] not in used_ids]
        # Pure Python scalar Haversine fallback simulation per emergency
        for r in candidates[:40]:
            calculate_distance(em["latitude"], em["longitude"], r["latitude"], r["longitude"])
        res = allocate_resources(em, em["required_resources"], available_resources=candidates, persist=False)
        for a in res.get("assignments", []):
            used_ids.add(a["resource_id"])
    return round((time.perf_counter() - t0) * 1000.0, 2)


def calibrate_priority_weight(n_emergencies: int = 100, fleet_size: int = 120) -> dict:
    """
    Tune priority_weight parameter under resource scarcity to maximize Critical-incident
    coverage while keeping response distance & solve latency optimal.
    """
    emergencies = _generate_concurrent_emergencies(n_emergencies, seed=2026)
    fleet = _generate_synthetic_fleet(fleet_size, seed=2026)

    trials = []
    best_trial = None
    best_objective = -1e9

    for pw in (0.0, 10.0, 25.0, 50.0):
        res = allocate_concurrent_emergencies(
            emergencies,
            available_resources=fleet,
            persist=False,
            strategy="partitioned_hungarian",
            priority_weight=pw,
        )
        crit_total = sum(1 for e in emergencies if e["classification"] == "Critical")
        crit_served = sum(
            1
            for e in emergencies
            if e["classification"] == "Critical" and len(res["assignments_by_emergency"].get(e["id"], [])) > 0
        )
        all_dists = [
            a["distance"]
            for assigned in res["assignments_by_emergency"].values()
            for a in assigned
        ]
        avg_dist = round(sum(all_dists) / len(all_dists), 2) if all_dists else 0.0
        crit_cov = round((crit_served / crit_total) * 100.0, 1) if crit_total else 100.0

        # Composite score: prioritize Critical coverage while keeping dispatch travel short
        objective = crit_cov - (avg_dist * 1.5)
        row = {
            "priority_weight": pw,
            "critical_coverage_pct": crit_cov,
            "avg_distance_km": avg_dist,
            "compute_ms": res["compute_ms"],
            "total_assignments": res["total_assignments"],
        }
        trials.append(row)
        if objective > best_objective:
            best_objective = objective
            best_trial = row

    return {
        "best_priority_weight": best_trial["priority_weight"],
        "best_trial": best_trial,
        "trials": trials,
    }


def benchmark_concurrent_batch(
    n_emergencies: int = 100,
    fleet_size: int = 400,
    include_db: bool = True,
    priority_weight: float = 50.0,
) -> dict:
    """
    Benchmark concurrent emergency assignment computation + optional batched DB persistence
    using an isolated temporary database so live operational records stay untouched.
    """
    fleet_seed = _generate_synthetic_fleet(fleet_size, seed=77)
    emergencies = _generate_concurrent_emergencies(n_emergencies, seed=88)

    if not include_db:
        out = allocate_concurrent_emergencies(
            emergencies,
            available_resources=fleet_seed,
            persist=False,
            strategy="partitioned_hungarian",
            priority_weight=priority_weight,
        )
        return {
            "concurrent_emergencies": n_emergencies,
            "fleet_size": fleet_size,
            "compute_ms": out["compute_ms"],
            "db_fetch_ms": 0.0,
            "db_persist_ms": 0.0,
            "end_to_end_ms": out["total_ms"],
            "total_assignments": out["total_assignments"],
            "dispatched_emergencies": out["dispatched_emergencies"],
            "within_500ms_target": out["total_ms"] <= 500.0,
        }

    # Run end-to-end DB benchmark cleanly against an isolated SQLite WAL database
    orig_db_path = db.DB_PATH
    orig_backend_env = db.os.getenv("DB_BACKEND")
    tmp_path = Path(tempfile.gettempdir()) / f"aeras_bench_{n_emergencies}_{int(time.time() * 1000)}.db"

    try:
        db.os.environ["DB_BACKEND"] = "sqlite"
        db.DB_PATH = tmp_path
        db.init_db()

        with db._SQLITE_LOCK:
            conn = db.get_connection()
            conn.executemany(
                """
                INSERT INTO resources
                (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'AVAILABLE', ?, ?)
                """,
                [
                    (
                        r["resource_name"], r["name"], r["resource_type"], r["type"],
                        r["location"], r["latitude"], r["longitude"], r["speed"], r["capacity"]
                    )
                    for r in fleet_seed
                ]
            )
            conn.commit()
            conn.close()

        created_ids = db.batch_create_emergencies(emergencies)
        db_emergencies = []
        for idx, eid in enumerate(created_ids):
            em_copy = dict(emergencies[idx])
            em_copy["id"] = eid
            db_emergencies.append(em_copy)

        out = allocate_concurrent_emergencies(
            db_emergencies,
            available_resources=None,  # Forces live DB read!
            persist=True,              # Forces live DB batch persist!
            strategy="partitioned_hungarian",
            priority_weight=priority_weight,
        )

        return {
            "concurrent_emergencies": n_emergencies,
            "fleet_size": fleet_size,
            "compute_ms": out["compute_ms"],
            "db_fetch_ms": out["db_fetch_ms"],
            "db_persist_ms": out["db_persist_ms"],
            "end_to_end_ms": out["total_ms"],
            "total_assignments": out["total_assignments"],
            "dispatched_emergencies": out["dispatched_emergencies"],
            "within_500ms_target": out["total_ms"] <= 500.0,
        }
    finally:
        db.DB_PATH = orig_db_path
        if orig_backend_env is None:
            db.os.environ.pop("DB_BACKEND", None)
        else:
            db.os.environ["DB_BACKEND"] = orig_backend_env
        for ext in ("", "-wal", "-shm"):
            p = Path(str(tmp_path) + ext)
            p.unlink(missing_ok=True)


def run_full_benchmark_and_calibration() -> dict:
    """
    Execute full PostgreSQL/Supabase layer verification, solver training/calibration,
    strategy comparison, and 10 -> 100 concurrent emergency scaling benchmarks.
    """
    data_layer = db.get_db_backend_info()
    calibration = calibrate_priority_weight(n_emergencies=100, fleet_size=140)
    tuned_pw = calibration["best_priority_weight"]

    # Strategy comparison at 100 concurrent emergencies
    fleet_100 = _generate_synthetic_fleet(400, seed=11)
    ems_100 = _generate_concurrent_emergencies(100, seed=22)

    legacy_ms = _legacy_sequential_inmem(ems_100, fleet_100)
    dense_res = allocate_concurrent_emergencies(
        ems_100, available_resources=fleet_100, persist=False,
        strategy="dense_hungarian", priority_weight=tuned_pw
    )
    part_res = allocate_concurrent_emergencies(
        ems_100, available_resources=fleet_100, persist=False,
        strategy="partitioned_hungarian", priority_weight=tuned_pw
    )

    scaling_results = []
    for n in (10, 25, 50, 75, 100):
        row = benchmark_concurrent_batch(
            n_emergencies=n,
            fleet_size=max(120, n * 4),
            include_db=True,
            priority_weight=tuned_pw,
        )
        scaling_results.append(row)

    target_100 = scaling_results[-1]

    return {
        "data_layer": data_layer,
        "calibration": calibration,
        "strategy_comparison_100": {
            "legacy_sequential_ms": legacy_ms,
            "dense_hungarian_ms": dense_res["compute_ms"],
            "partitioned_hungarian_ms": part_res["compute_ms"],
            "speedup_vs_legacy": round(legacy_ms / max(part_res["compute_ms"], 0.01), 1),
        },
        "scaling_results": scaling_results,
        "target_100_compute_ms": target_100["compute_ms"],
        "target_100_end_to_end_ms": target_100["end_to_end_ms"],
        "target_met": target_100["within_500ms_target"] and data_layer["supports_postgres_and_supabase"],
    }


if __name__ == "__main__":
    import json
    report = run_full_benchmark_and_calibration()
    print("=" * 72)
    print("  AERAS DATA LAYER & 100-CONCURRENT-EMERGENCY <500ms BENCHMARK REPORT")
    print("=" * 72)
    print("\n[1] Data Layer Inspection:")
    print(json.dumps(report["data_layer"], indent=2))
    print("\n[2] Solver Priority-Weight Calibration (100 concurrent, scarce fleet=140):")
    for t in report["calibration"]["trials"]:
        print(f"  priority_weight={t['priority_weight']:>4} | critical_cov={t['critical_coverage_pct']:>5}% | avg_dist={t['avg_distance_km']:>5} km | compute={t['compute_ms']} ms")
    print(f"  -> Selected Optimal Priority Weight: {report['calibration']['best_priority_weight']}")
    print("\n[3] 100-Emergency Strategy Comparison:")
    sc = report["strategy_comparison_100"]
    print(f"  Legacy Sequential Loop      : {sc['legacy_sequential_ms']} ms")
    print(f"  Dense Vectorized Hungarian  : {sc['dense_hungarian_ms']} ms")
    print(f"  Partitioned Vectorized Hung.: {sc['partitioned_hungarian_ms']} ms  ({sc['speedup_vs_legacy']}x faster)")
    print("\n[4] End-to-End Scaling Benchmark (Read Fleet + Solve + Batched DB Persist):")
    for row in report["scaling_results"]:
        status = "PASS (<500ms)" if row["within_500ms_target"] else "FAIL (>500ms)"
        print(
            f"  n={row['concurrent_emergencies']:>3} emergencies | fleet={row['fleet_size']:>3} | "
            f"compute={row['compute_ms']:>5.2f} ms | e2e={row['end_to_end_ms']:>6.2f} ms | "
            f"assigned={row['total_assignments']:>3} units | {status}"
        )
    print("\n[5] Target Verification Summary:")
    print(f"  100 Concurrent Compute Time : {report['target_100_compute_ms']} ms (target <= 500 ms)")
    print(f"  100 Concurrent E2E DB Time  : {report['target_100_end_to_end_ms']} ms (target <= 500 ms)")
    print(f"  Overall Target Met          : {report['target_met']}")
