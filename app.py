"""
Smart SAFI - IoT Smart City Dashboard
Flask Backend with SQLite, Auth, and Simulated Sensor Data
"""

import sqlite3
import random
import time
import json
from datetime import datetime, timedelta
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify, g
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "smart_safi_secret_2024"
DATABASE = "database.db"

# ─────────────────────────────────────────────
# DATABASE HELPERS
# ─────────────────────────────────────────────

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'employee'
            );

            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                soil_moisture REAL,
                light_level REAL,
                motion INTEGER,
                trash_level REAL,
                air_quality REAL,
                water_ph REAL,
                water_turbidity REAL,
                water_temp REAL
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                sensor TEXT NOT NULL,
                value REAL NOT NULL,
                message TEXT NOT NULL,
                severity TEXT NOT NULL,
                resolved INTEGER DEFAULT 0
            );
        """)

        # Seed default users if not exist
        existing = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()
        if not existing:
            db.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                       ("admin", generate_password_hash("admin123"), "admin"))
            db.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                       ("employee", generate_password_hash("emp123"), "employee"))
            db.commit()

        # Seed some historical data for charts
        seed_history(db)

def seed_history(db):
    count = db.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0]
    if count < 50:
        now = datetime.now()
        for i in range(60, 0, -1):
            ts = (now - timedelta(minutes=i * 5)).strftime("%Y-%m-%d %H:%M:%S")
            db.execute("""
                INSERT INTO sensor_readings
                (timestamp, soil_moisture, light_level, motion, trash_level, air_quality, water_ph, water_turbidity, water_temp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ts,
                round(random.uniform(20, 80), 1),
                round(random.uniform(100, 900), 1),
                random.randint(0, 1),
                round(random.uniform(10, 90), 1),
                round(random.uniform(300, 1800), 1),
                round(random.uniform(6.0, 9.5), 2),
                round(random.uniform(0, 120), 1),
                round(random.uniform(15, 35), 1),
            ))
        db.commit()

# ─────────────────────────────────────────────
# AUTH DECORATOR
# ─────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            return redirect(url_for("alerts"))
        return f(*args, **kwargs)
    return decorated

# ─────────────────────────────────────────────
# SENSOR SIMULATION
# ─────────────────────────────────────────────

def simulate_sensors():
    """Generate realistic simulated sensor readings."""
    return {
        "soil_moisture":    round(random.uniform(15, 95), 1),
        "light_level":      round(random.uniform(50, 1000), 1),
        "motion":           random.choice([0, 0, 0, 1]),   # mostly no motion
        "trash_level":      round(random.uniform(10, 100), 1),
        "air_quality":      round(random.uniform(250, 2500), 1),
        "water_ph":         round(random.uniform(5.5, 10.0), 2),
        "water_turbidity":  round(random.uniform(0, 250), 1),
        "water_temp":       round(random.uniform(12, 40), 1),
        "timestamp":        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

def evaluate_alerts(data, db):
    """Check thresholds and persist alerts."""
    new_alerts = []
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    checks = [
        ("trash_level",     data["trash_level"]    > 80,   data["trash_level"],
         f"Poubelle pleine à {data['trash_level']}%",         "danger"),
        ("air_quality",     data["air_quality"]    > 1500, data["air_quality"],
         f"Qualité de l'air critique: {data['air_quality']} ppm", "danger"),
        ("air_quality",     600 < data["air_quality"] <= 1500, data["air_quality"],
         f"Qualité de l'air dégradée: {data['air_quality']} ppm", "warning"),
        ("water_ph",        data["water_ph"]       < 6.0,  data["water_ph"],
         f"pH trop acide: {data['water_ph']}",               "danger"),
        ("water_ph",        data["water_ph"]       > 9.0,  data["water_ph"],
         f"pH trop basique: {data['water_ph']}",             "danger"),
        ("water_turbidity", data["water_turbidity"] > 100, data["water_turbidity"],
         f"Turbidité élevée: {data['water_turbidity']} NTU", "warning"),
        ("water_turbidity", data["water_turbidity"] > 200, data["water_turbidity"],
         f"Eau fortement polluée: {data['water_turbidity']} NTU", "danger"),
        ("soil_moisture",   data["soil_moisture"]  < 20,   data["soil_moisture"],
         f"Sol trop sec: {data['soil_moisture']}% – Irrigation recommandée", "warning"),
    ]

    for sensor, condition, value, message, severity in checks:
        if condition:
            db.execute(
                "INSERT INTO alerts (timestamp, sensor, value, message, severity) VALUES (?,?,?,?,?)",
                (ts, sensor, value, message, severity)
            )
            new_alerts.append({"sensor": sensor, "message": message, "severity": severity})

    if new_alerts:
        db.commit()
    return new_alerts

def get_sensor_status(key, value):
    """Return status label and CSS class for a sensor reading."""
    thresholds = {
        "soil_moisture":    [(20, "danger", "Trop sec"), (40, "warning", "Faible"), (100, "success", "Normal")],
        "light_level":      [(100, "warning", "Sombre"), (800, "success", "Normal"), (1001, "warning", "Trop fort")],
        "trash_level":      [(50, "success", "Normal"), (80, "warning", "Attention"), (101, "danger", "Plein")],
        "air_quality":      [(600, "success", "Bon"), (1500, "warning", "Modéré"), (2501, "danger", "Dangereux")],
        "water_ph":         [],  # handled separately
        "water_turbidity":  [(1, "success", "Claire"), (50, "warning", "Trouble"), (201, "danger", "Polluée")],
        "water_temp":       [(10, "warning", "Froide"), (30, "success", "Normale"), (41, "danger", "Chaude")],
    }
    if key == "water_ph":
        if value < 6.0 or value > 9.0:
            return "danger", "Hors norme"
        if value < 6.5 or value > 8.5:
            return "warning", "Limite"
        return "success", "Potable"

    for threshold, cls, label in thresholds.get(key, []):
        if value <= threshold:
            return cls, label
    return "secondary", "N/A"

# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            if user["role"] == "admin":
                return redirect(url_for("dashboard"))
            return redirect(url_for("alerts"))
        error = "Identifiants incorrects. Veuillez réessayer."
    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@admin_required
def dashboard():
    db = get_db()
    alert_count = db.execute(
        "SELECT COUNT(*) FROM alerts WHERE resolved=0"
    ).fetchone()[0]
    return render_template("dashboard.html",
                           username=session.get("username"),
                           role=session.get("role"),
                           alert_count=alert_count)

@app.route("/alerts")
@login_required
def alerts():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT 100"
    ).fetchall()
    alert_count = db.execute(
        "SELECT COUNT(*) FROM alerts WHERE resolved=0"
    ).fetchone()[0]
    alerts_list = [dict(r) for r in rows]
    return render_template("alerts.html",
                           alerts=alerts_list,
                           username=session.get("username"),
                           role=session.get("role"),
                           alert_count=alert_count)

@app.route("/alerts/resolve/<int:alert_id>", methods=["POST"])
@login_required
def resolve_alert(alert_id):
    db = get_db()
    db.execute("UPDATE alerts SET resolved=1 WHERE id=?", (alert_id,))
    db.commit()
    return jsonify({"ok": True})

# ─────────────────────────────────────────────
# API ROUTES
# ─────────────────────────────────────────────

@app.route("/api/sensors")
@login_required
def api_sensors():
    """Return current simulated sensor data and persist to DB."""
    db = get_db()
    data = simulate_sensors()

    # Persist reading
    db.execute("""
        INSERT INTO sensor_readings
        (timestamp, soil_moisture, light_level, motion, trash_level,
         air_quality, water_ph, water_turbidity, water_temp)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, (
        data["timestamp"], data["soil_moisture"], data["light_level"],
        data["motion"], data["trash_level"], data["air_quality"],
        data["water_ph"], data["water_turbidity"], data["water_temp"]
    ))
    db.commit()

    # Evaluate thresholds
    evaluate_alerts(data, db)

    # Enrich with status
    status_keys = ["soil_moisture", "light_level", "trash_level",
                   "air_quality", "water_ph", "water_turbidity", "water_temp"]
    statuses = {}
    for k in status_keys:
        cls, label = get_sensor_status(k, data[k])
        statuses[k] = {"class": cls, "label": label}

    # Unread alert count
    alert_count = db.execute("SELECT COUNT(*) FROM alerts WHERE resolved=0").fetchone()[0]

    return jsonify({
        "sensors": data,
        "statuses": statuses,
        "alert_count": alert_count
    })

@app.route("/api/alerts")
@login_required
def api_alerts():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM alerts WHERE resolved=0 ORDER BY timestamp DESC LIMIT 20"
    ).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route("/api/history")
@admin_required
def api_history():
    """Return last N readings for chart rendering."""
    n = int(request.args.get("n", 30))
    db = get_db()
    rows = db.execute(
        "SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (n,)
    ).fetchall()
    data = [dict(r) for r in reversed(rows)]
    return jsonify(data)

# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
