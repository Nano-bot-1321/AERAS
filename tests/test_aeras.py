import os
import sys
import unittest
import uuid
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from database.db import (
    init_db,
    seed_resources,
    reset_db_backend_cache,
    get_resources,
    get_available_resources,
    create_emergency,
    get_emergencies,
    get_emergency_by_id,
    create_sos_alert,
    get_sos_alerts,
    get_assignments,
    reset_or_release_emergency,
    reset_all_resources,
    get_dashboard_stats
)
from backend.priority import calculate_priority
from backend.distance import calculate_distance
from backend.llm import analyze_emergency, detect_required_resources
from backend.allocation import allocate_resources


class TestAERASSystem(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._orig_db_backend = os.getenv("DB_BACKEND")
        # Isolate general unit tests from overwriting live cloud Supabase records
        os.environ["DB_BACKEND"] = "sqlite"
        reset_db_backend_cache()
        init_db()
        seed_resources()

    @classmethod
    def tearDownClass(cls):
        if cls._orig_db_backend is None:
            os.environ.pop("DB_BACKEND", None)
        else:
            os.environ["DB_BACKEND"] = cls._orig_db_backend
        reset_db_backend_cache()

    def setUp(self):
        reset_all_resources()

    def tearDown(self):
        reset_all_resources()


    def test_01_priority_calculation(self):
        """Test emergency priority score and classifications."""
        score_low, cls_low = calculate_priority(severity=1, victim_count=0, urgency=1, vulnerability=0, medical_risk=1)
        self.assertLess(score_low, 40)
        self.assertEqual(cls_low, "Low")

        score_crit, cls_crit = calculate_priority(severity=5, victim_count=20, urgency=5, vulnerability=5, medical_risk=5, waiting_time=10)
        self.assertEqual(score_crit, 100)
        self.assertEqual(cls_crit, "Critical")

    def test_02_distance_calculation(self):
        """Test Haversine distance formula."""
        # Distance between Tambaram (12.9250, 80.1000) and Chromepet (12.9516, 80.1462)
        dist = calculate_distance(12.9250, 80.1000, 12.9516, 80.1462)
        self.assertGreater(dist, 5.0)
        self.assertLess(dist, 6.5)

    def test_03_llm_resource_detection(self):
        """Test mock resource detection and LLM fallback analysis."""
        req = detect_required_resources("Fire", victim_count=1, severity=3)
        self.assertIn("Fire Truck", req)
        self.assertIn("Ambulance", req)

        analysis = analyze_emergency("Fire", "Fire in commercial complex", victim_count=4, severity=4)
        self.assertIn("summary", analysis)
        self.assertIn("required_resources", analysis)
        self.assertIn("safety_recommendations", analysis)
        self.assertTrue(len(analysis["safety_recommendations"]) > 0)

    def test_04_hungarian_allocation(self):
        """Test Hungarian linear sum assignment algorithm for resource dispatch."""
        emergency = {
            "latitude": 12.9250,
            "longitude": 80.1000
        }
        res = allocate_resources(emergency, ["Fire Truck", "Ambulance"])
        self.assertTrue(res["success"])
        self.assertGreaterEqual(len(res["assignments"]), 1)
        for assignment in res["assignments"]:
            self.assertIn("resource_id", assignment)
            self.assertIn("distance", assignment)
            self.assertIn("cost", assignment)

    def test_05_database_crud(self):
        """Test full database lifecycle: create incident, assign, and resolve."""
        em_data = {
            "emergency_type": "Road Accident",
            "location": "Chromepet Flyover",
            "latitude": 12.9516,
            "longitude": 80.1462,
            "victim_count": 2,
            "severity": 4,
            "medical_risk": 4,
            "urgency": 4,
            "vulnerability": 1,
            "waiting_time": 2,
            "description": "Two vehicles collided",
            "priority_score": 75,
            "classification": "High",
            "llm_analysis": "Road accident test",
            "status": "PENDING"
        }
        em_id = create_emergency(em_data)
        self.assertIsNotNone(em_id)

        em = get_emergency_by_id(em_id)
        self.assertEqual(em["emergency_type"], "Road Accident")

        # Create SOS Alert
        create_sos_alert(em_id, "SOS: Road accident reported", "High")
        alerts = get_sos_alerts(status="ACTIVE")
        self.assertTrue(any(a["emergency_id"] == em_id for a in alerts))

        # Allocate resources
        em_data["id"] = em_id
        alloc = allocate_resources(em_data, ["Ambulance", "Medical Team"])
        self.assertTrue(alloc["success"])

        # Check assignments in db
        assignments = get_assignments(em_id)
        self.assertGreaterEqual(len(assignments), 1)

        # Resolve emergency
        reset_or_release_emergency(em_id)
        resolved_em = get_emergency_by_id(em_id)
        self.assertEqual(resolved_em["status"], "RESOLVED")

        from database.db import get_connection
        conn = get_connection()
        conn.execute("DELETE FROM assignments WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM sos_alerts WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM emergencies WHERE id = ?", (em_id,))
        conn.commit()
        conn.close()

    def test_06_fastapi_endpoints(self):
        """Test FastAPI endpoints for status, emergencies, and allocation."""
        from fastapi.testclient import TestClient
        from backend.main import app
        from database.db import get_connection

        client = TestClient(app)
        res_home = client.get("/")
        self.assertEqual(res_home.status_code, 200)
        self.assertEqual(res_home.json()["status"], "Online")

        res_stats = client.get("/stats")
        self.assertEqual(res_stats.status_code, 200)
        self.assertIn("available", res_stats.json())

        res_em = client.post("/emergencies", json={
            "emergency_type": "Fire",
            "location": "Tambaram",
            "latitude": 12.9250,
            "longitude": 80.1000,
            "victim_count": 2,
            "severity": 4,
            "medical_risk": 3,
            "urgency": 4,
            "vulnerability": 1,
            "waiting_time": 0,
            "description": "Integration test emergency"
        })
        self.assertEqual(res_em.status_code, 200)
        data = res_em.json()
        self.assertIn("emergency_id", data)
        self.assertIn("priority_score", data)
        self.assertIn("allocation", data)
        em_id = data["emergency_id"]
        reset_or_release_emergency(em_id)
        conn = get_connection()
        conn.execute("DELETE FROM assignments WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM sos_alerts WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM emergencies WHERE id = ?", (em_id,))
        conn.commit()
        conn.close()

    def test_07_auth_and_assistant(self):
        """Test Admin/User login, JWT authentication, and AI Assistant chat."""
        from fastapi.testclient import TestClient
        from backend.main import app

        client = TestClient(app)

        # 1. Admin Login
        res_admin = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
        self.assertEqual(res_admin.status_code, 200)
        self.assertEqual(res_admin.json()["user"]["role"], "admin")
        admin_token = res_admin.json()["access_token"]

        # 2. User Login
        res_user = client.post("/auth/login", json={"username": "user", "password": "user123"})
        self.assertEqual(res_user.status_code, 200)
        self.assertEqual(res_user.json()["user"]["role"], "user")

        # 3. Invalid credentials
        res_bad = client.post("/auth/login", json={"username": "admin", "password": "wrongpassword"})
        self.assertEqual(res_bad.status_code, 401)

        # 4. Auth Me check
        res_me = client.get("/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(res_me.status_code, 200)
        self.assertEqual(res_me.json()["username"], "admin")

        signup_name = f"role-test-{uuid.uuid4().hex}"
        res_register = client.post("/auth/register", json={
            "username": signup_name,
            "password": "test-password",
            "role": "admin",
            "full_name": "Role Test"
        })
        self.assertEqual(res_register.status_code, 200)
        self.assertEqual(res_register.json()["user"]["role"], "user")

        # 4b. Role-guarded credential change for the registered user
        wrong_role_chg = client.post("/auth/change-credentials", json={
            "current_username": signup_name,
            "current_password": "test-password",
            "new_password": "new-password-123",
            "expected_role": "admin",
        })
        self.assertEqual(wrong_role_chg.status_code, 400)

        new_uname = f"updated-{uuid.uuid4().hex[:8]}"
        ok_chg = client.post("/auth/change-credentials", json={
            "current_username": signup_name,
            "current_password": "test-password",
            "new_username": new_uname,
            "new_password": "new-password-123",
            "expected_role": "user",
        })
        self.assertEqual(ok_chg.status_code, 200)
        self.assertEqual(ok_chg.json()["user"]["username"], new_uname)
        self.assertEqual(client.post("/auth/login", json={"username": new_uname, "password": "new-password-123"}).status_code, 200)
        self.assertEqual(client.post("/auth/login", json={"username": new_uname, "password": "test-password"}).status_code, 401)

        # 5. AI Emergency Assistant Chat
        res_chat = client.post("/assistant/chat", json={"message": "how to stop severe bleeding?"})
        self.assertEqual(res_chat.status_code, 200)
        chat_data = res_chat.json()
        self.assertIn("reply", chat_data)
        self.assertIn("safety_tips", chat_data)
        self.assertTrue(len(chat_data["safety_tips"]) > 0)

    def test_08_global_location_detection(self):
        """Test global geocoding, reverse geocoding, NLP extraction, and coordinate-free incident dispatch."""
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.location import (
            geocode_location,
            search_locations,
            reverse_geocode,
            detect_current_location,
            extract_location_from_text
        )
        from database.db import get_connection

        # 1. Direct module geocoding across distant cities
        cbe = geocode_location("Coimbatore")
        self.assertIsNotNone(cbe)
        self.assertTrue(10.5 <= cbe["latitude"] <= 11.5)
        self.assertTrue(76.4 <= cbe["longitude"] <= 77.5)

        tok = geocode_location("Tokyo")
        self.assertIsNotNone(tok)
        self.assertTrue(35.0 <= tok["latitude"] <= 36.2)

        matches = search_locations("Madurai", limit=3)
        self.assertGreaterEqual(len(matches), 1)

        rev = reverse_geocode(12.9250, 80.1000)
        self.assertIn("address", rev)
        self.assertIn("short_name", rev)

        extracted = extract_location_from_text("Major fire near Marina Beach, Chennai with victims trapped")
        self.assertIsNotNone(extracted)
        self.assertTrue(12.8 <= extracted["latitude"] <= 13.3)

        curr = detect_current_location()
        self.assertIn("latitude", curr)
        self.assertIn("longitude", curr)

        # 2. FastAPI Location Endpoints
        client = TestClient(app)
        self.assertEqual(client.get("/locations/search?q=Coimbatore").status_code, 200)
        self.assertEqual(client.get("/locations/geocode?q=Bengaluru").status_code, 200)
        self.assertEqual(client.get("/locations/reverse?lat=12.925&lon=80.100").status_code, 200)
        self.assertEqual(client.get("/locations/detect").status_code, 200)

        # 3. AI Assistant detects location inside chat prompt
        chat_loc_res = client.post("/assistant/chat", json={"message": "Fire near Bengaluru main road"})
        self.assertEqual(chat_loc_res.status_code, 200)
        chat_loc_data = chat_loc_res.json()
        self.assertIsNotNone(chat_loc_data.get("detected_location"))
        self.assertTrue(12.5 <= chat_loc_data["detected_location"]["latitude"] <= 13.5)

        # 4. POST /emergencies WITHOUT latitude/longitude triggers auto-detection & regional unit provisioning
        res_remote = client.post("/emergencies", json={
            "emergency_type": "Fire",
            "location": "Madurai",
            "victim_count": 3,
            "severity": 4,
            "description": "Integration test fire in Madurai",
            "auto_provision_region": True
        })
        self.assertEqual(res_remote.status_code, 200)
        remote_data = res_remote.json()
        self.assertTrue(9.5 <= remote_data["detected_location"]["latitude"] <= 10.5)
        self.assertTrue(remote_data["allocation"]["success"])
        self.assertGreaterEqual(len(remote_data["allocation"]["assignments"]), 1)

        # Clean up test remote emergency and test Madurai regional resources so seeded DB stays tidy
        em_id = remote_data["emergency_id"]
        reset_or_release_emergency(em_id)
        conn = get_connection()
        conn.execute("DELETE FROM assignments WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM sos_alerts WHERE emergency_id = ?", (em_id,))
        conn.execute("DELETE FROM emergencies WHERE id = ?", (em_id,))
        conn.execute("DELETE FROM resources WHERE resource_name LIKE '%-MAD-01'")
        conn.commit()
        conn.close()

    def test_09_postgres_and_supabase_datalayer(self):
        """Test PostgreSQL SQLAlchemy/schema DDL layer and Supabase PostgREST data layer."""
        import os
        from pathlib import Path
        from types import SimpleNamespace
        from sqlalchemy import create_engine
        import database.db as db

        # 1. Verify driver, SDK, and PostgreSQL/Supabase DDL file readiness
        info = db.get_db_backend_info()
        self.assertTrue(info["postgres_driver_installed"])
        self.assertTrue(info["sqlalchemy_installed"])
        self.assertTrue(info["supabase_sdk_installed"])
        self.assertTrue(info["postgres_schema_exists"])
        self.assertTrue(info["supports_postgres_and_supabase"])

        ddl = Path(info["postgres_schema_path"]).read_text(encoding="utf-8")
        for table in ("emergencies", "resources", "assignments", "sos_alerts", "users"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", ddl)
        self.assertIn("idx_emergencies_status_priority", ddl)
        self.assertIn("idx_resources_status_type", ddl)

        # Verify PostgreSQL connection URI normalization & pooled engine construction
        self.assertEqual(db._normalize_pg_url("postgres://u:p@db.host:5432/postgres"), "postgresql://u:p@db.host:5432/postgres")
        pg_engine = create_engine("postgresql+psycopg2://user:pass@127.0.0.1:5432/aeras", pool_size=10, max_overflow=20)
        self.assertEqual(pg_engine.dialect.name, "postgresql")
        pg_engine.dispose()

        # 2. Verify full Supabase PostgREST Data Layer workflow via stateful FakePostgREST client
        class FakeTableQuery:
            def __init__(self, store, seq, table_name):
                self.store = store
                self.seq = seq
                self.table_name = table_name
                self.op = "select"
                self.payload = None
                self.filters = []
                self.in_filters = []
                self.order_specs = []
                self.limit_val = None

            def select(self, *_args):
                self.op = "select"
                return self

            def insert(self, rows):
                self.op = "insert"
                self.payload = rows if isinstance(rows, list) else [rows]
                return self

            def update(self, vals):
                self.op = "update"
                self.payload = dict(vals)
                return self

            def delete(self):
                self.op = "delete"
                return self

            def eq(self, col, val):
                self.filters.append((col, val))
                return self

            def in_(self, col, vals):
                self.in_filters.append((col, set(vals)))
                return self

            def order(self, col, desc=False):
                self.order_specs.append((col, desc))
                return self

            def limit(self, n):
                self.limit_val = n
                return self

            def _matches(self, row):
                for col, val in self.filters:
                    if row.get(col) != val:
                        return False
                for col, valset in self.in_filters:
                    if row.get(col) not in valset:
                        return False
                return True

            def execute(self):
                rows = self.store.setdefault(self.table_name, [])
                if self.op == "insert":
                    inserted = []
                    for r in self.payload:
                        item = dict(r)
                        self.seq[self.table_name] = self.seq.get(self.table_name, 0) + 1
                        item["id"] = self.seq[self.table_name]
                        item.setdefault("created_at", "2026-11-10T00:00:00Z")
                        rows.append(item)
                        inserted.append(dict(item))
                    return SimpleNamespace(data=inserted)
                if self.op == "update":
                    updated = []
                    for r in rows:
                        if self._matches(r):
                            r.update(self.payload)
                            updated.append(dict(r))
                    return SimpleNamespace(data=updated)
                if self.op == "delete":
                    kept = [r for r in rows if not self._matches(r)]
                    self.store[self.table_name] = kept
                    return SimpleNamespace(data=[])
                matched = [dict(r) for r in rows if self._matches(r)]
                for col, desc in reversed(self.order_specs):
                    matched.sort(key=lambda x: (x.get(col) is None, x.get(col)), reverse=desc)
                if self.limit_val is not None:
                    matched = matched[:self.limit_val]
                return SimpleNamespace(data=matched)

        class FakeSupabaseClient:
            def __init__(self):
                self.store = {"emergencies": [], "resources": [], "assignments": [], "sos_alerts": [], "users": []}
                self.seq = {}

            def table(self, name):
                return FakeTableQuery(self.store, self.seq, name)

        orig_backend = os.getenv("DB_BACKEND")
        fake_sb = FakeSupabaseClient()
        try:
            os.environ["DB_BACKEND"] = "supabase"
            db.set_supabase_client(fake_sb, url="https://demo.supabase.co")

            self.assertEqual(db.get_db_backend_info()["backend"], "supabase")
            self.assertTrue(db.init_db())
            db.seed_resources()
            db.seed_users()

            admin = db.authenticate_user("admin", "admin123")
            self.assertIsNotNone(admin)
            self.assertEqual(admin["role"], "admin")

            em_ids = db.batch_create_emergencies([
                {"emergency_type": "Fire", "location": "Sector 1", "latitude": 12.92, "longitude": 80.10, "priority_score": 88, "classification": "Critical"},
                {"emergency_type": "Flood", "location": "Sector 2", "latitude": 12.93, "longitude": 80.12, "priority_score": 76, "classification": "High"},
            ])
            self.assertEqual(len(em_ids), 2)

            avail = db.get_available_resources()
            self.assertGreaterEqual(len(avail), 8)

            from backend.allocation import allocate_concurrent_emergencies
            ems = db.get_emergencies(limit=10)
            batch_res = allocate_concurrent_emergencies(ems, persist=True)
            self.assertTrue(batch_res["success"])
            self.assertEqual(batch_res["dispatched_emergencies"], 2)

            stats = db.get_dashboard_stats()
            self.assertEqual(stats["total"], 2)
            self.assertEqual(stats["critical"], 1)

            db.reset_or_release_emergency(em_ids[0])
            self.assertEqual(db.get_emergency_by_id(em_ids[0])["status"], "RESOLVED")
        finally:
            if orig_backend is None:
                os.environ.pop("DB_BACKEND", None)
            else:
                os.environ["DB_BACKEND"] = orig_backend
            db.reset_db_backend_cache()

    def test_10_100_concurrent_emergencies_under_500ms(self):
        """Verify 100 concurrent emergency assignment computation & batched persistence complete within 500 ms."""
        import os
        import tempfile
        from pathlib import Path
        from fastapi.testclient import TestClient
        import database.db as db
        from backend.main import app
        from backend.benchmark import (
            benchmark_concurrent_batch,
            calibrate_priority_weight,
            _generate_concurrent_emergencies,
            _generate_synthetic_fleet,
        )

        # 1. Verify calibrated priority weight favors Critical coverage
        cal = calibrate_priority_weight(n_emergencies=100, fleet_size=140)
        self.assertGreater(cal["best_trial"]["critical_coverage_pct"], 70.0)

        # 2. Verify 100 concurrent emergencies end-to-end (DB fetch + solver + batched persist) < 500 ms
        bench = benchmark_concurrent_batch(n_emergencies=100, fleet_size=400, include_db=True)
        self.assertEqual(bench["concurrent_emergencies"], 100)
        self.assertEqual(bench["dispatched_emergencies"], 100)
        self.assertGreaterEqual(bench["total_assignments"], 200)
        self.assertLess(bench["compute_ms"], 100.0)
        self.assertLess(bench["end_to_end_ms"], 500.0)
        self.assertTrue(bench["within_500ms_target"])

        # 3. Verify FastAPI /emergencies/batch-allocate for 100 concurrent payloads on isolated WAL DB
        orig_db = db.DB_PATH
        orig_backend = os.getenv("DB_BACKEND")
        tmp_path = Path(tempfile.gettempdir()) / "aeras_api_100_test.db"
        try:
            os.environ["DB_BACKEND"] = "sqlite"
            db.DB_PATH = tmp_path
            db.init_db()
            # 700 units = 100 per resource type so all 100 simultaneous emergencies can receive Ambulances/Medical/Rescue units
            fleet = _generate_synthetic_fleet(700, seed=55)
            with db._SQLITE_LOCK:
                conn = db.get_connection()
                conn.executemany(
                    "INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity) VALUES (?, ?, ?, ?, ?, ?, ?, 'AVAILABLE', ?, ?)",
                    [(r["resource_name"], r["name"], r["resource_type"], r["type"], r["location"], r["latitude"], r["longitude"], r["speed"], r["capacity"]) for r in fleet]
                )
                conn.commit()
                conn.close()

            raw_ems = _generate_concurrent_emergencies(100, seed=66)
            api_payload = {
                "persist": True,
                "emergencies": [
                    {
                        "emergency_type": e["emergency_type"],
                        "location": e["location"],
                        "latitude": e["latitude"],
                        "longitude": e["longitude"],
                        "victim_count": e["victim_count"],
                        "severity": e["severity"],
                        "medical_risk": e["medical_risk"],
                        "urgency": e["urgency"],
                        "vulnerability": e["vulnerability"],
                        "waiting_time": e["waiting_time"],
                        "weather": e["weather"],
                        "description": e["description"],
                        "auto_provision_region": False,
                    }
                    for e in raw_ems
                ],
            }

            client = TestClient(app)
            db_res = client.get("/system/db")
            self.assertEqual(db_res.status_code, 200)
            self.assertTrue(db_res.json()["supports_postgres_and_supabase"])

            resp = client.post("/emergencies/batch-allocate", json=api_payload)
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertEqual(body["emergencies_processed"], 100)
            self.assertEqual(body["dispatched_emergencies"], 100)
            self.assertLess(body["total_ms"], 500.0)
            self.assertTrue(body["within_500ms_target"])
        finally:
            db.DB_PATH = orig_db
            if orig_backend is None:
                os.environ.pop("DB_BACKEND", None)
            else:
                os.environ["DB_BACKEND"] = orig_backend
            for ext in ("", "-wal", "-shm"):
                Path(str(tmp_path) + ext).unlink(missing_ok=True)

    def test_11_synthetic_dataset_and_supabase_seeding(self):
        """Test synthetic dataset generation, CSV/JSON/SQL export, and batched Supabase seeding."""
        import os
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from fastapi.testclient import TestClient
        import database.db as db
        from backend.main import app
        from backend.dataset import (
            generate_synthetic_dataset,
            export_synthetic_dataset,
            seed_synthetic_dataset_to_db,
        )

        # 1. Generate synthetic dataset in memory
        ds = generate_synthetic_dataset(n_emergencies=40, n_resources=60, seed=2026)
        self.assertEqual(len(ds["emergencies"]), 40)
        self.assertEqual(len(ds["resources"]), 60)
        self.assertEqual(len(ds["sos_alerts"]), 40)
        self.assertGreater(len(ds["assignments"]), 40)
        self.assertGreater(ds["summary"]["dispatched_emergencies"], 0)

        # 2. Verify CSV, JSON, and Supabase SQL exports
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_sql_path = None
            import backend.dataset as dataset_mod
            orig_sql_path = dataset_mod.SUPABASE_SEED_SQL_PATH
            tmp_sql = Path(tmpdir) / "seed_supabase_synthetic.sql"
            try:
                dataset_mod.SUPABASE_SEED_SQL_PATH = tmp_sql
                exported = export_synthetic_dataset(output_dir=tmpdir, n_emergencies=20, n_resources=35, seed=7)
                for key in ("resources_csv", "emergencies_csv", "assignments_csv", "sos_alerts_csv", "dataset_json", "supabase_seed_sql"):
                    self.assertTrue(Path(exported["files"][key]).exists(), f"Missing exported file {key}")
                sql_txt = tmp_sql.read_text(encoding="utf-8")
                self.assertIn("CREATE TABLE IF NOT EXISTS emergencies", sql_txt)
                self.assertIn("INSERT INTO resources", sql_txt)
                self.assertIn("INSERT INTO emergencies", sql_txt)
            finally:
                dataset_mod.SUPABASE_SEED_SQL_PATH = orig_sql_path

        # 3. Verify seeding synthetic dataset cleanly into SupabaseDataLayer
        class FakeTableQuery:
            def __init__(self, store, seq, table_name):
                self.store = store
                self.seq = seq
                self.table_name = table_name
                self.op = "select"
                self.payload = None
                self.filters = []
                self.in_filters = []
                self.order_specs = []
                self.limit_val = None

            def select(self, *_args):
                self.op = "select"
                return self

            def insert(self, rows):
                self.op = "insert"
                self.payload = rows if isinstance(rows, list) else [rows]
                return self

            def update(self, vals):
                self.op = "update"
                self.payload = dict(vals)
                return self

            def eq(self, col, val):
                self.filters.append((col, val))
                return self

            def in_(self, col, vals):
                self.in_filters.append((col, set(vals)))
                return self

            def order(self, col, desc=False):
                self.order_specs.append((col, desc))
                return self

            def limit(self, n):
                self.limit_val = n
                return self

            def _matches(self, row):
                for col, val in self.filters:
                    if row.get(col) != val:
                        return False
                for col, valset in self.in_filters:
                    if row.get(col) not in valset:
                        return False
                return True

            def execute(self):
                rows = self.store.setdefault(self.table_name, [])
                if self.op == "insert":
                    inserted = []
                    for r in self.payload:
                        item = dict(r)
                        self.seq[self.table_name] = self.seq.get(self.table_name, 0) + 1
                        item["id"] = self.seq[self.table_name]
                        rows.append(item)
                        inserted.append(dict(item))
                    return SimpleNamespace(data=inserted)
                if self.op == "update":
                    updated = []
                    for r in rows:
                        if self._matches(r):
                            r.update(self.payload)
                            updated.append(dict(r))
                    return SimpleNamespace(data=updated)
                matched = [dict(r) for r in rows if self._matches(r)]
                if self.limit_val is not None:
                    matched = matched[:self.limit_val]
                return SimpleNamespace(data=matched)

        class FakeSupabaseClient:
            def __init__(self):
                self.store = {"emergencies": [], "resources": [], "assignments": [], "sos_alerts": [], "users": []}
                self.seq = {}

            def table(self, name):
                return FakeTableQuery(self.store, self.seq, name)

        orig_backend = os.getenv("DB_BACKEND")
        fake_sb = FakeSupabaseClient()
        try:
            os.environ["DB_BACKEND"] = "supabase"
            db.set_supabase_client(fake_sb, url="https://demo.supabase.co")
            conn_info = db._get_supabase().test_connection()
            self.assertTrue(conn_info["connected"])

            seeded = seed_synthetic_dataset_to_db(n_emergencies=20, n_resources=40, seed=101)
            self.assertEqual(seeded["backend"], "supabase")
            self.assertEqual(seeded["emergencies_inserted"], 20)
            self.assertEqual(seeded["resources_inserted"], 40)
            self.assertEqual(seeded["sos_alerts_inserted"], 20)
            self.assertGreater(seeded["assignments_created"], 10)
            self.assertEqual(len(fake_sb.store["emergencies"]), 20)
            self.assertEqual(len(fake_sb.store["resources"]), 40)
        finally:
            if orig_backend is None:
                os.environ.pop("DB_BACKEND", None)
            else:
                os.environ["DB_BACKEND"] = orig_backend
            db.reset_db_backend_cache()

        # 4. FastAPI /dataset/synthetic check
        client = TestClient(app)
        api_res = client.get("/dataset/synthetic?n_emergencies=15&n_resources=25")
        self.assertEqual(api_res.status_code, 200)
        payload = api_res.json()
        self.assertEqual(len(payload["emergencies"]), 15)
        self.assertEqual(len(payload["resources"]), 25)


if __name__ == "__main__":
    unittest.main()


