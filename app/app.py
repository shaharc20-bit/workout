import os
import time
import psycopg
from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest


DB_HOST = os.environ.get("DB_HOST", "localhost") 
DB_PORT = os.environ.get("DB_PORT", "5432")  
DB_NAME = os.environ.get("DB_NAME", "app")  

DB_USER = os.environ.get("DB_USER", "") 
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")  

app = Flask(__name__)

REQUESTS = Counter(
    "app_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
LATENCY = Histogram(
    "app_request_duration_seconds",
    "HTTP request duration in seconds",
    ["endpoint"],
)


@app.before_request
def start_timer():
    g.start_time = time.perf_counter()


@app.after_request
def record_metrics(response):
    if request.path != "/metrics":
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        REQUESTS.labels(request.method, endpoint, response.status_code).inc()
        LATENCY.labels(endpoint).observe(time.perf_counter() - g.start_time)
    return response


_table_ready = False


def get_connection():
    return psycopg.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        connect_timeout=3,
    )


def ensure_table(conn):
    global _table_ready
    if not _table_ready:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id         SERIAL PRIMARY KEY,
                name       TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        _table_ready = True

@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/ready")
def ready():
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        return jsonify(status="ready")
    except psycopg.Error:
        return jsonify(status="db unavailable"), 503


@app.get("/api/items")
def list_items():
    with get_connection() as conn:
        ensure_table(conn)
        rows = conn.execute(
            "SELECT id, name, created_at FROM items ORDER BY id DESC LIMIT 100"
        ).fetchall()
    return jsonify(
        [{"id": r[0], "name": r[1], "created_at": r[2].isoformat()} for r in rows]
    )


@app.post("/api/items")
def create_item():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify(error="field 'name' is required"), 400
    if len(name) > 200:
        return jsonify(error="name is too long (max 200)"), 400

    with get_connection() as conn:
        ensure_table(conn)
        row = conn.execute(
            "INSERT INTO items (name) VALUES (%s) RETURNING id", (name,)
        ).fetchone()
    return jsonify(id=row[0], name=name), 201


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("APP_PORT", "5000")))
