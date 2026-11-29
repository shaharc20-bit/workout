# =============================================================================
# קובץ:  code/app/app.py
# מה:    האפליקציה עצמה: API קטן ב-Flask ששומר "פריטים" ב-PostgreSQL.
#        נתיבים:
#          GET  /health      – האם התהליך חי (ל-livenessProbe של Kubernetes)
#          GET  /ready       – האם מוכן לקבל תעבורה, כולל חיבור ל-DB
#                              (ל-readinessProbe)
#          GET  /api/items   – רשימת כל הפריטים
#          POST /api/items   – הוספת פריט. גוף הבקשה: {"name": "..."}
#          GET  /metrics     – מטריקות בפורמט של Prometheus
# למה:   זו האפליקציה שכל ה-CI/CD נבנה סביבה: Jenkins בודק ובונה אותה,
#        Argo CD פורס אותה, ו-Prometheus מנטר אותה.
# למלא:  כלום! אין פה שום פורט, סיסמה או כתובת.
#        כל ההגדרות מגיעות ממשתני סביבה (os.environ), שמגיעים מ:
#          - בהרצה מקומית:   הקובץ .env (דרך docker-compose)
#          - ב-Kubernetes:   ConfigMap (הגדרות) ו-Secret (סיסמאות)
#        ככה אותו קוד בדיוק רץ בכל סביבה. זה עיקרון מרכזי ב-DevOps.
# =============================================================================

import os
import time

import psycopg
from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

# -----------------------------------------------------------------------------
# הגדרות ממשתני סביבה
# -----------------------------------------------------------------------------
# הגדרה – מ-ConfigMap:
DB_HOST = os.environ.get("DB_HOST", "localhost")  # הגדרה – שם השרת של ה-DB
DB_PORT = os.environ.get("DB_PORT", "5432")  # פורט – הפורט של ה-DB
DB_NAME = os.environ.get("DB_NAME", "app")  # הגדרה – שם מסד הנתונים
# סודות – מ-Secret (אין ברירת מחדל: בלי Secret האפליקציה לא תתחבר ל-DB):
DB_USER = os.environ.get("DB_USER", "")  # שם משתמש – של ה-DB
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")  # סיסמה – של ה-DB

app = Flask(__name__)

# -----------------------------------------------------------------------------
# מטריקות ל-Prometheus
#   Counter   = מונה שרק עולה (כמה בקשות היו)
#   Histogram = התפלגות של זמנים (כמה זמן לקחה כל בקשה)
# השמות האלה מופיעים בשאילתות של הדשבורד ב-Grafana ובהתראות.
# -----------------------------------------------------------------------------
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
    # לא סופרים את /metrics עצמו, כדי ש-Prometheus לא ימדוד את עצמו
    if request.path != "/metrics":
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        REQUESTS.labels(request.method, endpoint, response.status_code).inc()
        LATENCY.labels(endpoint).observe(time.perf_counter() - g.start_time)
    return response


# -----------------------------------------------------------------------------
# מסד הנתונים
# -----------------------------------------------------------------------------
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
    """יוצר את הטבלה בפעם הראשונה (אם היא לא קיימת)."""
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


# -----------------------------------------------------------------------------
# נתיבים (Routes)
# -----------------------------------------------------------------------------
@app.get("/health")
def health():
    # בכוונה לא בודק DB: אם ה-DB נפל, לא רוצים ש-Kubernetes יהרוג את ה-Pod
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


# הרצה ישירה לפיתוח בלבד (python app.py). בקונטיינר מריצים עם gunicorn.
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("APP_PORT", "5000")))
