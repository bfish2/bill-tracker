import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, make_response, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.path.join(DATA_DIR, "bills.db")

PAIR_TOKEN = os.environ.get("PAIR_TOKEN", "").strip()
COOKIE_NAME = "bill_tracker_device"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365 * 5  # 5 years

VALID_FREQUENCIES = ("monthly", "quarterly", "semi_annual", "annual")
DEFAULT_SOURCES = [
    ("Checking", "#2563eb", 1),
    ("Chase Sapphire Reserve", "#4f46e5", 2),
    ("Verizon Visa Card (Synchrony)", "#dc2626", 3),
    ("Auto-Pay", "#059669", 4),
    ("Manually in Quicken", "#d97706", 5),
]

app = Flask(__name__, static_folder="static", static_url_path="/static")


def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with closing(get_db()) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS payment_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                color TEXT NOT NULL DEFAULT '#64748b',
                sort_order INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS bills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                due_day INTEGER NOT NULL CHECK (due_day >= 1 AND due_day <= 31),
                frequency TEXT NOT NULL CHECK (frequency IN ('monthly', 'quarterly', 'semi_annual', 'annual')),
                start_month INTEGER NOT NULL DEFAULT 1 CHECK (start_month >= 1 AND start_month <= 12),
                source_id INTEGER,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (source_id) REFERENCES payment_sources(id) ON DELETE SET NULL
            );
            """
        )
        # Seed default payment sources only when the table is completely empty
        count = conn.execute("SELECT COUNT(*) FROM payment_sources").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO payment_sources (name, color, sort_order) VALUES (?, ?, ?)",
                DEFAULT_SOURCES,
            )
        conn.commit()


def expected_cookie_value():
    if not PAIR_TOKEN:
        return ""
    return hmac.new(
        PAIR_TOKEN.encode("utf-8"),
        b"bill-tracker-paired-device-v1",
        hashlib.sha256,
    ).hexdigest()


def is_https_request():
    proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
    if proto:
        return proto == "https"
    return request.is_secure


def is_device_paired():
    if not PAIR_TOKEN:
        return True
    token = request.cookies.get(COOKIE_NAME, "")
    if not token:
        return False
    return secrets.compare_digest(token, expected_cookie_value())


def unauthorized_response():
    if request.path.startswith("/api/"):
        return jsonify({"error": "Device not paired. Open your one-time pairing link first."}), 403
    html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Device Not Paired</title>
  <style>
    :root { color-scheme: light dark; font-family: system-ui, -apple-system, sans-serif; }
    body {
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      padding: 24px; background: #f8fafc; color: #0f172a;
    }
    @media (prefers-color-scheme: dark) {
      body { background: #0f172a; color: #e2e8f0; }
      .card { background: #1e293b !important; border-color: #334155 !important; }
    }
    .card {
      max-width: 420px; width: 100%; background: #fff; border: 1px solid #e2e8f0;
      border-radius: 16px; padding: 28px; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
      text-align: center;
    }
    h1 { font-size: 1.25rem; margin: 0 0 8px; }
    p { font-size: 0.95rem; line-height: 1.5; margin: 0; opacity: 0.8; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Device Not Paired</h1>
    <p>This bill schedule is only available on paired household devices. Open your one-time pairing link once in this browser to get access.</p>
  </div>
</body>
</html>"""
    resp = make_response(html, 403)
    resp.headers["Content-Type"] = "text/html; charset=utf-8"
    return resp


def require_paired(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not is_device_paired():
            return unauthorized_response()
        return view_func(*args, **kwargs)

    return wrapped


def is_due_in_month(frequency, start_month, month):
    if frequency == "monthly":
        return True
    diff = (month - start_month) % 12
    if frequency == "quarterly":
        return diff % 3 == 0
    if frequency == "semi_annual":
        return diff % 6 == 0
    if frequency == "annual":
        return diff == 0
    return False


def due_months_for(frequency, start_month):
    return [m for m in range(1, 13) if is_due_in_month(frequency, start_month, m)]


def serialize_bill(row):
    freq = row["frequency"]
    start_m = row["start_month"]
    current_month = datetime.now().month
    return {
        "id": row["id"],
        "name": row["name"],
        "due_day": row["due_day"],
        "frequency": freq,
        "start_month": start_m,
        "due_months": due_months_for(freq, start_m),
        "is_this_month": is_due_in_month(freq, start_m, current_month),
        "source_id": row["source_id"],
        "source_name": row["source_name"],
        "source_color": row["source_color"],
        "notes": row["notes"],
        "updated_at": row["updated_at"],
    }


def validate_color(color):
    if not isinstance(color, str):
        return "#64748b"
    c = color.strip()
    if len(c) == 7 and c.startswith("#") and all(ch in "0123456789abcdefABCDEF" for ch in c[1:]):
        return c.lower()
    return "#64748b"


def validate_bill_payload(data, conn):
    if not isinstance(data, dict):
        return None, "Invalid JSON payload."

    name = str(data.get("name", "")).strip()
    if not name:
        return None, "Bill name is required."
    if len(name) > 120:
        return None, "Bill name must be 120 characters or fewer."

    try:
        due_day = int(data.get("due_day"))
    except (TypeError, ValueError):
        return None, "Due day must be a number between 1 and 31."
    if due_day < 1 or due_day > 31:
        return None, "Due day must be between 1 and 31."

    frequency = str(data.get("frequency", "monthly")).strip().lower()
    if frequency not in VALID_FREQUENCIES:
        return None, "Frequency must be monthly, quarterly, semi_annual, or annual."

    if frequency == "monthly":
        start_month = 1
    else:
        try:
            start_month = int(data.get("start_month", 1))
        except (TypeError, ValueError):
            return None, "Start month must be between 1 and 12."
        if start_month < 1 or start_month > 12:
            return None, "Start month must be between 1 and 12."

    raw_source_id = data.get("source_id")
    source_id = None
    if raw_source_id not in (None, "", 0, "0"):
        try:
            source_id = int(raw_source_id)
        except (TypeError, ValueError):
            return None, "Invalid payment source."
        exists = conn.execute(
            "SELECT id FROM payment_sources WHERE id = ?", (source_id,)
        ).fetchone()
        if not exists:
            return None, "Selected payment source was not found."

    notes = str(data.get("notes", "")).strip()
    if len(notes) > 500:
        return None, "Notes must be 500 characters or fewer."

    return (
        {
            "name": name,
            "due_day": due_day,
            "frequency": frequency,
            "start_month": start_month,
            "source_id": source_id,
            "notes": notes,
        },
        None,
    )


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/pair/<token>")
def pair_device(token):
    if not PAIR_TOKEN:
        resp = make_response("", 302)
        resp.headers["Location"] = "/"
        return resp

    if not secrets.compare_digest(token.strip(), PAIR_TOKEN):
        return unauthorized_response()

    resp = make_response("", 302)
    resp.headers["Location"] = "/"
    resp.set_cookie(
        COOKIE_NAME,
        expected_cookie_value(),
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=is_https_request(),
        path="/",
    )
    return resp


@app.route("/")
@require_paired
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/meta")
@require_paired
def get_meta():
    now = datetime.now()
    return jsonify(
        {
            "current_month": now.month,
            "current_year": now.year,
            "pairing_enabled": bool(PAIR_TOKEN),
        }
    )


@app.route("/api/sources", methods=["GET"])
@require_paired
def list_sources():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.name, s.color, s.sort_order,
                   COUNT(b.id) AS bill_count
            FROM payment_sources s
            LEFT JOIN bills b ON b.source_id = s.id
            GROUP BY s.id
            ORDER BY s.sort_order ASC, LOWER(s.name) ASC
            """
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/sources", methods=["POST"])
@require_paired
def create_source():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"error": "Source name is required."}), 400
    if len(name) > 80:
        return jsonify({"error": "Source name must be 80 characters or fewer."}), 400
    color = validate_color(data.get("color", "#64748b"))

    with closing(get_db()) as conn:
        max_order = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM payment_sources"
        ).fetchone()[0]
        try:
            cur = conn.execute(
                "INSERT INTO payment_sources (name, color, sort_order) VALUES (?, ?, ?)",
                (name, color, max_order + 1),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "A payment source with that name already exists."}), 409

        row = conn.execute(
            "SELECT id, name, color, sort_order, 0 AS bill_count FROM payment_sources WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return jsonify(dict(row)), 201


@app.route("/api/sources/<int:source_id>", methods=["PUT"])
@require_paired
def update_source(source_id):
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"error": "Source name is required."}), 400
    if len(name) > 80:
        return jsonify({"error": "Source name must be 80 characters or fewer."}), 400
    color = validate_color(data.get("color", "#64748b"))

    with closing(get_db()) as conn:
        exists = conn.execute(
            "SELECT id FROM payment_sources WHERE id = ?", (source_id,)
        ).fetchone()
        if not exists:
            return jsonify({"error": "Payment source not found."}), 404
        try:
            conn.execute(
                "UPDATE payment_sources SET name = ?, color = ? WHERE id = ?",
                (name, color, source_id),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "A payment source with that name already exists."}), 409

        row = conn.execute(
            """
            SELECT s.id, s.name, s.color, s.sort_order, COUNT(b.id) AS bill_count
            FROM payment_sources s
            LEFT JOIN bills b ON b.source_id = s.id
            WHERE s.id = ?
            GROUP BY s.id
            """,
            (source_id,),
        ).fetchone()
    return jsonify(dict(row))


@app.route("/api/sources/<int:source_id>", methods=["DELETE"])
@require_paired
def delete_source(source_id):
    with closing(get_db()) as conn:
        cur = conn.execute("DELETE FROM payment_sources WHERE id = ?", (source_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Payment source not found."}), 404
    return jsonify({"deleted": True})


@app.route("/api/bills", methods=["GET"])
@require_paired
def list_bills():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT b.id, b.name, b.due_day, b.frequency, b.start_month,
                   b.source_id, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            ORDER BY b.due_day ASC, LOWER(b.name) ASC
            """
        ).fetchall()
    return jsonify([serialize_bill(r) for r in rows])


@app.route("/api/bills", methods=["POST"])
@require_paired
def create_bill():
    data = request.get_json(silent=True)
    with closing(get_db()) as conn:
        payload, err = validate_bill_payload(data, conn)
        if err:
            return jsonify({"error": err}), 400
        cur = conn.execute(
            """
            INSERT INTO bills (name, due_day, frequency, start_month, source_id, notes)
            VALUES (:name, :due_day, :frequency, :start_month, :source_id, :notes)
            """,
            payload,
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT b.id, b.name, b.due_day, b.frequency, b.start_month,
                   b.source_id, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            WHERE b.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return jsonify(serialize_bill(row)), 201


@app.route("/api/bills/<int:bill_id>", methods=["PUT"])
@require_paired
def update_bill(bill_id):
    data = request.get_json(silent=True)
    with closing(get_db()) as conn:
        exists = conn.execute("SELECT id FROM bills WHERE id = ?", (bill_id,)).fetchone()
        if not exists:
            return jsonify({"error": "Bill not found."}), 404
        payload, err = validate_bill_payload(data, conn)
        if err:
            return jsonify({"error": err}), 400
        payload["id"] = bill_id
        conn.execute(
            """
            UPDATE bills
            SET name = :name,
                due_day = :due_day,
                frequency = :frequency,
                start_month = :start_month,
                source_id = :source_id,
                notes = :notes,
                updated_at = datetime('now')
            WHERE id = :id
            """,
            payload,
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT b.id, b.name, b.due_day, b.frequency, b.start_month,
                   b.source_id, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            WHERE b.id = ?
            """,
            (bill_id,),
        ).fetchone()
    return jsonify(serialize_bill(row))


@app.route("/api/bills/<int:bill_id>", methods=["DELETE"])
@require_paired
def delete_bill(bill_id):
    with closing(get_db()) as conn:
        cur = conn.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Bill not found."}), 404
    return jsonify({"deleted": True})


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port, debug=False)
