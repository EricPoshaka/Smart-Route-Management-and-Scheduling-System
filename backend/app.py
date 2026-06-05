from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import json
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend communication
DB_NAME = 'srmss_rbac.db'

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    # Updated Schema
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS vehicles (id INTEGER PRIMARY KEY, registration_no TEXT UNIQUE, type TEXT, capacity INTEGER, mileage INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS drivers (id INTEGER PRIMARY KEY, name TEXT, license_no TEXT UNIQUE, license_expiry TEXT, assigned_route TEXT);
        CREATE TABLE IF NOT EXISTS routes (id INTEGER PRIMARY KEY, route_name TEXT, start_point TEXT, end_point TEXT, distance_km REAL);
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY, 
            route_id INTEGER, 
            vehicle_id INTEGER, 
            driver_id INTEGER, 
            departure_time TEXT, 
            recurrence TEXT DEFAULT 'Once',
            status TEXT DEFAULT 'Scheduled'
        );
        CREATE TABLE IF NOT EXISTS fuel_logs (id INTEGER PRIMARY KEY, vehicle_id INTEGER, date TEXT, liters REAL, cost REAL, status TEXT DEFAULT 'Pending');
        CREATE TABLE IF NOT EXISTS maintenance_logs (id INTEGER PRIMARY KEY, vehicle_id INTEGER, type TEXT, description TEXT, cost REAL);
    ''')
    
    # Migration logic
    cursor.execute("PRAGMA table_info(routes)")
    columns = [info[1] for info in cursor.fetchall()]
    if 'stops' not in columns: cursor.execute("ALTER TABLE routes ADD COLUMN stops TEXT")
    if 'path_geometry' not in columns: cursor.execute("ALTER TABLE routes ADD COLUMN path_geometry TEXT")
    
    cursor.execute("PRAGMA table_info(vehicles)")
    v_cols = [info[1] for info in cursor.fetchall()]
    if 'mileage' not in v_cols: cursor.execute("ALTER TABLE vehicles ADD COLUMN mileage INTEGER DEFAULT 0")

    cursor.execute("PRAGMA table_info(drivers)")
    d_cols = [info[1] for info in cursor.fetchall()]
    if 'license_expiry' not in d_cols: cursor.execute("ALTER TABLE drivers ADD COLUMN license_expiry TEXT")
    if 'assigned_route' not in d_cols: cursor.execute("ALTER TABLE drivers ADD COLUMN assigned_route TEXT")

    cursor.execute("PRAGMA table_info(schedules)")
    s_cols = [info[1] for info in cursor.fetchall()]
    if 'recurrence' not in s_cols: cursor.execute("ALTER TABLE schedules ADD COLUMN recurrence TEXT DEFAULT 'Once'")
    if 'status' not in s_cols: cursor.execute("ALTER TABLE schedules ADD COLUMN status TEXT DEFAULT 'Scheduled'")

    # Reports Fix Migrations
    cursor.execute("PRAGMA table_info(fuel_logs)")
    f_cols = [info[1] for info in cursor.fetchall()]
    if 'status' not in f_cols: cursor.execute("ALTER TABLE fuel_logs ADD COLUMN status TEXT DEFAULT 'Pending'")
    if 'cost' not in f_cols: cursor.execute("ALTER TABLE fuel_logs ADD COLUMN cost REAL")

    cursor.execute("PRAGMA table_info(maintenance_logs)")
    m_cols = [info[1] for info in cursor.fetchall()]
    if 'cost' not in m_cols: cursor.execute("ALTER TABLE maintenance_logs ADD COLUMN cost REAL")

    # Seed Users
    cursor.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('admin', 'admin123', 'Administrator')")
    cursor.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('super', 'super123', 'Supervisor')")
    cursor.execute("INSERT OR IGNORE INTO users (username, password, role) VALUES ('staff', 'staff123', 'Operational Staff')")
    
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

# --- AUTHENTICATION ROUTES ---

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE username=? AND password=?', (data['username'], data['password'])).fetchone()
    db.close()
    if user: return jsonify({"success": True, "user": {"username": user["username"], "role": user["role"]}})
    return jsonify({"success": False}), 401

# --- STATS & DASHBOARD ---

@app.route('/api/stats')
def stats():
    db = get_db()
    s = {
        "vehicles": db.execute('SELECT COUNT(*) FROM vehicles').fetchone()[0],
        "drivers": db.execute('SELECT COUNT(*) FROM drivers').fetchone()[0],
        "trips": db.execute("SELECT COUNT(*) FROM schedules").fetchone()[0],
        "pending_fuel": db.execute("SELECT COUNT(*) FROM fuel_logs WHERE status='Pending'").fetchone()[0],
        "active_today": db.execute("SELECT COUNT(*) FROM schedules WHERE date(departure_time) = date('now')").fetchone()[0]
    }
    db.close()
    return jsonify(s)

# --- USER MANAGEMENT ---

@app.route('/api/users', methods=['GET', 'POST'])
def api_users():
    db = get_db()
    if request.method == 'POST':
        d = request.json; 
        db.execute('INSERT INTO users (username, password, role) VALUES (?,?,?)', (d['username'], d['password'], d['role'])); 
        db.commit(); db.close(); return jsonify({"success": True})
    items = db.execute('SELECT id, username, role FROM users').fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/users/<int:id>', methods=['PUT', 'DELETE'])
def update_user(id):
    db = get_db()
    if request.method == 'PUT': db.execute('UPDATE users SET role = ? WHERE id = ?', (request.json['role'], id))
    else: db.execute('DELETE FROM users WHERE id = ?', (id,))
    db.commit(); db.close(); return jsonify({"success": True})

# --- MONITORING & OPERATIONS ---

@app.route('/api/monitoring/vehicles')
def monitoring_vehicles():
    db = get_db()
    q = '''SELECT v.id, v.registration_no, v.type, v.capacity, v.mileage, COUNT(s.id) as trip_count 
           FROM vehicles v LEFT JOIN schedules s ON v.id = s.vehicle_id GROUP BY v.id'''
    items = db.execute(q).fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/operations/today')
def operations_today():
    db = get_db()
    q = '''SELECT s.id, s.status, s.departure_time, r.route_name, v.registration_no, d.name as driver_name
           FROM schedules s 
           JOIN routes r ON s.route_id = r.id 
           JOIN vehicles v ON s.vehicle_id = v.id 
           JOIN drivers d ON s.driver_id = d.id
           WHERE date(s.departure_time) = date('now')'''
    items = db.execute(q).fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/operations/status/<int:id>', methods=['POST'])
def op_status(id):
    db = get_db()
    db.execute('UPDATE schedules SET status = ? WHERE id = ?', (request.json['status'], id))
    db.commit(); db.close(); return jsonify({"success": True})

# --- SCHEDULES & TIMETABLES ---

@app.route('/api/schedules/check', methods=['POST'])
def check_schedule():
    d = request.json
    db = get_db()
    time = d['departure_time']
    vid = d['vehicle_id']
    did = d['driver_id']
    
    conflict = db.execute('SELECT id FROM schedules WHERE vehicle_id=? AND departure_time=?', (vid, time)).fetchone()
    if conflict:
        db.close()
        return jsonify({"conflict": True, "message": "Vehicle already booked at this exact time."})
    
    conflict = db.execute('SELECT id FROM schedules WHERE driver_id=? AND departure_time=?', (did, time)).fetchone()
    if conflict:
        db.close()
        return jsonify({"conflict": True, "message": "Driver already booked at this exact time."})
        
    db.close()
    return jsonify({"conflict": False})

@app.route('/api/schedules', methods=['GET', 'POST'])
def api_schedules():
    db = get_db()
    if request.method == 'POST':
        d = request.json
        db.execute('INSERT INTO schedules (route_id, vehicle_id, driver_id, departure_time, recurrence) VALUES (?,?,?,?,?)', 
                   (d['route_id'], d['vehicle_id'], d['driver_id'], d['departure_time'], d.get('recurrence', 'Once')))
        db.commit(); db.close(); return jsonify({"success": True})
    q = '''SELECT s.id, s.departure_time, s.recurrence, s.status, r.route_name, v.registration_no, d.name as driver_name 
           FROM schedules s JOIN routes r ON s.route_id = r.id JOIN vehicles v ON s.vehicle_id = v.id JOIN drivers d ON s.driver_id = d.id'''
    items = db.execute(q).fetchall(); db.close(); return jsonify([dict(i) for i in items])

# --- REPORTS ---

@app.route('/api/reports/summary')
def reports_summary():
    db = get_db()
    fc_res = db.execute("SELECT SUM(cost) FROM fuel_logs WHERE status='Approved'").fetchone()[0]
    mc_res = db.execute("SELECT SUM(cost) FROM maintenance_logs").fetchone()[0]
    tot_trips = db.execute("SELECT COUNT(*) FROM schedules").fetchone()[0]
    comp_trips = db.execute("SELECT COUNT(*) FROM schedules WHERE status='Completed'").fetchone()[0]
    liters_res = db.execute("SELECT SUM(liters) FROM fuel_logs WHERE status='Approved'").fetchone()[0]
    
    fc = fc_res if fc_res else 0
    mc = mc_res if mc_res else 0
    liters = liters_res if liters_res else 0
    
    rate = (comp_trips / tot_trips * 100) if tot_trips > 0 else 0
    
    db.close()
    return jsonify({
        "total_fuel_cost": fc, 
        "total_maint_cost": mc, 
        "total_trips": tot_trips,
        "completed_trips": comp_trips,
        "completion_rate": round(rate, 1),
        "total_liters": liters
    })

# --- ROUTES ---

@app.route('/api/routes', methods=['GET', 'POST'])
def api_routes():
    db = get_db()
    if request.method == 'POST':
        d = request.json
        db.execute('INSERT INTO routes (route_name, start_point, end_point, distance_km, path_geometry, stops) VALUES (?,?,?,?,?,?)', 
                   (d['route_name'], d['start_point'], d['end_point'], d['distance_km'], d['path_geometry'], d['stops']))
        db.commit(); db.close(); return jsonify({"success": True})
    items = db.execute('SELECT * FROM routes').fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/routes/<int:id>')
def api_route_detail(id):
    db = get_db(); item = db.execute('SELECT * FROM routes WHERE id=?', (id,)).fetchone(); db.close(); return jsonify(dict(item))

# --- VEHICLES ---

@app.route('/api/vehicles', methods=['GET', 'POST'])
def api_vehicles():
    db = get_db()
    if request.method == 'POST':
        d = request.json
        db.execute('INSERT INTO vehicles (registration_no, type, capacity, mileage) VALUES (?,?,?,?)', (d['registration_no'], d['type'], d['capacity'], d.get('mileage',0)))
        db.commit(); db.close(); return jsonify({"success": True})
    items = db.execute('SELECT * FROM vehicles').fetchall(); db.close(); return jsonify([dict(i) for i in items])

# --- DRIVERS ---

@app.route('/api/drivers', methods=['GET', 'POST'])
def api_drivers():
    db = get_db()
    if request.method == 'POST':
        d = request.json
        db.execute('INSERT INTO drivers (name, license_no, license_expiry) VALUES (?,?,?)', (d['name'], d['license_no'], d.get('license_expiry', '')))
        db.commit(); db.close(); return jsonify({"success": True})
    items = db.execute('SELECT * FROM drivers').fetchall(); db.close(); return jsonify([dict(i) for i in items])

# --- FUEL MANAGEMENT ---

@app.route('/api/fuel', methods=['GET', 'POST'])
def api_fuel():
    db = get_db()
    if request.method == 'POST':
        d = request.json; db.execute('INSERT INTO fuel_logs (vehicle_id, date, liters, cost, status) VALUES (?,?,?,?,?)', (d['vehicle_id'], d['date'], d['liters'], d['cost'], 'Pending')); db.commit(); db.close(); return jsonify({"success": True})
    q = 'SELECT f.id, f.liters, f.cost, f.status, v.registration_no FROM fuel_logs f JOIN vehicles v ON f.vehicle_id = v.id'; items = db.execute(q).fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/fuel/pending')
def pending_fuel():
    db = get_db(); items = db.execute('SELECT f.id, f.liters, v.registration_no FROM fuel_logs f JOIN vehicles v ON f.vehicle_id = v.id WHERE f.status="Pending"').fetchall(); db.close(); return jsonify([dict(i) for i in items])

@app.route('/api/fuel/approve/<int:id>', methods=['POST'])
def approve_fuel(id):
    db = get_db(); db.execute('UPDATE fuel_logs SET status="Approved" WHERE id=?', (id,)); db.commit(); db.close(); return jsonify({"success": True})

@app.route('/api/fuel/reject/<int:id>', methods=['POST'])
def reject_fuel(id):
    db = get_db(); db.execute('UPDATE fuel_logs SET status="Rejected" WHERE id=?', (id,)); db.commit(); db.close(); return jsonify({"success": True})

# --- MAINTENANCE ---

@app.route('/api/maintenance', methods=['GET', 'POST'])
def api_maintenance():
    db = get_db()
    if request.method == 'POST':
        d = request.json; db.execute('INSERT INTO maintenance_logs (vehicle_id, type, description, cost) VALUES (?,?,?,?)', (d['vehicle_id'], d['type'], d['description'], d['cost'])); db.commit(); db.close(); return jsonify({"success": True})
    q = 'SELECT m.id, m.type, m.cost, v.registration_no FROM maintenance_logs m JOIN vehicles v ON m.vehicle_id = v.id'; items = db.execute(q).fetchall(); db.close(); return jsonify([dict(i) for i in items])

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
