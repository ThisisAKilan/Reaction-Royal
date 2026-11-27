"""Integration tests for room creation, QR code PNG generation, joining, and sanitization."""

import pytest

from app.core.config import get_settings


@pytest.mark.asyncio
async def test_create_room_and_generate_valid_qr(client):
    r1 = await client.post("/api/rooms", json={"duration_minutes": 15})
    r2 = await client.post("/api/rooms", json={"duration_minutes": 15})
    assert r1.status_code == 201
    assert r2.status_code == 201
    d1, d2 = r1.json(), r2.json()
    assert d1["room_id"].startswith("RR-")
    assert d1["room_id"] != d2["room_id"]
    assert d1["host_token"] not in d1["joining_url"]
    assert d1["duration_minutes"] == 15
    assert d1["room_id"] in d1["joining_url"]

    qr_res = await client.get(f"/api/rooms/{d1['room_id']}/qr")
    assert qr_res.status_code == 200
    assert qr_res.headers["content-type"] == "image/png"
    assert qr_res.content[:8] == b"\x89PNG\r\n\x1a\n"
    invalid_duration = await client.post("/api/rooms", json={"duration_minutes": 121})
    assert invalid_duration.status_code == 422


@pytest.mark.asyncio
async def test_room_creation_requires_host_creation_key(client, monkeypatch):
    response = await client.post(
        "/api/rooms",
        json={"duration_minutes": 3},
        headers={"X-Host-Creation-Key": "player-session-token"},
    )
    assert response.status_code == 403
    missing_key = await client.post(
        "/api/rooms",
        json={"duration_minutes": 3},
        headers={"X-Host-Creation-Key": ""},
    )
    assert missing_key.status_code == 403

    monkeypatch.setattr(get_settings(), "host_creation_key", "")
    unconfigured = await client.post(
        "/api/rooms",
        json={"duration_minutes": 3},
    )
    assert unconfigured.status_code == 503


@pytest.mark.asyncio
async def test_player_joining_validation_and_xss_rejection(client):
    room = (await client.post("/api/rooms", json={"duration_minutes": 20})).json()
    rid = room["room_id"]

    # Empty username rejected
    empty_res = await client.post(f"/api/rooms/{rid}/join", json={"username": "   "})
    assert empty_res.status_code == 422

    # Script tag rejected
    xss_res = await client.post(f"/api/rooms/{rid}/join", json={"username": "<script>alert(1)</script>"})
    assert xss_res.status_code == 422

    # Valid player joins
    j1 = await client.post(f"/api/rooms/{rid}/join", json={"username": "CyberFox"})
    assert j1.status_code == 201
    assert j1.json()["username"] == "CyberFox"

    # Duplicate username (case-insensitive) rejected
    dup = await client.post(f"/api/rooms/{rid}/join", json={"username": "cyberfox"})
    assert dup.status_code == 409

    # Invalid room rejected
    bad_room = await client.post("/api/rooms/RR-INVALID9/join", json={"username": "Player1"})
    assert bad_room.status_code == 404


@pytest.mark.asyncio
async def test_cannot_join_finished_match(client):
    room = (await client.post("/api/rooms", json={"duration_minutes": 5})).json()
    rid, htok = room["room_id"], room["host_token"]

    end_res = await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": htok})
    assert end_res.status_code == 200

    join_after = await client.post(f"/api/rooms/{rid}/join", json={"username": "LatePlayer"})
    assert join_after.status_code == 409
