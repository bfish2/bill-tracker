import os
import sqlite3
from contextlib import closing
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.path.join(DATA_DIR, "bills.db")

VALID_FREQUENCIES = ("monthly", "quarterly", "semi_annual", "annual")
VALID_DELIVERIES = ("", "paper_mail", "email")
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
                triggered_by_bill INTEGER NOT NULL DEFAULT 0,
                bill_delivery TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (source_id) REFERENCES payment_sources(id) ON DELETE SET NULL
            );
            """
        )
        # Safe migrations for existing databases
        columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(bills)").fetchall()
        }
        if "triggered_by_bill" not in columns:
            conn.execute(
                "ALTER TABLE bills ADD COLUMN triggered_by_bill INTEGER NOT NULL DEFAULT 0"
            )
        if "bill_delivery" not in columns:
            conn.execute(
                "ALTER TABLE bills ADD COLUMN bill_delivery TEXT NOT NULL DEFAULT ''"
            )

        # Seed default payment sources only when the table is completely empty
        count = conn.execute("SELECT COUNT(*) FROM payment_sources").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO payment_sources (name, color, sort_order) VALUES (?, ?, ?)",
                DEFAULT_SOURCES,
            )
        conn.commit()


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
    return {
        "id": row["id"],
        "name": row["name"],
        "due_day": row["due_day"],
        "frequency": freq,
        "start_month": start_m,
        "due_months": due_months_for(freq, start_m),
        "source_id": row["source_id"],
        "source_name": row["source_name"],
        "source_color": row["source_color"],
        "triggered_by_bill": bool(row["triggered_by_bill"]),
        "bill_delivery": row["bill_delivery"] or "",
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

    triggered_by_bill = 1 if bool(data.get("triggered_by_bill", False)) else 0

    bill_delivery = str(data.get("bill_delivery", "") or "").strip().lower()
    if bill_delivery not in VALID_DELIVERIES:
        return None, "Delivery method must be empty, paper_mail, or email."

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
            "triggered_by_bill": triggered_by_bill,
            "bill_delivery": bill_delivery,
            "notes": notes,
        },
        None,
    )


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/meta")
def get_meta():
    now = datetime.now()
    return jsonify(
        {
            "current_month": now.month,
            "current_year": now.year,
        }
    )


@app.route("/api/sources", methods=["GET"])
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
def delete_source(source_id):
    with closing(get_db()) as conn:
        cur = conn.execute("DELETE FROM payment_sources WHERE id = ?", (source_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Payment source not found."}), 404
    return jsonify({"deleted": True})


@app.route("/api/bills", methods=["GET"])
def list_bills():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT b.id, b.name, b.due_day, b.frequency, b.start_month,
                   b.source_id, b.triggered_by_bill, b.bill_delivery, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            ORDER BY b.due_day ASC, LOWER(b.name) ASC
            """
        ).fetchall()
    return jsonify([serialize_bill(r) for r in rows])


@app.route("/api/bills", methods=["POST"])
def create_bill():
    data = request.get_json(silent=True)
    with closing(get_db()) as conn:
        payload, err = validate_bill_payload(data, conn)
        if err:
            return jsonify({"error": err}), 400
        cur = conn.execute(
            """
            INSERT INTO bills (name, due_day, frequency, start_month, source_id, triggered_by_bill, bill_delivery, notes)
            VALUES (:name, :due_day, :frequency, :start_month, :source_id, :triggered_by_bill, :bill_delivery, :notes)
            """,
            payload,
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT b.id, b.name, b.due_day, b.frequency, b.start_month,
                   b.source_id, b.triggered_by_bill, b.bill_delivery, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            WHERE b.id = ?
            """,
            (cur.lastrowid,),
        ).fetchone()
    return jsonify(serialize_bill(row)), 201


@app.route("/api/bills/<int:bill_id>", methods=["PUT"])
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
                triggered_by_bill = :triggered_by_bill,
                bill_delivery = :bill_delivery,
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
                   b.source_id, b.triggered_by_bill, b.bill_delivery, b.notes, b.updated_at,
                   s.name AS source_name, s.color AS source_color
            FROM bills b
            LEFT JOIN payment_sources s ON s.id = b.source_id
            WHERE b.id = ?
            """,
            (bill_id,),
        ).fetchone()
    return jsonify(serialize_bill(row))


@app.route("/api/bills/<int:bill_id>", methods=["DELETE"])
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
