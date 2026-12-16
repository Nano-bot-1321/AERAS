import os
import hashlib


def _hash_password(password: str) -> str:
    salt = "aeras_emergency_salt_2026"
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def _format_resource(row: dict) -> dict:
    d = dict(row)
    if d.get("resource_name"):
        d["name"] = d["resource_name"]
    elif d.get("name"):
        d["resource_name"] = d["name"]

    if d.get("resource_type"):
        d["type"] = d["resource_type"]
    elif d.get("type"):
        d["resource_type"] = d["type"]

    if d.get("resource_type") == "Fire Engine":
        d["resource_type"] = "Fire Truck"
    if d.get("type") == "Fire Engine":
        d["type"] = "Fire Truck"

    if not d.get("location"):
        d["location"] = "Base Station"

    return d


class SupabaseDataLayer:
    """
    Supabase / PostgREST data access layer implementing full AERAS CRUD,
    auth, and high-throughput batched dispatch persistence.
    """

    def __init__(self, url: str = None, key: str = None, client=None):
        if client is not None:
            self.client = client
            self.url = url or os.getenv("SUPABASE_URL", "custom://client")
        else:
            from supabase import create_client
            self.url = url or os.getenv("SUPABASE_URL", "")
            api_key = key or os.getenv("SUPABASE_KEY", "")
            if not self.url or not api_key:
                raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set for Supabase backend.")
            self.client = create_client(self.url, api_key)

    def init_db(self):
        """
        Verify Supabase schema availability. Tables are created via
        database/schema_postgres.sql inside the Supabase SQL Editor.
        """
        self.client.table("resources").select("id").limit(1).execute()
        return True

    def test_connection(self) -> dict:
        """Verify live Supabase PostgREST connectivity and required schema tables."""
        tables = ("emergencies", "resources", "assignments", "sos_alerts", "users")
        counts = {}
        missing = []
        for tbl in tables:
            try:
                res = self.client.table(tbl).select("id").limit(1).execute()
                counts[tbl] = len(res.data or [])
            except Exception as exc:
                missing.append(f"{tbl}: {exc}")
        return {
            "connected": len(missing) == 0,
            "url": self.url,
            "tables_checked": list(tables),
            "sample_counts": counts,
            "errors": missing,
        }

    def seed_resources(self):
        existing = self.client.table("resources").select("id").limit(1).execute()
        if existing.data:
            return

        defaults = [
            ("AMB-01", "Ambulance", "Tambaram", 12.9250, 80.1000, "AVAILABLE", 60, 2),
            ("AMB-02", "Ambulance", "Chromepet", 12.9516, 80.1462, "AVAILABLE", 60, 2),
            ("FIRE-01", "Fire Truck", "Tambaram", 12.9240, 80.1010, "AVAILABLE", 50, 10),
            ("DRONE-01", "Drone", "Pallavaram", 12.9675, 80.1491, "AVAILABLE", 80, 1),
            ("BOAT-01", "Rescue Boat", "Mudichur", 12.9100, 80.0800, "AVAILABLE", 25, 8),
            ("RESCUE-01", "Rescue Team", "Tambaram", 12.9250, 80.1000, "AVAILABLE", 40, 10),
            ("MED-01", "Medical Team", "Chromepet", 12.9516, 80.1462, "AVAILABLE", 40, 5),
            ("COMMAND-01", "Emergency Command Unit", "Tambaram", 12.9250, 80.1000, "AVAILABLE", 40, 5),
        ]
        rows = [
            {
                "resource_name": r[0],
                "name": r[0],
                "resource_type": r[1],
                "type": r[1],
                "location": r[2],
                "latitude": r[3],
                "longitude": r[4],
                "status": r[5],
                "speed": r[6],
                "capacity": r[7],
            }
            for r in defaults
        ]
        self.client.table("resources").insert(rows).execute()

    def create_emergency(self, data: dict):
        payload = {
            "emergency_type": data["emergency_type"],
            "location": data["location"],
            "latitude": data.get("latitude", 12.9250),
            "longitude": data.get("longitude", 80.1000),
            "victim_count": data.get("victim_count", 1),
            "severity": data.get("severity", 3),
            "medical_risk": data.get("medical_risk", 3),
            "urgency": data.get("urgency", 3),
            "vulnerability": data.get("vulnerability", 0),
            "waiting_time": data.get("waiting_time", 0),
            "description": data.get("description", ""),
            "priority_score": data.get("priority_score", 0),
            "classification": data.get("classification", "Medium"),
            "llm_analysis": data.get("llm_analysis", ""),
            "status": data.get("status", "PENDING"),
        }
        res = self.client.table("emergencies").insert(payload).execute()
        return res.data[0]["id"] if res.data else None

    def batch_create_emergencies(self, items: list[dict]) -> list[int]:
        if not items:
            return []
        rows = [
            {
                "emergency_type": d["emergency_type"],
                "location": d["location"],
                "latitude": d.get("latitude", 12.9250),
                "longitude": d.get("longitude", 80.1000),
                "victim_count": d.get("victim_count", 1),
                "severity": d.get("severity", 3),
                "medical_risk": d.get("medical_risk", 3),
                "urgency": d.get("urgency", 3),
                "vulnerability": d.get("vulnerability", 0),
                "waiting_time": d.get("waiting_time", 0),
                "description": d.get("description", ""),
                "priority_score": d.get("priority_score", 0),
                "classification": d.get("classification", "Medium"),
                "llm_analysis": d.get("llm_analysis", ""),
                "status": d.get("status", "PENDING"),
            }
            for d in items
        ]
        res = self.client.table("emergencies").insert(rows).execute()
        return [r["id"] for r in (res.data or [])]

    def get_emergency_by_id(self, emergency_id: int):
        res = self.client.table("emergencies").select("*").eq("id", emergency_id).limit(1).execute()
        return dict(res.data[0]) if res.data else None

    def update_emergency_status(self, emergency_id: int, status: str):
        self.client.table("emergencies").update({"status": status}).eq("id", emergency_id).execute()

    def create_sos_alert(self, emergency_id: int, message: str, priority: str):
        self.client.table("sos_alerts").insert({
            "emergency_id": emergency_id,
            "message": str(message),
            "priority": str(priority),
            "status": "ACTIVE",
        }).execute()

    def get_sos_alerts(self, status="ACTIVE", limit=50):
        q = self.client.table("sos_alerts").select("*")
        if status:
            q = q.eq("status", status)
        rows = q.order("created_at", desc=True).limit(limit).execute().data or []

        if rows:
            em_ids = list({r["emergency_id"] for r in rows if r.get("emergency_id") is not None})
            em_map = {}
            if em_ids:
                em_rows = self.client.table("emergencies").select("id, location, emergency_type").in_("id", em_ids).execute().data or []
                em_map = {e["id"]: e for e in em_rows}
            for r in rows:
                em = em_map.get(r.get("emergency_id"), {})
                r["location"] = em.get("location")
                r["emergency_type"] = em.get("emergency_type")
        return rows

    def update_sos_status(self, alert_id: int, status: str = "RESOLVED"):
        self.client.table("sos_alerts").update({"status": status}).eq("id", alert_id).execute()

    def get_emergencies(self, limit=100, status=None):
        q = self.client.table("emergencies").select("*")
        if status:
            q = q.eq("status", status)
        res = q.order("priority_score", desc=True).order("created_at", desc=True).limit(limit).execute()
        return [dict(r) for r in (res.data or [])]

    def get_resources(self):
        res = self.client.table("resources").select("*").order("resource_name").execute()
        return [_format_resource(r) for r in (res.data or [])]

    def get_available_resources(self):
        res = self.client.table("resources").select("*").eq("status", "AVAILABLE").order("resource_name").execute()
        return [_format_resource(r) for r in (res.data or [])]

    def update_resource_status(self, resource_id: int, status: str):
        self.client.table("resources").update({"status": status}).eq("id", resource_id).execute()

    def add_resource(self, name, resource_type, location, latitude, longitude, speed=40, capacity=5):
        res = self.client.table("resources").insert({
            "resource_name": name,
            "name": name,
            "resource_type": resource_type,
            "type": resource_type,
            "location": location,
            "latitude": latitude,
            "longitude": longitude,
            "status": "AVAILABLE",
            "speed": speed,
            "capacity": capacity,
        }).execute()
        return res.data[0]["id"] if res.data else None

    def batch_add_resources(self, items: list[dict]) -> list[int]:
        """Insert many fleet units in a single batched Supabase PostgREST request."""
        if not items:
            return []
        rows = [
            {
                "resource_name": r.get("resource_name") or r.get("name"),
                "name": r.get("name") or r.get("resource_name"),
                "resource_type": r.get("resource_type") or r.get("type"),
                "type": r.get("type") or r.get("resource_type"),
                "location": r.get("location", "Base Station"),
                "latitude": float(r.get("latitude", 12.9250)),
                "longitude": float(r.get("longitude", 80.1000)),
                "status": r.get("status", "AVAILABLE"),
                "speed": float(r.get("speed", 40)),
                "capacity": int(r.get("capacity", 5)),
            }
            for r in items
        ]
        res = self.client.table("resources").insert(rows).execute()
        return [row["id"] for row in (res.data or [])]

    def batch_create_sos_alerts(self, items: list[dict]):
        """Insert multiple SOS alerts in one Supabase PostgREST batch."""
        if not items:
            return
        rows = [
            {
                "emergency_id": a.get("emergency_id"),
                "message": str(a.get("message", "")),
                "priority": str(a.get("priority", "Medium")),
                "status": a.get("status", "ACTIVE"),
            }
            for a in items
        ]
        self.client.table("sos_alerts").insert(rows).execute()

    def save_assignments(self, emergency_id: int, assignments: list[dict]):
        records = []
        resource_ids = []
        for item in assignments:
            rid = item.get("resource_id") or item.get("id")
            resource_ids.append(rid)
            records.append({
                "emergency_id": emergency_id,
                "resource_id": rid,
                "distance": item.get("distance", 0.0),
                "assignment_cost": item.get("cost") if item.get("cost") is not None else item.get("assignment_cost", 0.0),
                "status": "ASSIGNED",
            })
        if records:
            self.client.table("assignments").insert(records).execute()
        if resource_ids:
            self.client.table("resources").update({"status": "DISPATCHED"}).in_("id", resource_ids).execute()

    def batch_save_assignments(self, assignment_records: list[dict], emergency_ids: list[int]):
        """Persist up to 100+ concurrent emergency assignments in 3 batched PostgREST calls."""
        if not assignment_records:
            return
        rows = [
            {
                "emergency_id": r["emergency_id"],
                "resource_id": r["resource_id"],
                "distance": r.get("distance", 0.0),
                "assignment_cost": r.get("assignment_cost", r.get("cost", 0.0)),
                "status": "ASSIGNED",
            }
            for r in assignment_records
        ]
        resource_ids = list({r["resource_id"] for r in assignment_records if r.get("resource_id") is not None})

        self.client.table("assignments").insert(rows).execute()
        if resource_ids:
            self.client.table("resources").update({"status": "DISPATCHED"}).in_("id", resource_ids).execute()
        if emergency_ids:
            self.client.table("emergencies").update({"status": "DISPATCHED"}).in_("id", list(set(emergency_ids))).execute()

    def get_assignments(self, emergency_id=None):
        q = self.client.table("assignments").select("*")
        if emergency_id is not None:
            q = q.eq("emergency_id", emergency_id)
        rows = q.order("created_at", desc=True).execute().data or []
        if not rows:
            return []

        res_map = {r["id"]: _format_resource(r) for r in self.get_resources()}
        em_rows = self.client.table("emergencies").select("id, location, emergency_type, classification").execute().data or []
        em_map = {e["id"]: e for e in em_rows}

        enriched = []
        for a in rows:
            d = dict(a)
            res = res_map.get(a.get("resource_id"), {})
            em = em_map.get(a.get("emergency_id"), {})
            d["resource_name"] = res.get("resource_name", "")
            d["name"] = res.get("name", "")
            d["resource_type"] = res.get("resource_type", "")
            d["type"] = res.get("type", "")
            d["resource_location"] = res.get("location", "")
            d["emergency_location"] = em.get("location", "")
            d["emergency_type"] = em.get("emergency_type", "")
            d["classification"] = em.get("classification", "")
            enriched.append(_format_resource(d))
        return enriched

    def reset_or_release_emergency(self, emergency_id: int):
        rows = self.client.table("assignments").select("resource_id").eq("emergency_id", emergency_id).execute().data or []
        resource_ids = [r["resource_id"] for r in rows if r.get("resource_id") is not None]
        if resource_ids:
            self.client.table("resources").update({"status": "AVAILABLE"}).in_("id", resource_ids).execute()
        self.client.table("assignments").update({"status": "COMPLETED"}).eq("emergency_id", emergency_id).execute()
        self.client.table("emergencies").update({"status": "RESOLVED"}).eq("id", emergency_id).execute()
        self.client.table("sos_alerts").update({"status": "RESOLVED"}).eq("emergency_id", emergency_id).execute()

    def reset_all_resources(self):
        res = self.client.table("resources").select("id").execute().data or []
        ids = [r["id"] for r in res]
        if ids:
            self.client.table("resources").update({"status": "AVAILABLE"}).in_("id", ids).execute()

    def get_dashboard_stats(self):
        ems = self.client.table("emergencies").select("classification, status").in_("status", ["PENDING", "DISPATCHED"]).execute().data or []
        avail = self.client.table("resources").select("id").eq("status", "AVAILABLE").execute().data or []
        sos_rows = self.client.table("sos_alerts").select("id").eq("status", "ACTIVE").execute().data or []
        return {
            "total": len(ems),
            "critical": sum(1 for e in ems if e.get("classification") == "Critical"),
            "available": len(avail),
            "sos": len(sos_rows),
        }

    def create_user(self, username: str, password: str, role: str = "user", full_name: str = ""):
        uname = username.strip().lower()
        if self.get_user_by_username(uname):
            return None
        pwd_hash = _hash_password(password)
        res = self.client.table("users").insert({
            "username": uname,
            "password_hash": pwd_hash,
            "role": role.strip().lower(),
            "full_name": full_name.strip(),
        }).execute()
        return res.data[0]["id"] if res.data else None

    def authenticate_user(self, username: str, password: str):
        uname = username.strip().lower()
        pwd_hash = _hash_password(password)
        res = (
            self.client.table("users")
            .select("id, username, role, full_name, created_at")
            .eq("username", uname)
            .eq("password_hash", pwd_hash)
            .limit(1)
            .execute()
        )
        return dict(res.data[0]) if res.data else None

    def get_user_by_username(self, username: str):
        res = (
            self.client.table("users")
            .select("id, username, role, full_name, created_at")
            .eq("username", username.strip().lower())
            .limit(1)
            .execute()
        )
        return dict(res.data[0]) if res.data else None

    def get_all_users(self):
        res = self.client.table("users").select("id, username, role, full_name, created_at").order("id").execute()
        return [dict(r) for r in (res.data or [])]

    def update_user_credentials(
        self,
        current_username: str,
        current_password: str,
        new_username: str = None,
        new_password: str = None,
        full_name: str = None,
        expected_role: str = None,
    ):
        """Verify current credentials and update username, password, and/or full name."""
        user = self.authenticate_user(current_username, current_password)
        if not user:
            return False, "Current username or password is incorrect.", None
        if expected_role and user.get("role") != expected_role.strip().lower():
            return False, f"Account '{user['username']}' belongs to role '{user.get('role')}', not '{expected_role}'.", None

        updates = {}
        cur_uname = user["username"]
        target_uname = (new_username or "").strip().lower()
        if target_uname and target_uname != cur_uname:
            if self.get_user_by_username(target_uname):
                return False, f"Username '{target_uname}' is already taken.", None
            updates["username"] = target_uname

        if new_password:
            updates["password_hash"] = _hash_password(new_password)

        if full_name is not None and full_name.strip():
            updates["full_name"] = full_name.strip()

        if not updates:
            return False, "Provide a new username, password, or full name to update.", None

        self.client.table("users").update(updates).eq("id", user["id"]).execute()
        updated = self.get_user_by_username(updates.get("username", cur_uname))
        return True, "Credentials updated successfully.", updated

    def seed_users(self):
        existing = self.client.table("users").select("id").limit(1).execute().data
        if not existing:
            public_deployment = os.getenv("AERAS_PUBLIC_DEPLOYMENT", "").lower() == "true"
            admin_password = os.getenv("AERAS_ADMIN_PASSWORD", "")
            if public_deployment and not admin_password:
                raise ValueError("AERAS_ADMIN_PASSWORD must be configured for a public deployment.")
            self.create_user(
                "admin",
                admin_password or "admin123",
                role="admin",
                full_name="Command Dispatcher (Admin)"
            )
            if not public_deployment:
                self.create_user("user", "user123", role="user", full_name="Citizen / Field Responder")
