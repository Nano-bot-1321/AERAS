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
);

CREATE TABLE IF NOT EXISTS resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resource_name TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    status TEXT DEFAULT 'AVAILABLE',
    speed REAL DEFAULT 40,
    capacity INTEGER DEFAULT 10
);

CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emergency_id INTEGER,
    resource_id INTEGER,
    distance REAL,
    assignment_cost REAL,
    status TEXT DEFAULT 'ASSIGNED',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(emergency_id) REFERENCES emergencies(id),
    FOREIGN KEY(resource_id) REFERENCES resources(id)
);

CREATE TABLE IF NOT EXISTS sos_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emergency_id INTEGER,
    message TEXT,
    priority TEXT,
    status TEXT DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(emergency_id) REFERENCES emergencies(id)
);