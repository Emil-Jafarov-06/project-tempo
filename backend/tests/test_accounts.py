import uuid

import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_register_login_and_me():
    client = APIClient()

    register_resp = client.post(
        "/api/auth/register/",
        {
            "email": "ali@example.com",
            "password": "strongpassword123",
            "name": "Ali",
            "timezone": "Asia/Baku",
        },
        format="json",
    )
    assert register_resp.status_code == 201
    body = register_resp.json()
    assert uuid.UUID(body["user"]["id"])
    assert body["user"]["email"] == "ali@example.com"
    assert body["profile"]["timezone"] == "Asia/Baku"
    assert body["profile"]["work_hours"] == {"start": "09:00", "end": "18:00"}
    assert "access" in body["tokens"]
    assert "refresh" in body["tokens"]

    # Duplicate email fails
    dup_resp = client.post(
        "/api/auth/register/",
        {"email": "ALI@example.com", "password": "strongpassword123"},
        format="json",
    )
    assert dup_resp.status_code == 400

    # Login returns tokens
    login_resp = client.post(
        "/api/auth/login/",
        {"email": "ali@example.com", "password": "strongpassword123"},
        format="json",
    )
    assert login_resp.status_code == 200
    access = login_resp.json()["access"]

    # /api/auth/me/ requires auth
    assert client.get("/api/auth/me/").status_code == 401

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me_resp = client.get("/api/auth/me/")
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == "ali@example.com"


@pytest.mark.django_db
def test_profile_get_patch_and_validation():
    client = APIClient()
    reg = client.post(
        "/api/auth/register/",
        {"email": "planner@example.com", "password": "strongpassword123"},
        format="json",
    )
    access = reg.json()["tokens"]["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    patch_resp = client.patch(
        "/api/profile/",
        {
            "timezone": "Europe/London",
            "language": "en",
            "work_hours": {"start": "08:30", "end": "17:30"},
            "break_minutes": 15,
            "goals": ["Finish CSCI 3509 project", "Gym 3x/week"],
        },
        format="json",
    )
    assert patch_resp.status_code == 200
    data = patch_resp.json()
    assert data["timezone"] == "Europe/London"
    assert data["work_hours"] == {"start": "08:30", "end": "17:30"}
    assert data["break_minutes"] == 15
    assert data["goals"] == ["Finish CSCI 3509 project", "Gym 3x/week"]

    # Invalid timezone
    bad_tz = client.patch("/api/profile/", {"timezone": "Mars/Olympus"}, format="json")
    assert bad_tz.status_code == 400

    # Invalid work hours (end <= start)
    bad_hours = client.patch(
        "/api/profile/",
        {"work_hours": {"start": "18:00", "end": "09:00"}},
        format="json",
    )
    assert bad_hours.status_code == 400


@pytest.mark.django_db
def test_account_settings_password_and_avatar(tmp_path, settings):
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MEDIA_ROOT = tmp_path

    client = APIClient()
    reg = client.post(
        "/api/auth/register/",
        {"email": "user@example.com", "password": "oldpassword123", "name": "Old Name"},
        format="json",
    )
    access = reg.json()["tokens"]["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    # Update website UI language & theme (should NOT change AI profile.language)
    patch_acc = client.patch(
        "/api/account/",
        {"name": "Ali M", "ui_language": "az", "theme": "emerald:dark"},
        format="json",
    )
    assert patch_acc.status_code == 200
    assert patch_acc.json()["name"] == "Ali M"
    assert patch_acc.json()["ui_language"] == "az"
    assert patch_acc.json()["theme"] == "emerald:dark"
    assert client.get("/api/profile/").json()["language"] == "en"

    # Change password: wrong current password rejected
    bad_pw = client.post(
        "/api/account/password/",
        {"current_password": "wrongpassword", "new_password": "newpassword123"},
        format="json",
    )
    assert bad_pw.status_code == 400

    # Change password: valid
    ok_pw = client.post(
        "/api/account/password/",
        {"current_password": "oldpassword123", "new_password": "newpassword123"},
        format="json",
    )
    assert ok_pw.status_code == 200

    # Login works with new password
    login_new = client.post(
        "/api/auth/login/",
        {"email": "user@example.com", "password": "newpassword123"},
        format="json",
    )
    assert login_new.status_code == 200

    # Upload invalid file rejected
    bad_file = SimpleUploadedFile("notes.txt", b"not an image", content_type="text/plain")
    bad_upload = client.post("/api/account/avatar/", {"avatar": bad_file}, format="multipart")
    assert bad_upload.status_code == 400

    # Upload valid PNG accepted
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    good_file = SimpleUploadedFile("avatar.png", png_bytes, content_type="image/png")
    ok_upload = client.post("/api/account/avatar/", {"avatar": good_file}, format="multipart")
    assert ok_upload.status_code == 200
    assert ok_upload.json()["avatar_url"] is not None

    # Delete avatar removes it
    del_resp = client.delete("/api/account/avatar/")
    assert del_resp.status_code == 200
    assert del_resp.json()["avatar_url"] is None


@pytest.mark.django_db
def test_demo_login_seeds_presentation_data():
    client = APIClient()
    res = client.post("/api/auth/demo/", {"reset": True}, format="json")
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["email"] == "demo@tempo.app"
    assert body["profile"]["timezone"] == "Asia/Baku"
    assert len(body["profile"]["goals"]) == 3
    assert "access" in body["tokens"]

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {body['tokens']['access']}")
    assert len(client.get("/api/tasks/").json()) == 4
    insights = client.get("/api/insights/").json()
    assert insights["sample_size"] == 22
    assert insights["ai_ready"] is True
