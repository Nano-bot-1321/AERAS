import time
import numpy as np
from scipy.optimize import linear_sum_assignment

from backend.distance import calculate_distance_matrix
from backend.llm import detect_required_resources
from database.db import (
    get_available_resources,
    save_assignments,
    batch_save_assignments,
    update_emergency_status,
)

INVALID_ASSIGNMENT_COST = 1_000_000.0


def _normalize_type(t):
    if not t:
        return ""
    t_clean = str(t).strip().lower()
    if t_clean in ("fire engine", "fire truck"):
        return "fire truck"
    return t_clean


def _weather_speed_multiplier(weather_val) -> float:
    weather = str(weather_val or "Normal").lower()
    if "storm" in weather or "cyclone" in weather:
        return 0.6
    if "rain" in weather or "flood" in weather:
        return 0.75
    return 1.0


def allocate_resources(emergency, required_resources, available_resources=None, persist=True):
    """
    Allocates available emergency resources to a single emergency using vectorized
    cost computation and the Hungarian algorithm.
    """
    if not required_resources:
        return {
            "success": False,
            "message": "No resources required.",
            "assignments": []
        }

    if available_resources is None:
        available_resources = get_available_resources()

    if not available_resources:
        return {
            "success": False,
            "message": "No available resources in the fleet.",
            "assignments": []
        }

    normalized_req = [_normalize_type(r) for r in required_resources]
    req_set = set(normalized_req)

    selected_resources = []
    seen_ids = set()
    for r in available_resources:
        r_type = _normalize_type(r.get("resource_type") or r.get("type"))
        rid = r.get("id")
        marker = rid if rid is not None else id(r)
        if r_type in req_set and marker not in seen_ids:
            seen_ids.add(marker)
            selected_resources.append(r)

    if not selected_resources:
        return {
            "success": False,
            "message": "No matching available resources found for required types: " + ", ".join(required_resources),
            "assignments": []
        }

    n_req = len(required_resources)
    n_res = len(selected_resources)

    em_lat = float(emergency.get("latitude", 12.9250))
    em_lon = float(emergency.get("longitude", 80.1000))
    weather_mult = _weather_speed_multiplier(emergency.get("weather", "Normal"))

    res_lats = np.array([float(r.get("latitude", 12.9250)) for r in selected_resources], dtype=np.float64)
    res_lons = np.array([float(r.get("longitude", 80.1000)) for r in selected_resources], dtype=np.float64)
    res_speeds = np.array([max(float(r.get("speed", 40) or 40) * weather_mult, 1.0) for r in selected_resources], dtype=np.float64)
    res_types = [_normalize_type(r.get("resource_type") or r.get("type")) for r in selected_resources]

    distances_row = calculate_distance_matrix([em_lat], [em_lon], res_lats, res_lons)[0]
    eta_row = (distances_row / res_speeds) * 60.0
    valid_cost_row = (distances_row * 2.0) + eta_row

    cost_matrix = np.full((n_req, n_res), INVALID_ASSIGNMENT_COST, dtype=np.float64)
    for i, norm_req in enumerate(normalized_req):
        for j, norm_res in enumerate(res_types):
            if norm_req == norm_res:
                cost_matrix[i, j] = valid_cost_row[j]

    row_indices, col_indices = linear_sum_assignment(cost_matrix)

    assignments = []
    for row, col in zip(row_indices, col_indices):
        if cost_matrix[row, col] >= INVALID_ASSIGNMENT_COST:
            continue

        resource = selected_resources[col]
        dist = float(distances_row[col])
        eta = round(float(eta_row[col]), 1)

        assignments.append({
            "resource_id": resource["id"],
            "resource_name": resource.get("resource_name") or resource.get("name", f"Resource-{resource['id']}"),
            "resource_type": resource.get("resource_type") or resource.get("type", "Unknown"),
            "distance": round(dist, 2),
            "eta_minutes": eta,
            "cost": round(float(cost_matrix[row, col]), 2)
        })

    em_id = emergency.get("id")
    if persist and assignments and em_id:
        save_assignments(em_id, assignments)
        update_emergency_status(em_id, "DISPATCHED")

    return {
        "success": len(assignments) > 0,
        "message": (
            f"Successfully allocated {len(assignments)} resource(s)."
            if assignments
            else "No matching resources could be allocated."
        ),
        "assignments": assignments
    }


def allocate_concurrent_emergencies(
    emergencies_with_reqs: list[dict],
    available_resources: list[dict] = None,
    persist: bool = True,
    strategy: str = "partitioned_hungarian",
    priority_weight: float = 50.0,
) -> dict:
    """
    Globally optimal multi-emergency concurrent Hungarian optimizer designed to compute
    and persist assignments for 100+ concurrent emergencies well under 500 ms.

    Uses type-partitioned connected components + vectorized NumPy Haversine matrices +
    batched DB persistence in a single transaction.
    """
    t_total_start = time.perf_counter()

    if not emergencies_with_reqs:
        return {
            "success": False,
            "emergencies_processed": 0,
            "total_assignments": 0,
            "assignments_by_emergency": {},
            "compute_ms": 0.0,
            "db_fetch_ms": 0.0,
            "db_persist_ms": 0.0,
            "total_ms": 0.0,
            "within_500ms_target": True,
            "strategy": strategy,
        }

    t_fetch_start = time.perf_counter()
    if available_resources is None:
        available_resources = get_available_resources()
    db_fetch_ms = (time.perf_counter() - t_fetch_start) * 1000.0

    t_compute_start = time.perf_counter()

    # Build normalized slot demands
    emergencies = []
    req_lists = []
    for item in emergencies_with_reqs:
        if "emergency" in item:
            em = item["emergency"]
            reqs = item.get("required_resources")
        else:
            em = item
            reqs = item.get("required_resources")
        if not reqs:
            reqs = detect_required_resources(
                em.get("emergency_type", "Fire"),
                victim_count=em.get("victim_count", 1),
                severity=em.get("severity", 3),
            )
        emergencies.append(em)
        req_lists.append(reqs)

    assignments_by_idx = {i: [] for i in range(len(emergencies))}

    if available_resources:
        if strategy == "dense_hungarian":
            # Single global matrix across all slots & resources (kept for benchmark comparison)
            slot_meta = []
            for idx, (em, reqs) in enumerate(zip(emergencies, req_lists)):
                em_lat = float(em.get("latitude", 12.9250))
                em_lon = float(em.get("longitude", 80.1000))
                wmult = _weather_speed_multiplier(em.get("weather", "Normal"))
                prio = float(em.get("priority_score", 50) or 50)
                for req_t in reqs:
                    slot_meta.append((idx, _normalize_type(req_t), em_lat, em_lon, wmult, prio))

            if slot_meta:
                s_lats = np.array([s[2] for s in slot_meta], dtype=np.float64)
                s_lons = np.array([s[3] for s in slot_meta], dtype=np.float64)
                s_wmult = np.array([s[4] for s in slot_meta], dtype=np.float64)[:, None]
                s_prio = np.array([s[5] for s in slot_meta], dtype=np.float64)[:, None]
                s_types = np.array([s[1] for s in slot_meta])

                r_lats = np.array([float(r.get("latitude", 12.9250)) for r in available_resources], dtype=np.float64)
                r_lons = np.array([float(r.get("longitude", 80.1000)) for r in available_resources], dtype=np.float64)
                r_speeds = np.array([max(float(r.get("speed", 40) or 40), 1.0) for r in available_resources], dtype=np.float64)[None, :]
                r_types = np.array([_normalize_type(r.get("resource_type") or r.get("type")) for r in available_resources])

                dist_mat = calculate_distance_matrix(s_lats, s_lons, r_lats, r_lons)
                eta_mat = (dist_mat / np.maximum(r_speeds * s_wmult, 1.0)) * 60.0
                base_cost = (dist_mat * 2.0) + eta_mat
                solver_cost = base_cost - (s_prio / 100.0) * priority_weight

                compatible = s_types[:, None] == r_types[None, :]
                solver_cost = np.where(compatible, solver_cost, INVALID_ASSIGNMENT_COST)

                row_ind, col_ind = linear_sum_assignment(solver_cost)
                for r_idx, c_idx in zip(row_ind, col_ind):
                    if solver_cost[r_idx, c_idx] >= INVALID_ASSIGNMENT_COST * 0.5:
                        continue
                    em_idx = slot_meta[r_idx][0]
                    res = available_resources[c_idx]
                    assignments_by_idx[em_idx].append({
                        "resource_id": res["id"],
                        "resource_name": res.get("resource_name") or res.get("name", f"Resource-{res['id']}"),
                        "resource_type": res.get("resource_type") or res.get("type", "Unknown"),
                        "distance": round(float(dist_mat[r_idx, c_idx]), 2),
                        "eta_minutes": round(float(eta_mat[r_idx, c_idx]), 1),
                        "cost": round(float(base_cost[r_idx, c_idx]), 2),
                    })
        else:
            # Default tuned solver: Type-Partitioned Connected-Component Vectorized Hungarian
            res_by_type = {}
            for r in available_resources:
                rtype = _normalize_type(r.get("resource_type") or r.get("type"))
                res_by_type.setdefault(rtype, []).append(r)

            slots_by_type = {}
            for idx, (em, reqs) in enumerate(zip(emergencies, req_lists)):
                em_lat = float(em.get("latitude", 12.9250))
                em_lon = float(em.get("longitude", 80.1000))
                wmult = _weather_speed_multiplier(em.get("weather", "Normal"))
                prio = float(em.get("priority_score", 50) or 50)
                for req_t in reqs:
                    nt = _normalize_type(req_t)
                    if nt in res_by_type:
                        slots_by_type.setdefault(nt, []).append((idx, em_lat, em_lon, wmult, prio))

            for nt, slots in slots_by_type.items():
                bucket_res = res_by_type.get(nt)
                if not bucket_res:
                    continue

                s_lats = np.fromiter((s[1] for s in slots), dtype=np.float64, count=len(slots))
                s_lons = np.fromiter((s[2] for s in slots), dtype=np.float64, count=len(slots))
                s_wmult = np.fromiter((s[3] for s in slots), dtype=np.float64, count=len(slots))[:, None]
                s_prio = np.fromiter((s[4] for s in slots), dtype=np.float64, count=len(slots))[:, None]

                r_lats = np.fromiter((float(r.get("latitude", 12.9250)) for r in bucket_res), dtype=np.float64, count=len(bucket_res))
                r_lons = np.fromiter((float(r.get("longitude", 80.1000)) for r in bucket_res), dtype=np.float64, count=len(bucket_res))
                r_speeds = np.fromiter((max(float(r.get("speed", 40) or 40), 1.0) for r in bucket_res), dtype=np.float64, count=len(bucket_res))[None, :]

                dist_mat = calculate_distance_matrix(s_lats, s_lons, r_lats, r_lons)
                eta_mat = (dist_mat / np.maximum(r_speeds * s_wmult, 1.0)) * 60.0
                base_cost = (dist_mat * 2.0) + eta_mat
                solver_cost = base_cost - (s_prio / 100.0) * priority_weight

                row_ind, col_ind = linear_sum_assignment(solver_cost)
                for r_idx, c_idx in zip(row_ind, col_ind):
                    em_idx = slots[r_idx][0]
                    res = bucket_res[c_idx]
                    assignments_by_idx[em_idx].append({
                        "resource_id": res["id"],
                        "resource_name": res.get("resource_name") or res.get("name", f"Resource-{res['id']}"),
                        "resource_type": res.get("resource_type") or res.get("type", "Unknown"),
                        "distance": round(float(dist_mat[r_idx, c_idx]), 2),
                        "eta_minutes": round(float(eta_mat[r_idx, c_idx]), 1),
                        "cost": round(float(base_cost[r_idx, c_idx]), 2),
                    })

    compute_ms = (time.perf_counter() - t_compute_start) * 1000.0

    # Prepare flattened persistence batch
    flat_records = []
    dispatched_em_ids = []
    assignments_by_emergency = {}
    for idx, em in enumerate(emergencies):
        em_id = em.get("id")
        assigned = assignments_by_idx.get(idx, [])
        key = em_id if em_id is not None else idx
        assignments_by_emergency[key] = assigned
        if assigned and em_id is not None:
            dispatched_em_ids.append(em_id)
            for a in assigned:
                flat_records.append({
                    "emergency_id": em_id,
                    "resource_id": a["resource_id"],
                    "distance": a["distance"],
                    "assignment_cost": a["cost"],
                })

    db_persist_ms = 0.0
    if persist and flat_records:
        t_persist_start = time.perf_counter()
        batch_save_assignments(flat_records, emergency_ids=dispatched_em_ids)
        db_persist_ms = (time.perf_counter() - t_persist_start) * 1000.0

    total_ms = (time.perf_counter() - t_total_start) * 1000.0
    total_assigned_units = sum(len(v) for v in assignments_by_idx.values())

    return {
        "success": total_assigned_units > 0,
        "emergencies_processed": len(emergencies),
        "dispatched_emergencies": sum(1 for v in assignments_by_idx.values() if v),
        "total_assignments": total_assigned_units,
        "assignments_by_emergency": assignments_by_emergency,
        "compute_ms": round(compute_ms, 2),
        "db_fetch_ms": round(db_fetch_ms, 2),
        "db_persist_ms": round(db_persist_ms, 2),
        "total_ms": round(total_ms, 2),
        "within_500ms_target": total_ms <= 500.0,
        "strategy": strategy,
    }