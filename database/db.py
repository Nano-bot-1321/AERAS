import os
import math
import sqlite3
import hashlib
import threading
import importlib.util
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "aeras.db"
POSTGRES_SCHEMA_PATH = Path(__file__).resolve().parent / "schema_postgres.sql"

_SQLITE_LOCK = threading.RLock()
_PG_ENGINE = None
_PG_ENGINE_URL = None
_SUPABASE_LAYER = None
_SUPABASE_SIG = None


def reset_db_backend_cache():
    """Clear cached PostgreSQL engine / Supabase client (useful when env changes in tests)."""
    global _PG_ENGINE, _PG_ENGINE_URL, _SUPABASE_LAYER, _SUPABASE_SIG
    if _PG_ENGINE is not None:
        try:
            _PG_ENGINE.dispose()
        except Exception:
            pass
    _PG_ENGINE = None
    _PG_ENGINE_URL = None
    _SUPABASE_LAYER = None
    _SUPABASE_SIG = None


def _normalize_pg_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def _resolve_backend() -> str:
    forced = os.getenv("DB_BACKEND", "").strip().lower()
    db_url = os.getenv("DATABASE_URL", "").strip()
    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_KEY", "").strip()

    if forced == "sqlite":
        return "sqlite"
    if forced == "supabase":
        return "supabase"
    if forced in ("postgres", "postgresql"):
        return "postgresql"

    if db_url.startswith(("postgresql", "postgres://")):
        return "postgresql"
    if sb_url and sb_key:
        return "supabase"
    return "sqlite"


def _get_pg_engine():
    global _PG_ENGINE, _PG_ENGINE_URL
    url = _normalize_pg_url(os.getenv("DATABASE_URL", "").strip())
    if not url:
        raise ValueError("DATABASE_URL must be configured for PostgreSQL backend.")
    if _PG_ENGINE is None or _PG_ENGINE_URL != url:
        from sqlalchemy import create_engine
        _PG_ENGINE = create_engine(
            url,
            pool_size=15,
            max_overflow=30,
            pool_pre_ping=True,
            future=True,
        )
        _PG_ENGINE_URL = url
    return _PG_ENGINE


def _get_supabase():
    global _SUPABASE_LAYER, _SUPABASE_SIG
    if _SUPABASE_LAYER is not None and _SUPABASE_SIG and _SUPABASE_SIG[1] == "__injected__":
        return _SUPABASE_LAYER
    sb_url = os.getenv("SUPABASE_URL", "").strip()
    sb_key = os.getenv("SUPABASE_KEY", "").strip()
    sig = (sb_url, sb_key)
    if _SUPABASE_LAYER is None or _SUPABASE_SIG != sig:
        from database.supabase_adapter import SupabaseDataLayer
        _SUPABASE_LAYER = SupabaseDataLayer(url=sb_url, key=sb_key)
        _SUPABASE_SIG = sig
    return _SUPABASE_LAYER


def set_supabase_client(client, url: str = "supabase://injected"):
    """Inject a custom or test Supabase client directly."""
    global _SUPABASE_LAYER, _SUPABASE_SIG
    from database.supabase_adapter import SupabaseDataLayer
    _SUPABASE_LAYER = SupabaseDataLayer(url=url, client=client)
    _SUPABASE_SIG = (url, "__injected__")


def test_supabase_connection(supabase_url: str = None, supabase_key: str = None, activate: bool = False) -> dict:
    """
    Validate Supabase PostgREST credentials and verify required schema tables exist.
    When activate=True and connection succeeds, sets process env vars and clears cached router.
    """
    url = (supabase_url or os.getenv("SUPABASE_URL", "")).strip()
    key = (supabase_key or os.getenv("SUPABASE_KEY", "")).strip()
    if not url or not key:
        return {
            "connected": False,
            "errors": ["SUPABASE_URL and SUPABASE_KEY are required."],
            "url": url,
        }
    try:
        from database.supabase_adapter import SupabaseDataLayer
        layer = SupabaseDataLayer(url=url, key=key)
        status = layer.test_connection()
        if status.get("connected") and activate:
            os.environ["SUPABASE_URL"] = url
            os.environ["SUPABASE_KEY"] = key
            os.environ["DB_BACKEND"] = "supabase"
            reset_db_backend_cache()
        return status
    except Exception as exc:
        return {
            "connected": False,
            "errors": [str(exc)],
            "url": url,
        }


def get_db_backend_info() -> dict:
    """Return telemetry describing the active database layer and PostgreSQL/Supabase capabilities."""
    backend = _resolve_backend()
    pg_driver = bool(importlib.util.find_spec("psycopg2") or importlib.util.find_spec("psycopg"))
    sb_sdk = bool(importlib.util.find_spec("supabase"))
    sqlalchemy_installed = bool(importlib.util.find_spec("sqlalchemy"))

    target_labels = {
        "postgresql": "PostgreSQL (SQLAlchemy Connection Pool)",
        "supabase": "Supabase (PostgREST Managed PostgreSQL)",
        "sqlite": "SQLite (WAL Mode High-Concurrency Fallback)",
    }

    return {
        "backend": backend,
        "target": target_labels.get(backend, backend),
        "postgres_driver_installed": pg_driver,
        "sqlalchemy_installed": sqlalchemy_installed,
        "supabase_sdk_installed": sb_sdk,
        "pooled": backend in ("postgresql", "supabase"),
        "postgres_schema_exists": POSTGRES_SCHEMA_PATH.exists(),
        "postgres_schema_path": str(POSTGRES_SCHEMA_PATH),
        "supports_postgres_and_supabase": pg_driver and sqlalchemy_installed and sb_sdk,
    }


def get_connection():
    """Return a SQLite connection configured with WAL concurrency and tuned cache."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _format_resource(row):
    """Normalize row dict so both name/resource_name and type/resource_type are always accessible."""
    d = dict(row)
    if "resource_name" in d and d["resource_name"]:
        d["name"] = d["resource_name"]
    elif "name" in d and d["name"]:
        d["resource_name"] = d["name"]

    if "resource_type" in d and d["resource_type"]:
        d["type"] = d["resource_type"]
    elif "type" in d and d["type"]:
        d["resource_type"] = d["type"]

    # Normalize Fire Engine -> Fire Truck for matcher compatibility
    if d.get("resource_type") == "Fire Engine":
        d["resource_type"] = "Fire Truck"
    if d.get("type") == "Fire Engine":
        d["type"] = "Fire Truck"

    if "location" not in d or not d["location"]:
        d["location"] = "Base Station"

    return d


def init_db():
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().init_db()

    if backend == "postgresql":
        from sqlalchemy import text
        ddl = POSTGRES_SCHEMA_PATH.read_text(encoding="utf-8")
        engine = _get_pg_engine()
        with engine.begin() as conn:
            for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
                conn.execute(text(stmt))
        return True

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.execute("PRAGMA temp_store = MEMORY")
        cursor.execute("PRAGMA cache_size = -16000")

        # 1. Emergencies Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS emergencies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emergency_type TEXT NOT NULL,
                location TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                victim_count INTEGER DEFAULT 1,
                severity INTEGER DEFAULT 3,
                medical_risk INTEGER DEFAULT 3,
                urgency INTEGER DEFAULT 3,
                vulnerability INTEGER DEFAULT 0,
                waiting_time INTEGER DEFAULT 0,
                description TEXT,
                priority_score REAL DEFAULT 0,
                classification TEXT DEFAULT 'Medium',
                llm_analysis TEXT,
                status TEXT DEFAULT 'PENDING',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Resources Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS resources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resource_name TEXT,
                name TEXT,
                resource_type TEXT,
                type TEXT,
                location TEXT,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                status TEXT DEFAULT 'AVAILABLE',
                speed REAL DEFAULT 40,
                capacity INTEGER DEFAULT 10
            )
        """)

        # Migration check for existing resources table columns
        cols = [col[1] for col in cursor.execute("PRAGMA table_info(resources)").fetchall()]
        if "name" in cols and "resource_name" not in cols:
            cursor.execute("ALTER TABLE resources ADD COLUMN resource_name TEXT")
            cursor.execute("UPDATE resources SET resource_name = name WHERE resource_name IS NULL")
        if "type" in cols and "resource_type" not in cols:
            cursor.execute("ALTER TABLE resources ADD COLUMN resource_type TEXT")
            cursor.execute("UPDATE resources SET resource_type = type WHERE resource_type IS NULL")
        if "resource_name" in cols and "name" not in cols:
            cursor.execute("ALTER TABLE resources ADD COLUMN name TEXT")
            cursor.execute("UPDATE resources SET name = resource_name WHERE name IS NULL")
        if "resource_type" in cols and "type" not in cols:
            cursor.execute("ALTER TABLE resources ADD COLUMN type TEXT")
            cursor.execute("UPDATE resources SET type = resource_type WHERE type IS NULL")

        # Normalize any legacy 'Fire Engine' resource types to 'Fire Truck'
        cursor.execute("UPDATE resources SET resource_type = 'Fire Truck' WHERE resource_type = 'Fire Engine'")
        cursor.execute("UPDATE resources SET type = 'Fire Truck' WHERE type = 'Fire Engine'")

        # 3. Assignments Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emergency_id INTEGER NOT NULL,
                resource_id INTEGER NOT NULL,
                distance REAL DEFAULT 0.0,
                assignment_cost REAL DEFAULT 0.0,
                status TEXT DEFAULT 'ASSIGNED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(emergency_id) REFERENCES emergencies(id),
                FOREIGN KEY(resource_id) REFERENCES resources(id)
            )
        """)

        # 4. SOS Alerts Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sos_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emergency_id INTEGER,
                message TEXT,
                priority TEXT,
                status TEXT DEFAULT 'ACTIVE',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (emergency_id) REFERENCES emergencies(id)
            )
        """)

        # 5. Users Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                full_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Performance indexes for concurrent operations
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_emergencies_status_priority ON emergencies(status, priority_score DESC, created_at DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_resources_status_type ON resources(status, resource_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_assignments_emergency_id ON assignments(emergency_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_assignments_resource_id ON assignments(resource_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_sos_alerts_status_created ON sos_alerts(status, created_at DESC)")

        conn.commit()
        conn.close()
    return True


def seed_resources():
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().seed_resources()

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

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM resources")).scalar()
            if count == 0:
                rows = [
                    {
                        "rname": r[0], "name": r[0], "rtype": r[1], "type": r[1],
                        "loc": r[2], "lat": r[3], "lon": r[4], "status": r[5], "spd": r[6], "cap": r[7],
                    }
                    for r in defaults
                ]
                conn.execute(text("""
                    INSERT INTO resources
                    (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
                    VALUES (:rname, :name, :rtype, :type, :loc, :lat, :lon, :status, :spd, :cap)
                """), rows)
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        count = cursor.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
        if count == 0:
            cursor.executemany("""
                INSERT INTO resources
                (resource_name, name, resource_type, type, location, latitude, longitude,
                 status, speed, capacity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [(r[0], r[0], r[1], r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in defaults])
            conn.commit()
        conn.close()


def create_emergency(data):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().create_emergency(data)

    params = {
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

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            em_id = conn.execute(text("""
                INSERT INTO emergencies (
                    emergency_type, location, latitude, longitude,
                    victim_count, severity, medical_risk, urgency,
                    vulnerability, waiting_time, description,
                    priority_score, classification, llm_analysis, status
                )
                VALUES (
                    :emergency_type, :location, :latitude, :longitude,
                    :victim_count, :severity, :medical_risk, :urgency,
                    :vulnerability, :waiting_time, :description,
                    :priority_score, :classification, :llm_analysis, :status
                )
                RETURNING id
            """), params).scalar()
        return em_id

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO emergencies (
                emergency_type, location, latitude, longitude,
                victim_count, severity, medical_risk, urgency,
                vulnerability, waiting_time, description,
                priority_score, classification, llm_analysis, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            params["emergency_type"],
            params["location"],
            params["latitude"],
            params["longitude"],
            params["victim_count"],
            params["severity"],
            params["medical_risk"],
            params["urgency"],
            params["vulnerability"],
            params["waiting_time"],
            params["description"],
            params["priority_score"],
            params["classification"],
            params["llm_analysis"],
            params["status"],
        ))
        emergency_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return emergency_id


def batch_create_emergencies(items: list[dict]) -> list[int]:
    """Insert many concurrent emergencies inside a single database transaction."""
    if not items:
        return []
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().batch_create_emergencies(items)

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

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        ids = []
        with engine.begin() as conn:
            for r in rows:
                eid = conn.execute(text("""
                    INSERT INTO emergencies (
                        emergency_type, location, latitude, longitude,
                        victim_count, severity, medical_risk, urgency,
                        vulnerability, waiting_time, description,
                        priority_score, classification, llm_analysis, status
                    )
                    VALUES (
                        :emergency_type, :location, :latitude, :longitude,
                        :victim_count, :severity, :medical_risk, :urgency,
                        :vulnerability, :waiting_time, :description,
                        :priority_score, :classification, :llm_analysis, :status
                    )
                    RETURNING id
                """), r).scalar()
                ids.append(eid)
        return ids

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        ids = []
        for p in rows:
            cursor.execute("""
                INSERT INTO emergencies (
                    emergency_type, location, latitude, longitude,
                    victim_count, severity, medical_risk, urgency,
                    vulnerability, waiting_time, description,
                    priority_score, classification, llm_analysis, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                p["emergency_type"], p["location"], p["latitude"], p["longitude"],
                p["victim_count"], p["severity"], p["medical_risk"], p["urgency"],
                p["vulnerability"], p["waiting_time"], p["description"],
                p["priority_score"], p["classification"], p["llm_analysis"], p["status"]
            ))
            ids.append(cursor.lastrowid)
        conn.commit()
        conn.close()
        return ids


def get_emergency_by_id(emergency_id):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_emergency_by_id(emergency_id)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            row = conn.execute(text("SELECT * FROM emergencies WHERE id = :id"), {"id": emergency_id}).mappings().first()
            return dict(row) if row else None

    conn = get_connection()
    row = conn.execute("SELECT * FROM emergencies WHERE id = ?", (emergency_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_emergency_status(emergency_id, status):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().update_emergency_status(emergency_id, status)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("UPDATE emergencies SET status = :st WHERE id = :id"), {"st": status, "id": emergency_id})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.execute("UPDATE emergencies SET status = ? WHERE id = ?", (status, emergency_id))
        conn.commit()
        conn.close()


def create_sos_alert(emergency_id, message, priority):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().create_sos_alert(emergency_id, message, priority)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(
                text("INSERT INTO sos_alerts (emergency_id, message, priority) VALUES (:eid, :msg, :prio)"),
                {"eid": emergency_id, "msg": str(message), "prio": str(priority)}
            )
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.execute("""
            INSERT INTO sos_alerts (emergency_id, message, priority)
            VALUES (?, ?, ?)
        """, (emergency_id, str(message), str(priority)))
        conn.commit()
        conn.close()


def batch_create_sos_alerts(items: list[dict]):
    """Insert multiple SOS alerts inside a single database transaction."""
    if not items:
        return
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().batch_create_sos_alerts(items)

    rows = [
        {
            "eid": a.get("emergency_id"),
            "msg": str(a.get("message", "")),
            "prio": str(a.get("priority", "Medium")),
            "st": a.get("status", "ACTIVE"),
        }
        for a in items
    ]
    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO sos_alerts (emergency_id, message, priority, status)
                VALUES (:eid, :msg, :prio, :st)
            """), rows)
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.executemany("""
            INSERT INTO sos_alerts (emergency_id, message, priority, status)
            VALUES (?, ?, ?, ?)
        """, [(r["eid"], r["msg"], r["prio"], r["st"]) for r in rows])
        conn.commit()
        conn.close()


def get_sos_alerts(status="ACTIVE", limit=50):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_sos_alerts(status=status, limit=limit)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            if status:
                rows = conn.execute(text("""
                    SELECT s.*, e.location, e.emergency_type
                    FROM sos_alerts s
                    LEFT JOIN emergencies e ON s.emergency_id = e.id
                    WHERE s.status = :st
                    ORDER BY s.created_at DESC LIMIT :lim
                """), {"st": status, "lim": limit}).mappings().all()
            else:
                rows = conn.execute(text("""
                    SELECT s.*, e.location, e.emergency_type
                    FROM sos_alerts s
                    LEFT JOIN emergencies e ON s.emergency_id = e.id
                    ORDER BY s.created_at DESC LIMIT :lim
                """), {"lim": limit}).mappings().all()
            return [dict(r) for r in rows]

    conn = get_connection()
    if status:
        rows = conn.execute("""
            SELECT s.*, e.location, e.emergency_type
            FROM sos_alerts s
            LEFT JOIN emergencies e ON s.emergency_id = e.id
            WHERE s.status = ?
            ORDER BY s.created_at DESC LIMIT ?
        """, (status, limit)).fetchall()
    else:
        rows = conn.execute("""
            SELECT s.*, e.location, e.emergency_type
            FROM sos_alerts s
            LEFT JOIN emergencies e ON s.emergency_id = e.id
            ORDER BY s.created_at DESC LIMIT ?
        """, (limit,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def update_sos_status(alert_id, status="RESOLVED"):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().update_sos_status(alert_id, status)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("UPDATE sos_alerts SET status = :st WHERE id = :id"), {"st": status, "id": alert_id})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.execute("UPDATE sos_alerts SET status = ? WHERE id = ?", (status, alert_id))
        conn.commit()
        conn.close()


def get_emergencies(limit=100, status=None):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_emergencies(limit=limit, status=status)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            if status:
                rows = conn.execute(text("""
                    SELECT * FROM emergencies
                    WHERE status = :st
                    ORDER BY priority_score DESC, created_at DESC
                    LIMIT :lim
                """), {"st": status, "lim": limit}).mappings().all()
            else:
                rows = conn.execute(text("""
                    SELECT * FROM emergencies
                    ORDER BY priority_score DESC, created_at DESC
                    LIMIT :lim
                """), {"lim": limit}).mappings().all()
            return [dict(r) for r in rows]

    conn = get_connection()
    if status:
        rows = conn.execute("""
            SELECT * FROM emergencies
            WHERE status = ?
            ORDER BY priority_score DESC, created_at DESC
            LIMIT ?
        """, (status, limit)).fetchall()
    else:
        rows = conn.execute("""
            SELECT * FROM emergencies
            ORDER BY priority_score DESC, created_at DESC
            LIMIT ?
        """, (limit,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_resources():
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_resources()

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT * FROM resources ORDER BY resource_name, name")).mappings().all()
            return [_format_resource(r) for r in rows]

    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM resources
        ORDER BY resource_name, name
    """).fetchall()
    conn.close()
    return [_format_resource(row) for row in rows]


def get_available_resources():
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_available_resources()

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT * FROM resources
                WHERE status = 'AVAILABLE'
                ORDER BY resource_name, name
            """)).mappings().all()
            return [_format_resource(r) for r in rows]

    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM resources
        WHERE status = 'AVAILABLE'
        ORDER BY resource_name, name
    """).fetchall()
    conn.close()
    return [_format_resource(row) for row in rows]


def update_resource_status(resource_id, status):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().update_resource_status(resource_id, status)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("UPDATE resources SET status = :st WHERE id = :id"), {"st": status, "id": resource_id})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.execute("UPDATE resources SET status = ? WHERE id = ?", (status, resource_id))
        conn.commit()
        conn.close()


def add_resource(name, resource_type, location, latitude, longitude, speed=40, capacity=5):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().add_resource(name, resource_type, location, latitude, longitude, speed, capacity)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            new_id = conn.execute(text("""
                INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
                VALUES (:rname, :name, :rtype, :type, :loc, :lat, :lon, 'AVAILABLE', :spd, :cap)
                RETURNING id
            """), {
                "rname": name, "name": name, "rtype": resource_type, "type": resource_type,
                "loc": location, "lat": latitude, "lon": longitude, "spd": speed, "cap": capacity
            }).scalar()
        return new_id

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'AVAILABLE', ?, ?)
        """, (name, name, resource_type, resource_type, location, latitude, longitude, speed, capacity))
        new_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return new_id


def batch_add_resources(items: list[dict]) -> list[int]:
    """Insert many fleet units inside a single database transaction."""
    if not items:
        return []
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().batch_add_resources(items)

    rows = [
        {
            "rname": r.get("resource_name") or r.get("name"),
            "name": r.get("name") or r.get("resource_name"),
            "rtype": r.get("resource_type") or r.get("type"),
            "type": r.get("type") or r.get("resource_type"),
            "loc": r.get("location", "Base Station"),
            "lat": float(r.get("latitude", 12.9250)),
            "lon": float(r.get("longitude", 80.1000)),
            "status": r.get("status", "AVAILABLE"),
            "spd": float(r.get("speed", 40)),
            "cap": int(r.get("capacity", 5)),
        }
        for r in items
    ]

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        ids = []
        with engine.begin() as conn:
            for r in rows:
                rid = conn.execute(text("""
                    INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
                    VALUES (:rname, :name, :rtype, :type, :loc, :lat, :lon, :status, :spd, :cap)
                    RETURNING id
                """), r).scalar()
                ids.append(rid)
        return ids

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        ids = []
        for r in rows:
            cursor.execute("""
                INSERT INTO resources (resource_name, name, resource_type, type, location, latitude, longitude, status, speed, capacity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (r["rname"], r["name"], r["rtype"], r["type"], r["loc"], r["lat"], r["lon"], r["status"], r["spd"], r["cap"]))
            ids.append(cursor.lastrowid)
        conn.commit()
        conn.close()
        return ids


def _haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def ensure_local_resources_near(latitude: float, longitude: float, location_name: str, radius_km: float = 50.0):
    """
    If no AVAILABLE fleet resources exist within `radius_km` of a newly detected location,
    automatically station a regional emergency detachment around that zone.
    """
    available = get_available_resources()
    for res in available:
        if _haversine_km(latitude, longitude, res["latitude"], res["longitude"]) <= radius_km:
            return []  # Local units already exist nearby

    alpha = "".join(c for c in str(location_name).upper() if c.isalpha())
    prefix = (alpha[:3] or "REG")
    short_loc = str(location_name).split(",")[0].strip() or "Regional Hub"

    regional_units = [
        (f"AMB-{prefix}-01", "Ambulance", short_loc, round(latitude + 0.012, 6), round(longitude + 0.010, 6), 60, 2),
        (f"FIRE-{prefix}-01", "Fire Truck", short_loc, round(latitude - 0.014, 6), round(longitude + 0.012, 6), 50, 10),
        (f"RESCUE-{prefix}-01", "Rescue Team", short_loc, round(latitude + 0.008, 6), round(longitude - 0.015, 6), 45, 10),
        (f"MED-{prefix}-01", "Medical Team", short_loc, round(latitude - 0.010, 6), round(longitude - 0.012, 6), 45, 5),
        (f"DRONE-{prefix}-01", "Drone", short_loc, round(latitude + 0.005, 6), round(longitude + 0.006, 6), 80, 1),
        (f"BOAT-{prefix}-01", "Rescue Boat", short_loc, round(latitude - 0.018, 6), round(longitude + 0.005, 6), 30, 8),
        (f"CMD-{prefix}-01", "Emergency Command Unit", short_loc, round(latitude + 0.015, 6), round(longitude - 0.005, 6), 40, 5),
    ]

    created_ids = []
    for unit in regional_units:
        uid = add_resource(*unit)
        created_ids.append(uid)

    return created_ids


def save_assignments(emergency_id, assignments):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().save_assignments(emergency_id, assignments)

    records = []
    for item in assignments:
        records.append({
            "emergency_id": emergency_id,
            "resource_id": item.get("resource_id") or item.get("id"),
            "distance": item.get("distance", 0.0),
            "assignment_cost": item.get("cost") if item.get("cost") is not None else item.get("assignment_cost", 0.0),
        })
    batch_save_assignments(records, emergency_ids=[])


def batch_save_assignments(assignment_records: list[dict], emergency_ids: list[int] = None):
    """
    Persist assignments across one or many concurrent emergencies inside ONE single
    transaction / batched DB write for sub-500ms high-concurrency dispatch.
    """
    if not assignment_records and not emergency_ids:
        return

    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().batch_save_assignments(assignment_records, emergency_ids or [])

    clean_records = []
    resource_ids = []
    for item in assignment_records:
        rid = item.get("resource_id") or item.get("id")
        resource_ids.append(rid)
        clean_records.append({
            "eid": item["emergency_id"],
            "rid": rid,
            "dist": item.get("distance", 0.0),
            "cost": item.get("assignment_cost", item.get("cost", 0.0)),
        })

    unique_rids = list({r for r in resource_ids if r is not None})
    unique_eids = list({eid for eid in (emergency_ids or []) if eid is not None})

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            if clean_records:
                conn.execute(text("""
                    INSERT INTO assignments (emergency_id, resource_id, distance, assignment_cost, status)
                    VALUES (:eid, :rid, :dist, :cost, 'ASSIGNED')
                """), clean_records)
            if unique_rids:
                conn.execute(text("UPDATE resources SET status = 'DISPATCHED' WHERE id = ANY(:rids)"), {"rids": unique_rids})
            if unique_eids:
                conn.execute(text("UPDATE emergencies SET status = 'DISPATCHED' WHERE id = ANY(:eids)"), {"eids": unique_eids})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        if clean_records:
            cursor.executemany("""
                INSERT INTO assignments (emergency_id, resource_id, distance, assignment_cost, status)
                VALUES (?, ?, ?, ?, 'ASSIGNED')
            """, [(r["eid"], r["rid"], r["dist"], r["cost"]) for r in clean_records])

        for i in range(0, len(unique_rids), 900):
            chunk = unique_rids[i:i + 900]
            placeholders = ",".join("?" for _ in chunk)
            cursor.execute(f"UPDATE resources SET status = 'DISPATCHED' WHERE id IN ({placeholders})", chunk)

        for i in range(0, len(unique_eids), 900):
            chunk = unique_eids[i:i + 900]
            placeholders = ",".join("?" for _ in chunk)
            cursor.execute(f"UPDATE emergencies SET status = 'DISPATCHED' WHERE id IN ({placeholders})", chunk)

        conn.commit()
        conn.close()


def get_assignments(emergency_id=None):
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_assignments(emergency_id=emergency_id)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            if emergency_id:
                rows = conn.execute(text("""
                    SELECT a.*, r.resource_name, r.name, r.resource_type, r.type, r.location as resource_location,
                           e.location as emergency_location, e.emergency_type, e.classification
                    FROM assignments a
                    JOIN resources r ON a.resource_id = r.id
                    JOIN emergencies e ON a.emergency_id = e.id
                    WHERE a.emergency_id = :eid
                    ORDER BY a.created_at DESC
                """), {"eid": emergency_id}).mappings().all()
            else:
                rows = conn.execute(text("""
                    SELECT a.*, r.resource_name, r.name, r.resource_type, r.type, r.location as resource_location,
                           e.location as emergency_location, e.emergency_type, e.classification
                    FROM assignments a
                    JOIN resources r ON a.resource_id = r.id
                    JOIN emergencies e ON a.emergency_id = e.id
                    ORDER BY a.created_at DESC
                """)).mappings().all()
            return [_format_resource(r) for r in rows]

    conn = get_connection()
    if emergency_id:
        rows = conn.execute("""
            SELECT a.*, r.resource_name, r.name, r.resource_type, r.type, r.location as resource_location,
                   e.location as emergency_location, e.emergency_type, e.classification
            FROM assignments a
            JOIN resources r ON a.resource_id = r.id
            JOIN emergencies e ON a.emergency_id = e.id
            WHERE a.emergency_id = ?
            ORDER BY a.created_at DESC
        """, (emergency_id,)).fetchall()
    else:
        rows = conn.execute("""
            SELECT a.*, r.resource_name, r.name, r.resource_type, r.type, r.location as resource_location,
                   e.location as emergency_location, e.emergency_type, e.classification
            FROM assignments a
            JOIN resources r ON a.resource_id = r.id
            JOIN emergencies e ON a.emergency_id = e.id
            ORDER BY a.created_at DESC
        """, ()).fetchall()
    conn.close()
    return [_format_resource(row) for row in rows]


def reset_or_release_emergency(emergency_id):
    """Release all resources assigned to this emergency and mark emergency RESOLVED."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().reset_or_release_emergency(emergency_id)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            rids = [r[0] for r in conn.execute(text("SELECT resource_id FROM assignments WHERE emergency_id = :eid"), {"eid": emergency_id}).fetchall()]
            if rids:
                conn.execute(text("UPDATE resources SET status = 'AVAILABLE' WHERE id = ANY(:rids)"), {"rids": rids})
            conn.execute(text("UPDATE assignments SET status = 'COMPLETED' WHERE emergency_id = :eid"), {"eid": emergency_id})
            conn.execute(text("UPDATE emergencies SET status = 'RESOLVED' WHERE id = :eid"), {"eid": emergency_id})
            conn.execute(text("UPDATE sos_alerts SET status = 'RESOLVED' WHERE emergency_id = :eid"), {"eid": emergency_id})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        rows = cursor.execute("SELECT resource_id FROM assignments WHERE emergency_id = ?", (emergency_id,)).fetchall()
        resource_ids = [r[0] for r in rows]

        if resource_ids:
            placeholders = ",".join("?" for _ in resource_ids)
            cursor.execute(f"UPDATE resources SET status = 'AVAILABLE' WHERE id IN ({placeholders})", resource_ids)

        cursor.execute("UPDATE assignments SET status = 'COMPLETED' WHERE emergency_id = ?", (emergency_id,))
        cursor.execute("UPDATE emergencies SET status = 'RESOLVED' WHERE id = ?", (emergency_id,))
        cursor.execute("UPDATE sos_alerts SET status = 'RESOLVED' WHERE emergency_id = ?", (emergency_id,))

        conn.commit()
        conn.close()


def reset_all_resources():
    """Reset all resources in the fleet to AVAILABLE."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().reset_all_resources()

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("UPDATE resources SET status = 'AVAILABLE'"))
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        conn.execute("UPDATE resources SET status = 'AVAILABLE'")
        conn.commit()
        conn.close()


def delete_emergency_records(emergency_ids: list[int]):
    """Clean up emergencies and dependent assignments/SOS alerts cleanly across any backend."""
    if not emergency_ids:
        return
    backend = _resolve_backend()
    if backend == "supabase":
        sb = _get_supabase().client
        sb.table("assignments").delete().in_("emergency_id", emergency_ids).execute()
        sb.table("sos_alerts").delete().in_("emergency_id", emergency_ids).execute()
        sb.table("emergencies").delete().in_("id", emergency_ids).execute()
        return

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM assignments WHERE emergency_id = ANY(:eids)"), {"eids": emergency_ids})
            conn.execute(text("DELETE FROM sos_alerts WHERE emergency_id = ANY(:eids)"), {"eids": emergency_ids})
            conn.execute(text("DELETE FROM emergencies WHERE id = ANY(:eids)"), {"eids": emergency_ids})
        return

    with _SQLITE_LOCK:
        conn = get_connection()
        for i in range(0, len(emergency_ids), 900):
            chunk = emergency_ids[i:i + 900]
            ph = ",".join("?" for _ in chunk)
            conn.execute(f"DELETE FROM assignments WHERE emergency_id IN ({ph})", chunk)
            conn.execute(f"DELETE FROM sos_alerts WHERE emergency_id IN ({ph})", chunk)
            conn.execute(f"DELETE FROM emergencies WHERE id IN ({ph})", chunk)
        conn.commit()
        conn.close()


def get_dashboard_stats():
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_dashboard_stats()

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            total = conn.execute(text("SELECT COUNT(*) FROM emergencies WHERE status IN ('PENDING', 'DISPATCHED')")).scalar()
            critical = conn.execute(text("SELECT COUNT(*) FROM emergencies WHERE classification = 'Critical' AND status IN ('PENDING', 'DISPATCHED')")).scalar()
            available = conn.execute(text("SELECT COUNT(*) FROM resources WHERE status = 'AVAILABLE'")).scalar()
            sos = conn.execute(text("SELECT COUNT(*) FROM sos_alerts WHERE status = 'ACTIVE'")).scalar()
        return {"total": total, "critical": critical, "available": available, "sos": sos}

    conn = get_connection()
    total = conn.execute("""
        SELECT COUNT(*) FROM emergencies
        WHERE status IN ('PENDING', 'DISPATCHED')
    """).fetchone()[0]

    critical = conn.execute("""
        SELECT COUNT(*) FROM emergencies
        WHERE classification = 'Critical'
        AND status IN ('PENDING', 'DISPATCHED')
    """).fetchone()[0]

    available = conn.execute("""
        SELECT COUNT(*) FROM resources
        WHERE status = 'AVAILABLE'
    """).fetchone()[0]

    sos = conn.execute("""
        SELECT COUNT(*) FROM sos_alerts
        WHERE status = 'ACTIVE'
    """).fetchone()[0]

    conn.close()

    return {
        "total": total,
        "critical": critical,
        "available": available,
        "sos": sos
    }


def _hash_password(password: str) -> str:
    """Deterministic salted SHA-256 password hash."""
    salt = "aeras_emergency_salt_2026"
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def create_user(username: str, password: str, role: str = "user", full_name: str = ""):
    """Create a new user with hashed password. Returns user_id or None if duplicate."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().create_user(username, password, role, full_name)

    uname = username.strip().lower()
    pwd_hash = _hash_password(password)
    rname = role.strip().lower()
    fname = full_name.strip()

    if backend == "postgresql":
        from sqlalchemy import text
        from sqlalchemy.exc import IntegrityError
        engine = _get_pg_engine()
        try:
            with engine.begin() as conn:
                uid = conn.execute(text("""
                    INSERT INTO users (username, password_hash, role, full_name)
                    VALUES (:u, :p, :r, :f)
                    RETURNING id
                """), {"u": uname, "p": pwd_hash, "r": rname, "f": fname}).scalar()
            return uid
        except IntegrityError:
            return None

    with _SQLITE_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO users (username, password_hash, role, full_name)
                VALUES (?, ?, ?, ?)
            """, (uname, pwd_hash, rname, fname))
            user_id = cursor.lastrowid
            conn.commit()
            return user_id
        except sqlite3.IntegrityError:
            return None
        finally:
            conn.close()


def authenticate_user(username: str, password: str):
    """Authenticate username and password. Returns dict of user info (excluding hash) or None."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().authenticate_user(username, password)

    uname = username.strip().lower()
    pwd_hash = _hash_password(password)

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT id, username, role, full_name, created_at
                FROM users
                WHERE username = :u AND password_hash = :p
            """), {"u": uname, "p": pwd_hash}).mappings().first()
            return dict(row) if row else None

    conn = get_connection()
    row = conn.execute("""
        SELECT id, username, role, full_name, created_at
        FROM users
        WHERE username = ? AND password_hash = ?
    """, (uname, pwd_hash)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_username(username: str):
    """Fetch user by username without password hash."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_user_by_username(username)

    uname = username.strip().lower()
    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT id, username, role, full_name, created_at
                FROM users
                WHERE username = :u
            """), {"u": uname}).mappings().first()
            return dict(row) if row else None

    conn = get_connection()
    row = conn.execute("""
        SELECT id, username, role, full_name, created_at
        FROM users
        WHERE username = ?
    """, (uname,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_users():
    """List all registered users."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().get_all_users()

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT id, username, role, full_name, created_at FROM users ORDER BY id")).mappings().all()
            return [dict(r) for r in rows]

    conn = get_connection()
    rows = conn.execute("SELECT id, username, role, full_name, created_at FROM users ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def update_user_credentials(
    current_username: str,
    current_password: str,
    new_username: str = None,
    new_password: str = None,
    full_name: str = None,
    expected_role: str = None,
):
    """Verify current credentials and update username, password, and/or full name across any backend."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().update_user_credentials(
            current_username=current_username,
            current_password=current_password,
            new_username=new_username,
            new_password=new_password,
            full_name=full_name,
            expected_role=expected_role,
        )

    user = authenticate_user(current_username, current_password)
    if not user:
        return False, "Current username or password is incorrect.", None
    if expected_role and user.get("role") != expected_role.strip().lower():
        return False, f"Account '{user['username']}' belongs to role '{user.get('role')}', not '{expected_role}'.", None

    cur_uname = user["username"]
    target_uname = (new_username or "").strip().lower()
    if target_uname and target_uname != cur_uname:
        if get_user_by_username(target_uname):
            return False, f"Username '{target_uname}' is already taken.", None
    else:
        target_uname = cur_uname

    new_hash = _hash_password(new_password) if new_password else None
    new_fname = full_name.strip() if (full_name is not None and full_name.strip()) else user.get("full_name", "")

    if target_uname == cur_uname and not new_hash and new_fname == user.get("full_name", ""):
        return False, "Provide a new username, password, or full name to update.", None

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.begin() as conn:
            if new_hash:
                conn.execute(
                    text("UPDATE users SET username = :u, password_hash = :p, full_name = :f WHERE id = :id"),
                    {"u": target_uname, "p": new_hash, "f": new_fname, "id": user["id"]},
                )
            else:
                conn.execute(
                    text("UPDATE users SET username = :u, full_name = :f WHERE id = :id"),
                    {"u": target_uname, "f": new_fname, "id": user["id"]},
                )
        return True, "Credentials updated successfully.", get_user_by_username(target_uname)

    with _SQLITE_LOCK:
        conn = get_connection()
        if new_hash:
            conn.execute(
                "UPDATE users SET username = ?, password_hash = ?, full_name = ? WHERE id = ?",
                (target_uname, new_hash, new_fname, user["id"]),
            )
        else:
            conn.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE id = ?",
                (target_uname, new_fname, user["id"]),
            )
        conn.commit()
        conn.close()
    return True, "Credentials updated successfully.", get_user_by_username(target_uname)


def seed_users():
    """Seed default Admin and User credentials if user table is empty."""
    backend = _resolve_backend()
    if backend == "supabase":
        return _get_supabase().seed_users()

    public_deployment = os.getenv("AERAS_PUBLIC_DEPLOYMENT", "").lower() == "true"
    admin_password = os.getenv("AERAS_ADMIN_PASSWORD", "")
    if public_deployment and not admin_password:
        raise ValueError("AERAS_ADMIN_PASSWORD must be configured for a public deployment.")
    if not admin_password:
        admin_password = "admin123"

    if backend == "postgresql":
        from sqlalchemy import text
        engine = _get_pg_engine()
        with engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
    else:
        conn = get_connection()
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        conn.close()

    if count == 0:
        create_user(
            username="admin",
            password=admin_password,
            role="admin",
            full_name="Command Dispatcher (Admin)"
        )
        if not public_deployment:
            create_user(
                username="user",
                password="user123",
                role="user",
                full_name="Citizen / Field Responder"
            )
