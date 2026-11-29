# =============================================================================
# קובץ:  code/app/tests/test_app.py
# מה:    בדיקות יחידה (unit tests) לאפליקציה, עם pytest.
# למה:   Jenkins מריץ אותן בכל build. אם בדיקה נכשלת, ה-pipeline נעצר
#        וה-image לא נבנה ולא נפרס. ככה באג לא מגיע לשרת.
# איך:   הבדיקות לא צריכות DB אמיתי – הן בודקות רק נתיבים שלא נוגעים ב-DB.
#        מריצים מקומית מתוך התיקייה code/app:   python -m pytest -q
# למלא:  כלום.
# =============================================================================

import pytest

from app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_create_item_without_name_returns_400(client):
    response = client.post("/api/items", json={})
    assert response.status_code == 400


def test_create_item_with_long_name_returns_400(client):
    response = client.post("/api/items", json={"name": "x" * 201})
    assert response.status_code == 400


def test_metrics_endpoint_exposes_request_counter(client):
    client.get("/health")  # בקשה אחת כדי שהמונה יעלה
    response = client.get("/metrics")
    assert response.status_code == 200
    assert b"app_requests_total" in response.data
