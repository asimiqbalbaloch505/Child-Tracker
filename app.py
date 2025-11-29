from flask import Flask, request, render_template, redirect, url_for, jsonify, send_from_directory
from flask import g
import sqlite3, secrets, os, datetime

# Database and file configuration
DB = 'data.db'
UPLOADS = 'uploads'
os.makedirs(UPLOADS, exist_ok=True)

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # limit uploads

def get_db():
    # Establishes connection to the SQLite database
    db = getattr(g, '_db', None)
    if db is None:
        db = g._db = sqlite3.connect(DB)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    # Creates the necessary tables if they don't exist
    db = get_db()
    db.execute('''
    CREATE TABLE IF NOT EXISTS links (
      token TEXT PRIMARY KEY,
      created_at TEXT
    )''')
    db.execute('''
    CREATE TABLE IF NOT EXISTS reports (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      token TEXT,
      lat REAL,
      lon REAL,
      accuracy REAL,
      photo_path TEXT,
      reported_at TEXT
    )''')
    db.commit()

@app.teardown_appcontext
def close_db(e=None):
    # Closes the database connection after each request
    db = getattr(g, '_db', None)
    if db is not None:
        db.close()

@app.route('/')
def index():
    return render_template('index.html')

# Create a new link
@app.route('/create', methods=['POST'])
def create():
    token = secrets.token_urlsafe(12)
    db = get_db()
    db.execute('INSERT INTO links(token, created_at) VALUES (?, ?)', (token, datetime.datetime.utcnow().isoformat()))
    db.commit()
    # IMPORTANT: The link will now show HTTPS, but the browser may force HTTP 
    # until you accept the security warning and it switches to HTTPS.
    link = url_for('report_page', token=token, _external=True) 
    return jsonify({"link": link})

# The page the client opens
@app.route('/report/<token>')
def report_page(token):
    db = get_db()
    row = db.execute('SELECT token FROM links WHERE token=?', (token,)).fetchone()
    if not row:
        return "Invalid or expired link.", 404
    return render_template('report.html', token=token)

# Endpoint to receive location data (NO PHOTO)
@app.route('/submit/<token>', methods=['POST'])
def submit(token):
    db = get_db()
    row = db.execute('SELECT token FROM links WHERE token=?', (token,)).fetchone()
    if not row:
        return jsonify({"error":"invalid token"}), 404

    try:
        data = request.json
        lat = data.get('lat')
        lon = data.get('lon')
        accuracy = data.get('accuracy')
        
        # --- CRITICAL CONSOLE LOGGING ---
        print(f"--- LOCATION RECEIVED for token {token} ---")
        print(f"Latitude: {lat}, Longitude: {lon}, Accuracy: {accuracy} meters")
        print("--- Location data successfully stored. ---")
        # --- END LOGGING ---

        photo_path = None # We are not using photo in this version

        # Insert data into the reports table
        db.execute(
            'INSERT INTO reports(token, lat, lon, accuracy, photo_path, reported_at) VALUES (?, ?, ?, ?, ?, ?)',
            (token, lat, lon, accuracy, photo_path, datetime.datetime.utcnow().isoformat())
        )
        db.commit()
        return jsonify({"status":"ok"})

    except Exception as e:
        print(f"!!! CRITICAL SERVER ERROR during submission for token {token} !!!")
        print(f"Error: {e}")
        return jsonify({"error": f"Internal server error: {str(e)}"}), 500


# Simple dashboard to view latest report for a token
@app.route('/view/<token>')
def view(token):
    db = get_db()
    # We select all columns, but 'photo_path' will be NULL in this version
    report = db.execute('SELECT * FROM reports WHERE token=? ORDER BY reported_at DESC LIMIT 1', (token,)).fetchone()
    if not report:
        return "No reports yet for this token. Share the link and wait.", 404
    return render_template('view.html', report=report)

# Route to serve static files (kept for completeness, though no photos are saved)
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOADS, filename)

if __name__ == '__main__':
    # Fix 1: Wrap init_db in app_context to avoid RuntimeError
    with app.app_context():
        init_db() 
    
    # Fix 2: Run with SSL context for HTTPS, required by modern browsers for Geolocation
    app.run(
        debug=True, 
        host='0.0.0.0', 
        port=5000, 
        ssl_context='adhoc' 
    )