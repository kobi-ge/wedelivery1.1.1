"""
=============================================================================
WEDELIVERY PLATFORM - DATABASE MODULE (database.py)
=============================================================================
This module handles database operations for WeDelivery with ISRAELI HEBREW DATA:
1. Real Israeli Addresses & Hebrew Sample Package Data.
2. Pre-defined Master Owner Account (owner_alex). No one can create an Owner account.
3. Hierarchical Account Creation:
   - Owner can create Secretary, Driver, and Client accounts.
   - Secretary can create Driver and Client accounts.
4. Package Management & Manual Item Editing.
5. Data Isolation per Role & Audit Logging.
=============================================================================
"""

import sqlite3
import json
import uuid
import random
import math
import hashlib
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

# Path to the SQLite database file (Environment configurable for Kubernetes / OpenShift PVC)
DB_PATH = os.getenv("DB_PATH", "delivery_platform.db")

def hash_password(password: str) -> str:
    """Computes SHA-256 hash for secure user password storage."""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def ensure_db_dir():
    """Ensures database directory exists and is writable."""
    global DB_PATH
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        try:
            os.makedirs(db_dir, exist_ok=True)
        except Exception as e:
            print(f"[WARN] Cannot create DB directory '{db_dir}': {e}. Falling back to /tmp/delivery_platform.db")
            DB_PATH = "/tmp/delivery_platform.db"

def get_db_connection():
    """Establishes and returns a connection to the SQLite database with fallback."""
    global DB_PATH
    ensure_db_dir()
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.OperationalError as err:
        print(f"[WARN] Failed to open '{DB_PATH}': {err}. Falling back to '/tmp/delivery_platform.db'")
        DB_PATH = "/tmp/delivery_platform.db"
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn


def init_db(force_reseed: bool = False):
    """Initializes database tables, runs migration checks, and seeds initial data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    if force_reseed:
        cursor.execute("DROP TABLE IF EXISTS status_logs;")
        cursor.execute("DROP TABLE IF EXISTS packages;")
        cursor.execute("DROP TABLE IF EXISTS driver_locations;")
        cursor.execute("DROP TABLE IF EXISTS drivers;")
        cursor.execute("DROP TABLE IF EXISTS user_tokens;")
        cursor.execute("DROP TABLE IF EXISTS users;")
        cursor.execute("DROP TABLE IF EXISTS statuses;")

    # 1. USERS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL, -- 'owner', 'secretary', 'driver', 'client'
            email TEXT,
            phone TEXT,
            password_hash TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # 2. USER TOKENS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_tokens (
            token TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 3. DRIVERS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS drivers (
            id TEXT PRIMARY KEY,
            vehicle_type TEXT NOT NULL,
            license_plate TEXT,
            status TEXT DEFAULT 'active',
            phone TEXT,
            FOREIGN KEY (id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 4. DRIVER LOCATIONS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS driver_locations (
            driver_id TEXT PRIMARY KEY,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            speed REAL DEFAULT 0.0,
            heading REAL DEFAULT 0.0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (driver_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # 5. FLUID STATUSES TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS statuses (
            key TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            color TEXT NOT NULL,
            description TEXT,
            is_system INTEGER DEFAULT 0
        );
    """)

    # 6. PACKAGES / DELIVERIES TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS packages (
            id TEXT PRIMARY KEY,
            barcode TEXT UNIQUE NOT NULL,
            item_name TEXT NOT NULL,
            sender_name TEXT NOT NULL,
            sender_address TEXT NOT NULL,
            recipient_name TEXT NOT NULL,
            recipient_address TEXT NOT NULL,
            recipient_phone TEXT NOT NULL,
            recipient_lat REAL,
            recipient_lng REAL,
            driver_id TEXT,
            client_id TEXT,
            current_status TEXT NOT NULL,
            custom_metadata TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (driver_id) REFERENCES users(id),
            FOREIGN KEY (client_id) REFERENCES users(id),
            FOREIGN KEY (current_status) REFERENCES statuses(key)
        );
    """)

    # 7. STATUS LOGS TABLE (AUDIT TRAIL)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS status_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            package_id TEXT NOT NULL,
            previous_status TEXT,
            new_status TEXT NOT NULL,
            changed_by_user_id TEXT NOT NULL,
            notes TEXT,
            location TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (package_id) REFERENCES packages(id) ON DELETE CASCADE,
            FOREIGN KEY (changed_by_user_id) REFERENCES users(id)
        );
    """)

    conn.commit()

    _seed_default_statuses(conn)
    _seed_demo_data(conn)
    _ensure_user_passwords(conn)

    conn.close()


def _seed_default_statuses(conn):
    """Inserts default fluid statuses into the database."""
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM statuses")
    if cursor.fetchone()["count"] == 0:
        default_statuses = [
            ("picked_from_store", "נאסף מהחנות", "#0284c7", "פריט שנאסף מהשולח/חנות", 1),
            ("in_storage", "במחסן מרכזי", "#6366f1", "חבילה במחסן הפריקה המרכזי", 1),
            ("in_delivery", "במשלוח ליעד", "#f59e0b", "נהג בדרך למסירת החבילה", 1),
            ("delivered", "נמסר בהצלחה", "#10b981", "נמסר בהצלחה לידי הנמען", 1),
            ("unknown", "מיקום לא ידוע", "#6b7280", "מיקום החבילה בבדיקה", 1),
            ("damaged", "פגום / תקול", "#ef4444", "אריזה או פריט שניזוקו בהובלה", 1),
            ("returned", "הוחזר לחנות", "#8b5cf6", "החבילה הוחזרה לחנות או למחסן", 1)
        ]
        cursor.executemany("""
            INSERT INTO statuses (key, label, color, description, is_system)
            VALUES (?, ?, ?, ?, ?)
        """, default_statuses)
        conn.commit()


def _ensure_user_passwords(conn):
    """Ensures hashed passwords exist for demo user accounts."""
    cursor = conn.cursor()
    passwords = {
        "owner_alex": hash_password("owner123"),
        "sec_sarah": hash_password("sec123"),
        "driver_mike": hash_password("driver123"),
        "driver_elena": hash_password("driver123"),
        "client_acme": hash_password("client123"),
        "client_john": hash_password("client123")
    }
    for username, pwd_hash in passwords.items():
        cursor.execute("UPDATE users SET password_hash = ? WHERE username = ?", (pwd_hash, username))
    conn.commit()


def _seed_demo_data(conn):
    """Seeds demo accounts with authentic Israeli addresses and Hebrew package details."""
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM users")
    if cursor.fetchone()["count"] > 0:
        return

    # Israeli Hebrew User Accounts
    users_data = [
        ("u_owner", "owner_alex", "אלכס מרסר (מנהל ראשי)", "owner", "owner@wedelivery.co.il", "050-1112233", hash_password("owner123")),
        ("u_sec1", "sec_sarah", "שרה ג'נקינס (מזכירה / סדרנית)", "secretary", "sarah@wedelivery.co.il", "052-2223344", hash_password("sec123")),
        ("u_driver1", "driver_mike", "מייק רוס (נהג ואן חלוקה)", "driver", "mike@wedelivery.co.il", "054-3334455", hash_password("driver123")),
        ("u_driver2", "driver_elena", "אילנה רוסטובה (נהגת קטנוע אקספרס)", "driver", "elena@wedelivery.co.il", "053-4445566", hash_password("driver123")),
        ("u_client1", "client_acme", "אקמי טכנולוגיות בע\"מ (חנות לקוח)", "client", "shipping@acme.co.il", "03-5556677", hash_password("client123")),
        ("u_client2", "client_john", "ישראל ישראלי (לקוח פרטי)", "client", "israel@email.co.il", "050-7778899", hash_password("client123"))
    ]
    cursor.executemany("""
        INSERT INTO users (id, username, full_name, role, email, phone, password_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, users_data)

    drivers_data = [
        ("u_driver1", "רכב מסחרי - מרצדס שפרינטר", "77-889-20", "active", "054-3334455"),
        ("u_driver2", "קטנוע אקספרס - ימאהה", "44-410-12", "active", "053-4445566")
    ]
    cursor.executemany("""
        INSERT INTO drivers (id, vehicle_type, license_plate, status, phone)
        VALUES (?, ?, ?, ?, ?)
    """, drivers_data)

    # GPS Locations in Tel Aviv
    cursor.execute("""
        INSERT INTO driver_locations (driver_id, latitude, longitude, speed, heading)
        VALUES ('u_driver1', 32.0853, 34.7818, 45.0, 180.0)
    """)
    cursor.execute("""
        INSERT INTO driver_locations (driver_id, latitude, longitude, speed, heading)
        VALUES ('u_driver2', 32.0740, 34.7750, 25.0, 90.0)
    """)

    # Authentic Israeli Packages & Addresses
    demo_packages = [
        (
            "pkg-1001-uuid", "DEL-849201948", "מחשב נייד יוקרתי ואביזרים",
            "טק-וורלד אלקטרוניקה", "שדרות רוטשילד 100, תל אביב",
            "ישראל ישראלי", "רחוב אבן גבירול 74, תל אביב", "050-1234567", 32.0805, 34.7810,
            "u_driver1", "u_client1", "in_delivery",
            json.dumps({"fragile": True, "weight_kg": 3.5, "notes": "רגיש מאוד. לדרוש חתימה בקבלה."})
        ),
        (
            "pkg-1002-uuid", "DEL-392019482", "פולי קפה אורגניים (מארז 12 יח')",
            "קפה רוסט & ברו", "רחוב דיזנגוף 42, תל אביב",
            "שרה כהן", "רחוב בן יהודה 15, תל אביב", "052-9876543", 32.0735, 34.7675,
            "u_driver2", "u_client1", "picked_from_store",
            json.dumps({"fragile": False, "weight_kg": 5.0, "notes": "לצלצל בפעמון פעמיים."})
        ),
        (
            "pkg-1003-uuid", "DEL-501928471", "כיסא משרדי ארגונומי",
            "אופיס מילניום מרכז", "רחוב יגאל אלון 88, תל אביב",
            "משה לוי", "רחוב קפלן 25, תל אביב", "054-4321098", 32.0722, 34.7833,
            "u_driver1", "u_client2", "in_delivery",
            json.dumps({"fragile": False, "weight_kg": 14.2, "notes": "חבילה כבדה. מצריכה מלגזה במחסן."})
        ),
        (
            "pkg-1004-uuid", "DEL-109283746", "אגרטל זכוכית מעוצב",
            "יוקרה לעיצוב הבית", "רחוב אלנבי 12, תל אביב",
            "עמית אברהם", "רחוב המלך ג'ורג' 50, תל אביב", "053-6677889", 32.0755, 34.7752,
            "u_driver1", "u_client2", "damaged",
            json.dumps({"fragile": True, "weight_kg": 1.2, "notes": "פינת האריזה שנפגעה במעבר."})
        ),
        (
            "pkg-1005-uuid", "DEL-773829102", "ז'קט עור בהתאמה אישית",
            "וינטג' אופנה", "רחוב שינקין 90, תל אביב",
            "דוד מזרחי", "רחוב הירקון 100, תל אביב", "050-0000000", 32.0830, 34.7710,
            "u_driver2", "u_client1", "delivered",
            json.dumps({"fragile": False, "weight_kg": 2.1, "notes": "להשאיר בעמדת השומר בכניסה."})
        ),
        (
            "pkg-1006-uuid", "DEL-991827364", "שעון חכם סדרה 9",
            "גאדג'ט דיפו", "פארק המדע 300, רחובות",
            "רוני פרידמן", "רחוב ארלוזורוב 12, תל אביב", "058-3322110", 32.0870, 34.7780,
            None, "u_client2", "returned",
            json.dumps({"fragile": True, "weight_kg": 0.5, "notes": "כתובת הנמען שגויה. הוחזר לחנות."})
        )
    ]

    cursor.executemany("""
        INSERT INTO packages (
            id, barcode, item_name, sender_name, sender_address,
            recipient_name, recipient_address, recipient_phone, recipient_lat, recipient_lng,
            driver_id, client_id, current_status, custom_metadata
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, demo_packages)

    audit_logs = [
        ("pkg-1001-uuid", None, "picked_from_store", "u_sec1", "החבילה נאספה מהחנות על ידי שרה", "חנות טק-וורלד"),
        ("pkg-1001-uuid", "picked_from_store", "in_storage", "u_sec1", "הגיעה למחסן פריקה מרכזי", "מחסן לוגיסטי א'"),
        ("pkg-1001-uuid", "in_storage", "in_delivery", "u_driver1", "הנהג מייק לקח את החבילה לסיבוב חלוקה", "רכב #101"),
        ("pkg-1002-uuid", None, "picked_from_store", "u_driver2", "אילנה אספה מארז מקפה רוסט", "חנות קפה"),
        ("pkg-1003-uuid", None, "in_storage", "u_sec1", "משלוח התקבל במחסן", "מדף אחסון ב-4"),
        ("pkg-1004-uuid", "in_delivery", "damaged", "u_driver1", "אריזה חיצונית ניזוקה במהלך ההובלה", "כביש מהיר 9"),
        ("pkg-1005-uuid", "in_delivery", "delivered", "u_driver2", "נמסר ישירות לידי הנמען", "עמדת שומר בכניסה")
    ]

    cursor.executemany("""
        INSERT INTO status_logs (package_id, previous_status, new_status, changed_by_user_id, notes, location)
        VALUES (?, ?, ?, ?, ?, ?)
    """, audit_logs)

    conn.commit()


# =============================================================================
# HIERARCHICAL ACCOUNT CREATION & AUTHENTICATION
# =============================================================================

def authenticate_user(username: str, password: str, required_role: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Verifies user credentials and validates account role."""
    conn = get_db_connection()
    pwd_hash = hash_password(password)

    query = "SELECT id, username, full_name, role, email, phone FROM users WHERE username = ? AND password_hash = ?"
    params = [username, pwd_hash]

    if required_role:
        query += " AND role = ?"
        params.append(required_role.lower())

    user_row = conn.execute(query, params).fetchone()

    if not user_row:
        conn.close()
        return None

    user = dict(user_row)
    token = str(uuid.uuid4())
    expires_at = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')

    conn.execute("""
        INSERT INTO user_tokens (token, user_id, expires_at)
        VALUES (?, ?, ?)
    """, (token, user["id"], expires_at))

    conn.commit()
    conn.close()

    return {
        "token": token,
        "user": user
    }


def create_new_user(
    username: str,
    password: str,
    full_name: str,
    target_role: str,
    email: str = "",
    phone: str = "",
    vehicle_type: str = "רכב מסחרי",
    creator_role: str = "owner"
) -> Dict[str, Any]:
    """HIERARCHICAL ACCOUNT CREATION."""
    target_role = target_role.lower().strip()
    creator_role = creator_role.lower().strip()

    if target_role == "owner":
        raise ValueError("חשבון מנהל ראשי הינו מוגדר מראש ולא ניתן ליצירה.")

    if creator_role == "secretary" and target_role not in ["driver", "client"]:
        raise ValueError("מזכירים יכולים ליצור חשבונות נהגים או לקוחות בלבד.")
    elif creator_role not in ["owner", "secretary"]:
        raise ValueError("אין הרשאה: רק מנהל ראשי ומזכיר מורשים ליצור חשבונות משתמשים.")

    conn = get_db_connection()
    cursor = conn.cursor()

    existing = cursor.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        conn.close()
        raise ValueError("שם המשתמש כבר קיים במערכת. אנא בחר שם משתמש אחר.")

    user_id = f"u_{target_role}_{str(uuid.uuid4())[:8]}"
    pwd_hash = hash_password(password)

    cursor.execute("""
        INSERT INTO users (id, username, full_name, role, email, phone, password_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user_id, username, full_name, target_role, email, phone, pwd_hash))

    if target_role == "driver":
        cursor.execute("""
            INSERT INTO drivers (id, vehicle_type, license_plate, status, phone)
            VALUES (?, ?, '77-NEW-00', 'active', ?)
        """, (user_id, vehicle_type, phone))

        cursor.execute("""
            INSERT INTO driver_locations (driver_id, latitude, longitude, speed, heading)
            VALUES (?, 32.0853, 34.7818, 0.0, 0.0)
        """, (user_id,))

    conn.commit()
    conn.close()

    return {
        "id": user_id,
        "username": username,
        "full_name": full_name,
        "role": target_role,
        "email": email,
        "phone": phone
    }


def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """Validates session token."""
    if not token:
        return None
    conn = get_db_connection()
    row = conn.execute("""
        SELECT u.id, u.username, u.full_name, u.role, u.email, u.phone
        FROM user_tokens t
        JOIN users u ON t.user_id = u.id
        WHERE t.token = ? AND t.expires_at > CURRENT_TIMESTAMP
    """, (token,)).fetchone()
    conn.close()
    return dict(row) if row else None


def destroy_token(token: str):
    """Deletes session token on logout."""
    conn = get_db_connection()
    conn.execute("DELETE FROM user_tokens WHERE token = ?", (token,))
    conn.commit()
    conn.close()


# =============================================================================
# ROUTE OPTIMIZATION MATH & GPS BEACON FUNCTIONS
# =============================================================================

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates great-circle distance between two geographic coordinates in km."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def update_driver_location(driver_id: str, lat: float, lng: float, speed: float = 0.0, heading: float = 0.0):
    """Updates live GPS location beacon coordinates from a driver's mobile phone."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO driver_locations (driver_id, latitude, longitude, speed, heading, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(driver_id) DO UPDATE SET
            latitude = excluded.latitude,
            longitude = excluded.longitude,
            speed = excluded.speed,
            heading = excluded.heading,
            updated_at = CURRENT_TIMESTAMP
    """, (driver_id, lat, lng, speed, heading))
    conn.commit()
    conn.close()


def calculate_optimized_driver_route(driver_id: str) -> Dict[str, Any]:
    """Calculates the fastest delivery route for a driver using Nearest-Neighbor TSP optimization."""
    conn = get_db_connection()
    
    driver_loc = conn.execute("SELECT * FROM driver_locations WHERE driver_id = ?", (driver_id,)).fetchone()
    start_lat = driver_loc["latitude"] if driver_loc else 32.0853
    start_lng = driver_loc["longitude"] if driver_loc else 34.7818

    query = """
        SELECT p.*, s.label as status_label, s.color as status_color
        FROM packages p
        JOIN statuses s ON p.current_status = s.key
        WHERE p.driver_id = ? AND p.current_status IN ('picked_from_store', 'in_storage', 'in_delivery')
    """
    rows = conn.execute(query, (driver_id,)).fetchall()
    conn.close()

    packages = [dict(r) for r in rows]

    if not packages:
        return {
            "driver_id": driver_id,
            "stops": [],
            "waypoints": [[start_lat, start_lng]],
            "total_distance_km": 0.0,
            "estimated_time_mins": 0,
            "start_location": {"lat": start_lat, "lng": start_lng}
        }

    for i, pkg in enumerate(packages):
        if not pkg.get("recipient_lat") or not pkg.get("recipient_lng"):
            pkg["recipient_lat"] = start_lat + (i + 1) * 0.008
            pkg["recipient_lng"] = start_lng + (i + 1) * 0.006

    unvisited = packages.copy()
    current_lat = start_lat
    current_lng = start_lng

    ordered_stops = []
    waypoints = [[current_lat, current_lng]]
    total_distance = 0.0

    while unvisited:
        nearest_pkg = None
        min_dist = float('inf')

        for pkg in unvisited:
            dist = haversine_distance(current_lat, current_lng, pkg["recipient_lat"], pkg["recipient_lng"])
            if dist < min_dist:
                min_dist = dist
                nearest_pkg = pkg

        unvisited.remove(nearest_pkg)
        total_distance += min_dist
        current_lat = nearest_pkg["recipient_lat"]
        current_lng = nearest_pkg["recipient_lng"]

        nearest_pkg["stop_number"] = len(ordered_stops) + 1
        nearest_pkg["dist_from_prev_km"] = round(min_dist, 2)
        ordered_stops.append(nearest_pkg)
        waypoints.append([current_lat, current_lng])

    estimated_time = round((total_distance * 3.5) + (len(ordered_stops) * 5))

    return {
        "driver_id": driver_id,
        "start_location": {"lat": start_lat, "lng": start_lng},
        "stops": ordered_stops,
        "waypoints": waypoints,
        "total_distance_km": round(total_distance, 2),
        "estimated_time_mins": estimated_time
    }


# =============================================================================
# HELPER DATA ACCESS & PACKAGE EDITING FUNCTIONS
# =============================================================================

def get_all_statuses() -> List[Dict[str, Any]]:
    """Retrieves all fluid statuses configured in the system."""
    conn = get_db_connection()
    rows = conn.execute("SELECT * FROM statuses ORDER BY is_system DESC, label ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_custom_status(key: str, label: str, color: str, description: str) -> bool:
    """Allows Owner to dynamically create a new status in the system."""
    clean_key = key.lower().strip().replace(" ", "_")
    conn = get_db_connection()
    try:
        conn.execute("""
            INSERT INTO statuses (key, label, color, description, is_system)
            VALUES (?, ?, ?, ?, 0)
        """, (clean_key, label, color, description))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def update_status_config(key: str, label: str, color: str, description: str) -> bool:
    """Updates label, color, or description of an existing status."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE statuses
        SET label = ?, color = ?, description = ?
        WHERE key = ?
    """, (label, color, description, key))
    conn.commit()
    conn.close()
    return cursor.rowcount > 0


def delete_custom_status(key: str) -> bool:
    """Deletes a custom status."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM statuses WHERE key = ? AND is_system = 0", (key,))
    conn.commit()
    conn.close()
    return cursor.rowcount > 0


def get_users(role: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves users filtered optionally by role."""
    conn = get_db_connection()
    if role:
        rows = conn.execute("SELECT id, username, full_name, role, email, phone FROM users WHERE role = ?", (role,)).fetchall()
    else:
        rows = conn.execute("SELECT id, username, full_name, role, email, phone FROM users ORDER BY role, full_name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_drivers() -> List[Dict[str, Any]]:
    """Retrieves driver roster with active delivery workloads and live GPS location."""
    conn = get_db_connection()
    query = """
        SELECT 
            u.id, u.full_name, u.email, u.phone,
            d.vehicle_type, d.license_plate, d.status as driver_status,
            loc.latitude, loc.longitude, loc.speed, loc.updated_at as gps_updated_at,
            COUNT(CASE WHEN p.current_status = 'in_delivery' THEN 1 END) as active_deliveries_count
        FROM users u
        JOIN drivers d ON u.id = d.id
        LEFT JOIN driver_locations loc ON u.id = loc.driver_id
        LEFT JOIN packages p ON u.id = p.driver_id
        WHERE u.role = 'driver'
        GROUP BY u.id
    """
    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_package(package_data: Dict[str, Any], created_by_user_id: str) -> Dict[str, Any]:
    """Creates a new package item with a randomly generated UUID and Barcode string."""
    conn = get_db_connection()
    cursor = conn.cursor()

    pkg_id = str(uuid.uuid4())
    random_digits = "".join([str(random.randint(0, 9)) for _ in range(9)])
    barcode = f"DEL-{random_digits}"

    status = package_data.get("current_status", "picked_from_store")
    metadata_json = json.dumps(package_data.get("custom_metadata", {}))

    rec_lat = package_data.get("recipient_lat", 32.0853 + random.uniform(-0.02, 0.02))
    rec_lng = package_data.get("recipient_lng", 34.7818 + random.uniform(-0.02, 0.02))

    cursor.execute("""
        INSERT INTO packages (
            id, barcode, item_name, sender_name, sender_address,
            recipient_name, recipient_address, recipient_phone, recipient_lat, recipient_lng,
            driver_id, client_id, current_status, custom_metadata
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pkg_id, barcode, package_data["item_name"], package_data["sender_name"],
        package_data["sender_address"], package_data["recipient_name"],
        package_data["recipient_address"], package_data["recipient_phone"], rec_lat, rec_lng,
        package_data.get("driver_id"), package_data.get("client_id"),
        status, metadata_json
    ))

    cursor.execute("""
        INSERT INTO status_logs (package_id, previous_status, new_status, changed_by_user_id, notes, location)
        VALUES (?, NULL, ?, ?, ?, ?)
    """, (pkg_id, status, created_by_user_id, "החבילה נוצרה ידנית במערכת", package_data.get("sender_address")))

    conn.commit()
    conn.close()

    return get_package_by_id(pkg_id)


def update_package_details(package_id: str, update_data: Dict[str, Any], user_id: str) -> Optional[Dict[str, Any]]:
    """MANUAL ITEM EDITING."""
    conn = get_db_connection()
    cursor = conn.cursor()

    existing = cursor.execute("SELECT * FROM packages WHERE id = ?", (package_id,)).fetchone()
    if not existing:
        conn.close()
        return None

    existing_pkg = dict(existing)
    prev_status = existing_pkg["current_status"]

    item_name = update_data.get("item_name", existing_pkg["item_name"])
    sender_name = update_data.get("sender_name", existing_pkg["sender_name"])
    sender_address = update_data.get("sender_address", existing_pkg["sender_address"])
    recipient_name = update_data.get("recipient_name", existing_pkg["recipient_name"])
    recipient_address = update_data.get("recipient_address", existing_pkg["recipient_address"])
    recipient_phone = update_data.get("recipient_phone", existing_pkg["recipient_phone"])
    driver_id = update_data.get("driver_id", existing_pkg["driver_id"])
    new_status = update_data.get("current_status", existing_pkg["current_status"])
    notes = update_data.get("notes", "")

    metadata = {}
    try:
        metadata = json.loads(existing_pkg["custom_metadata"] or "{}")
    except json.JSONDecodeError:
        metadata = {}

    if notes:
        metadata["notes"] = notes

    metadata_json = json.dumps(metadata)

    cursor.execute("""
        UPDATE packages
        SET item_name = ?,
            sender_name = ?,
            sender_address = ?,
            recipient_name = ?,
            recipient_address = ?,
            recipient_phone = ?,
            driver_id = ?,
            current_status = ?,
            custom_metadata = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (
        item_name, sender_name, sender_address,
        recipient_name, recipient_address, recipient_phone,
        driver_id, new_status, metadata_json, package_id
    ))

    audit_notes = f"פרטי פריט עודכנו ידנית: {notes}" if notes else "פרטי פריט עודכנו ידנית במערכת"
    cursor.execute("""
        INSERT INTO status_logs (package_id, previous_status, new_status, changed_by_user_id, notes)
        VALUES (?, ?, ?, ?, ?)
    """, (package_id, prev_status, new_status, user_id, audit_notes))

    conn.commit()
    conn.close()

    return get_package_by_id(package_id)


def update_package_status(package_id: str, new_status: str, user_id: str, notes: str = "", location: str = "") -> Optional[Dict[str, Any]]:
    """Updates status for a package."""
    conn = get_db_connection()
    cursor = conn.cursor()

    pkg = cursor.execute("SELECT current_status FROM packages WHERE id = ?", (package_id,)).fetchone()
    if not pkg:
        conn.close()
        return None

    prev_status = pkg["current_status"]

    cursor.execute("""
        UPDATE packages
        SET current_status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (package_id, new_status))

    cursor.execute("""
        INSERT INTO status_logs (package_id, previous_status, new_status, changed_by_user_id, notes, location)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (package_id, prev_status, new_status, user_id, notes, location))

    conn.commit()
    conn.close()

    return get_package_by_id(package_id)


def assign_driver_to_package(package_id: str, driver_id: Optional[str], user_id: str) -> Optional[Dict[str, Any]]:
    """Assigns or unassigns a driver for a delivery package."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE packages
        SET driver_id = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (driver_id, package_id))

    note = f"שויך נהג: {driver_id}" if driver_id else "שיוך נהג בוטל"
    cursor.execute("""
        INSERT INTO status_logs (package_id, previous_status, new_status, changed_by_user_id, notes)
        SELECT id, current_status, current_status, ?, ? FROM packages WHERE id = ?
    """, (user_id, note, package_id))

    conn.commit()
    conn.close()
    return get_package_by_id(package_id)


def get_package_by_id(pkg_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves single package by UUID or Barcode."""
    conn = get_db_connection()
    query = """
        SELECT 
            p.*, 
            s.label as status_label, s.color as status_color,
            d_user.full_name as driver_name, d_user.phone as driver_phone,
            c_user.full_name as client_name
        FROM packages p
        LEFT JOIN statuses s ON p.current_status = s.key
        LEFT JOIN users d_user ON p.driver_id = d_user.id
        LEFT JOIN users c_user ON p.client_id = c_user.id
        WHERE p.id = ? OR p.barcode = ?
    """
    row = conn.execute(query, (pkg_id, pkg_id)).fetchone()
    conn.close()
    if not row:
        return None
    res = dict(row)
    try:
        res["custom_metadata"] = json.loads(res["custom_metadata"] or "{}")
    except json.JSONDecodeError:
        res["custom_metadata"] = {}
    return res


def get_package_audit_logs(package_id: str) -> List[Dict[str, Any]]:
    """Retrieves full tracking audit trail for a package."""
    conn = get_db_connection()
    query = """
        SELECT 
            sl.*, 
            u.full_name as changed_by_name, u.role as changed_by_role,
            s_prev.label as previous_status_label,
            s_new.label as new_status_label, s_new.color as new_status_color
        FROM status_logs sl
        LEFT JOIN users u ON sl.changed_by_user_id = u.id
        LEFT JOIN statuses s_prev ON sl.previous_status = s_prev.key
        LEFT JOIN statuses s_new ON sl.new_status = s_new.key
        WHERE sl.package_id = ?
        ORDER BY sl.timestamp ASC
    """
    rows = conn.execute(query, (package_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_packages(
    user_role: str,
    user_id: str,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    driver_id: Optional[str] = None,
    unassigned_only: bool = False
) -> List[Dict[str, Any]]:
    """STRICT LEAST PRIVILEGE DATA ISOLATION ENGINE."""
    conn = get_db_connection()
    params = []
    
    base_query = """
        SELECT 
            p.*, 
            s.label as status_label, s.color as status_color,
            d_user.full_name as driver_name, d_user.phone as driver_phone,
            c_user.full_name as client_name
        FROM packages p
        LEFT JOIN statuses s ON p.current_status = s.key
        LEFT JOIN users d_user ON p.driver_id = d_user.id
        LEFT JOIN users c_user ON p.client_id = c_user.id
        WHERE 1=1
    """

    if user_role == "client":
        base_query += " AND p.client_id = ?"
        params.append(user_id)
    elif user_role == "driver":
        if unassigned_only:
            base_query += " AND p.driver_id IS NULL"
        else:
            base_query += " AND (p.driver_id = ? OR p.driver_id IS NULL)"
            params.append(user_id)

    if keyword:
        k_wild = f"%{keyword}%"
        base_query += """ AND (
            p.id LIKE ? OR 
            p.barcode LIKE ? OR 
            p.item_name LIKE ? OR 
            p.recipient_name LIKE ? OR 
            p.sender_name LIKE ? OR
            p.recipient_address LIKE ?
        )"""
        params.extend([k_wild, k_wild, k_wild, k_wild, k_wild, k_wild])

    if status:
        base_query += " AND p.current_status = ?"
        params.append(status)

    if driver_id and user_role in ["owner", "secretary"]:
        base_query += " AND p.driver_id = ?"
        params.append(driver_id)

    if unassigned_only and user_role in ["owner", "secretary"]:
        base_query += " AND p.driver_id IS NULL"

    base_query += " ORDER BY p.updated_at DESC"

    rows = conn.execute(base_query, params).fetchall()
    conn.close()

    result = []
    for r in rows:
        d = dict(r)
        try:
            d["custom_metadata"] = json.loads(d["custom_metadata"] or "{}")
        except json.JSONDecodeError:
            d["custom_metadata"] = {}
        result.append(d)

    return result


def get_dashboard_analytics(user_role: str = "owner", user_id: str = "u_owner") -> Dict[str, Any]:
    """Generates overview statistics tailored to user permissions."""
    conn = get_db_connection()
    
    if user_role == "client":
        total_packages = conn.execute("SELECT COUNT(*) as count FROM packages WHERE client_id = ?", (user_id,)).fetchone()["count"]
        unassigned_count = 0
        total_drivers = 0
        status_counts = conn.execute("""
            SELECT s.key, s.label, s.color, COUNT(p.id) as count
            FROM statuses s
            LEFT JOIN packages p ON s.key = p.current_status AND p.client_id = ?
            GROUP BY s.key
        """, (user_id,)).fetchall()
    elif user_role == "driver":
        total_packages = conn.execute("SELECT COUNT(*) as count FROM packages WHERE driver_id = ?", (user_id,)).fetchone()["count"]
        unassigned_count = conn.execute("SELECT COUNT(*) as count FROM packages WHERE driver_id IS NULL").fetchone()["count"]
        total_drivers = 1
        status_counts = conn.execute("""
            SELECT s.key, s.label, s.color, COUNT(p.id) as count
            FROM statuses s
            LEFT JOIN packages p ON s.key = p.current_status AND p.driver_id = ?
            GROUP BY s.key
        """, (user_id,)).fetchall()
    else:
        total_packages = conn.execute("SELECT COUNT(*) as count FROM packages").fetchone()["count"]
        unassigned_count = conn.execute("SELECT COUNT(*) as count FROM packages WHERE driver_id IS NULL").fetchone()["count"]
        total_drivers = conn.execute("SELECT COUNT(*) as count FROM users WHERE role = 'driver'").fetchone()["count"]
        status_counts = conn.execute("""
            SELECT s.key, s.label, s.color, COUNT(p.id) as count
            FROM statuses s
            LEFT JOIN packages p ON s.key = p.current_status
            GROUP BY s.key
        """).fetchall()

    conn.close()

    return {
        "total_packages": total_packages,
        "unassigned_packages": unassigned_count,
        "total_drivers": total_drivers,
        "status_breakdown": [dict(r) for r in status_counts]
    }
