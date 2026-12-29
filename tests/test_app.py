"""Tests covering authentication, registration, duplicate attendance, and CSV export."""

import csv
import io

from fastapi.testclient import TestClient

import app.config as config
from tests.conftest import get_csrf_and_login, make_descriptor


def test_health_is_public(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_protected_routes_require_login(client: TestClient):
    assert client.get("/").status_code == 303
    assert client.get("/").headers["location"] == "/login"
    assert client.get("/api/students").status_code == 401
    assert client.get("/api/reports").status_code == 401
    assert client.get("/api/reports/export").status_code == 401


def test_login_invalid_and_valid(client: TestClient):
    bad_resp, _ = get_csrf_and_login(client, username="testadmin", password="wrong")
    assert bad_resp.status_code == 401
    assert "Invalid username or password" in bad_resp.text

    good_resp, _ = get_csrf_and_login(client)
    assert good_resp.status_code == 303
    assert good_resp.headers["location"] == "/"

    dash = client.get("/")
    assert dash.status_code == 200
    assert "Dashboard" in dash.text


def test_csrf_required_on_mutations(client: TestClient):
    get_csrf_and_login(client)
    resp = client.post(
        "/api/students",
        json={
            "roll_no": "MCA001",
            "name": "No CSRF",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": make_descriptor(0.1),
        },
    )
    assert resp.status_code == 403


def test_register_student_validation_and_duplicates(client: TestClient):
    _, csrf = get_csrf_and_login(client)
    headers = {config.CSRF_HEADER_NAME: csrf}

    # Reject descriptor with invalid length (!= 128).
    bad_len = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "MCA100",
            "name": "Bad Vector",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": [0.1, 0.2, 0.3],
        },
    )
    assert bad_len.status_code == 422

    # Valid registration.
    desc_a = make_descriptor(0.0)
    ok_resp = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "mca2025001",
            "name": "Aarav Sharma",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": desc_a,
        },
    )
    assert ok_resp.status_code == 201
    created = ok_resp.json()
    assert created["roll_no"] == "MCA2025001"

    # Reject duplicate roll number.
    dup_roll = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "MCA2025001",
            "name": "Duplicate Roll",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": make_descriptor(2.0),
        },
    )
    assert dup_roll.status_code == 409

    # Reject duplicate face (Euclidean distance < 0.5).
    nearly_same_desc = [v + 0.01 for v in desc_a]
    dup_face = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "MCA2025002",
            "name": "Same Face Person",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": nearly_same_desc,
        },
    )
    assert dup_face.status_code == 409
    assert "matches an already registered student" in dup_face.json()["detail"]


def test_duplicate_attendance_is_prevented(client: TestClient):
    _, csrf = get_csrf_and_login(client)
    headers = {config.CSRF_HEADER_NAME: csrf}

    stu = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "MCA2025010",
            "name": "Diya Nair",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": make_descriptor(1.0),
        },
    ).json()

    first = client.post(
        "/api/attendance/mark",
        headers=headers,
        json={"student_id": stu["id"], "subject": "Cloud Computing", "distance": 0.31},
    )
    assert first.status_code == 200
    assert first.json()["status"] == "marked"

    second = client.post(
        "/api/attendance/mark",
        headers=headers,
        json={"student_id": stu["id"], "subject": "Cloud Computing", "distance": 0.29},
    )
    assert second.status_code == 200
    assert second.json()["status"] == "already_marked"

    # Different subject on the same day is allowed.
    other_subject = client.post(
        "/api/attendance/mark",
        headers=headers,
        json={"student_id": stu["id"], "subject": "Machine Learning", "distance": 0.33},
    )
    assert other_subject.status_code == 200
    assert other_subject.json()["status"] == "marked"

    # Verify report counts 2 distinct (date, subject) classes.
    report = client.get("/api/reports").json()
    assert report["total_classes"] == 2
    assert len(report["daily_log"]) == 2
    assert report["student_summary"][0]["percentage"] == 100.0


def test_csv_export_filters_and_formula_injection(client: TestClient):
    _, csrf = get_csrf_and_login(client)
    headers = {config.CSRF_HEADER_NAME: csrf}

    stu = client.post(
        "/api/students",
        headers=headers,
        json={
            "roll_no": "MCA2025020",
            "name": "=CMD|' /C calc'!A0",
            "department": "MCA",
            "semester": 3,
            "face_descriptor": make_descriptor(3.0),
        },
    ).json()

    client.post(
        "/api/attendance/mark",
        headers=headers,
        json={"student_id": stu["id"], "subject": "Data Science", "distance": 0.25},
    )
    client.post(
        "/api/attendance/mark",
        headers=headers,
        json={"student_id": stu["id"], "subject": "Web Security", "distance": 0.28},
    )

    csv_resp = client.get("/api/reports/export?subject=Data+Science")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]

    rows = list(csv.reader(io.StringIO(csv_resp.text)))
    assert len(rows) == 2  # Header + 1 filtered row
    assert rows[1][6] == "Data Science"
    # Leading '=' must be neutralized with a single quote to prevent formula injection.
    assert rows[1][3].startswith("'=")
