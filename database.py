import sqlite3

DB_NAME = "battery_system.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS batteries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            manufacturer TEXT,
            model TEXT,
            chemistry TEXT,
            nominal_capacity_kwh REAL,
            useful_capacity_kwh REAL DEFAULT 59,
            nominal_voltage_v REAL,
            weight_kg REAL,
            manufacture_date TEXT,
            manufacturing_country TEXT,
            status TEXT DEFAULT 'registered',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS battery_materials (
            material_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            material_name TEXT NOT NULL,
            material_percentage REAL,
            recycled_content_percentage REAL,
            origin_country TEXT,
            notes TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS supply_chain_steps (
            step_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            step_type TEXT NOT NULL,
            country TEXT,
            plant_or_location TEXT,
            step_date TEXT,
            notes TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sustainability_data (
            sustainability_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            carbon_footprint_kgco2eq_per_kwh REAL,
            recycled_content_total_percentage REAL,
            due_diligence_report_url TEXT,
            data_source TEXT,
            last_updated TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            event_date TEXT NOT NULL,
            cycle_count INTEGER,
            soh_percent REAL,
            dod_percent REAL,
            temperature_c REAL,
            energy_throughput_kwh REAL,
            soc_mean REAL,
            c_rate_mean REAL,
            ah_throughput REAL,
            notes TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            incident_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            incident_date TEXT NOT NULL,
            incident_type TEXT NOT NULL,
            severity TEXT,
            resolved INTEGER DEFAULT 0,
            description TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS soh_results (
            result_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            calculation_date TEXT NOT NULL,
            soh_percent REAL NOT NULL,
            method TEXT,
            algorithm_version TEXT,
            q_loss_percent REAL,
            cycle_degradation_percent REAL,
            calendar_degradation_percent REAL,
            notes TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS decisions (
            decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            decision_date TEXT NOT NULL,
            decision TEXT NOT NULL,
            risk_level TEXT,
            reason TEXT,
            rule_applied TEXT,
            economic_check TEXT,
            soh_used REAL,
            cycle_count_used INTEGER,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS economic_evaluations (
            evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            evaluation_date TEXT NOT NULL,
            route TEXT NOT NULL,
            soh_used REAL,
            capacity_remaining_kwh REAL,
            income_total_eur REAL,
            cost_total_eur REAL,
            net_benefit_eur REAL,
            notes TEXT,
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS passport_records (
            passport_id INTEGER PRIMARY KEY AUTOINCREMENT,
            battery_id INTEGER NOT NULL,
            passport_version TEXT DEFAULT 'v1',
            generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            public_token TEXT UNIQUE NOT NULL,
            qr_code_path TEXT,
            status TEXT DEFAULT 'active',
            FOREIGN KEY (battery_id) REFERENCES batteries(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()
