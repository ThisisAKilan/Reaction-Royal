"""End-to-end API gameplay, automatic progression, late joining, and DB persistence tests."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models.game import Match, PlayerRoundResult, Round
from app.services import match_service
from app.utils.time import utc_now


async def wait_for_round(client, room_id, after_round=0):
    for _ in range(300):
        response = await client.get(f"/api/rooms/{room_id}")
        active = response.json().get("active_round")
        if active and active["round_number"] > after_round and active["status"] == "ACTIVE":
            return active
        await asyncio.sleep(0.01)
    raise AssertionError(f"Round after {after_round} did not start automatically")


@pytest.mark.asyncio
async def test_full_gameplay_rules_colour_number_mismatch_and_duplicates(client, test_db_engine):
    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, htok = room["room_id"], room["host_token"]

    p1 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Alice"})).json()
    p2 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Bob"})).json()
    p3 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Charlie"})).json()

    # Unauthorized start rejected
    unauth = await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": "wrong-token"})
    assert unauth.status_code == 403
    player_start = await client.post(
        f"/api/rooms/{rid}/start",
        headers={"X-Host-Token": p1["session_token"]},
    )
    player_end = await client.post(
        f"/api/rooms/{rid}/end",
        headers={"X-Host-Token": p1["session_token"]},
    )
    player_host_view = await client.get(
        f"/api/rooms/{rid}",
        headers={"X-Host-Token": p1["session_token"]},
    )
    assert player_start.status_code == 403
    assert player_end.status_code == 403
    assert player_host_view.status_code == 403

    started = await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})
    assert started.status_code == 200
    assert started.json()["duration_minutes"] == 1
    assert started.json()["deadline_at"]
    await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})
    r1 = await wait_for_round(client, rid)
    assert len(r1["grid_data"]) == 40
    target_num = r1["target_number"]
    target_col = r1["target_colour"]

    # Late joiner joins mid-round -> ineligible for round 1
    late = (await client.post(f"/api/rooms/{rid}/join", json={"username": "LateDana"})).json()
    assert late["waiting_for_next_round"] is True
    assert late["eligible_for_current_round"] is False

    late_submit = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r1["round_id"], "button_id": r1["grid_data"][0]["button_id"], "client_reaction_ms": 180},
        headers={"X-Player-Token": late["session_token"]},
    )
    assert late_submit.status_code == 403

    # Find exact target button and a wrong button (prefer same number different colour or same colour different number)
    target_btn = next(
        b for b in r1["grid_data"] if b["number"] == target_num and b["colour"] == target_col
    )
    wrong_btn = next(
        (b for b in r1["grid_data"] if b["button_id"] != target_btn["button_id"] and (b["number"] == target_num or b["colour"] == target_col)),
        next(b for b in r1["grid_data"] if b["button_id"] != target_btn["button_id"]),
    )

    # Alice submits correct answer at 140ms -> +100
    s1 = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r1["round_id"], "button_id": target_btn["button_id"], "client_reaction_ms": 140},
        headers={"X-Player-Token": p1["session_token"]},
    )
    assert s1.status_code == 200
    assert s1.json()["result_status"] == "CORRECT"
    assert s1.json()["points"] == 100

    # Alice duplicate submission rejected
    dup1 = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r1["round_id"], "button_id": target_btn["button_id"], "client_reaction_ms": 145},
        headers={"X-Player-Token": p1["session_token"]},
    )
    assert dup1.status_code == 409

    # Bob submits wrong button -> -25 clamped to 0
    s2 = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r1["round_id"], "button_id": wrong_btn["button_id"], "client_reaction_ms": 210},
        headers={"X-Player-Token": p2["session_token"]},
    )
    assert s2.status_code == 200
    assert s2.json()["result_status"] == "WRONG"
    assert s2.json()["points"] == -25
    assert s2.json()["cumulative_score"] == 0

    # Charlie false start (negative client_reaction_ms) -> -25 clamped to 0, auto-finalizes round 1!
    s3 = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r1["round_id"], "button_id": target_btn["button_id"], "client_reaction_ms": -120},
        headers={"X-Player-Token": p3["session_token"]},
    )
    assert s3.status_code == 200
    assert s3.json()["result_status"] == "FALSE_START"
    assert s3.json()["points"] == -25

    # Round 2 starts automatically and LateDana is eligible.
    r2 = await wait_for_round(client, rid, after_round=1)
    assert late["match_player_id"] in r2["eligible_player_ids"]
    r2_target = next(
        b for b in r2["grid_data"] if b["number"] == r2["target_number"] and b["colour"] == r2["target_colour"]
    )
    s_late = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={"round_id": r2["round_id"], "button_id": r2_target["button_id"], "client_reaction_ms": 230},
        headers={"X-Player-Token": late["session_token"]},
    )
    assert s_late.status_code == 200
    assert s_late.json()["points"] == 80

    # A host stop finalizes the active round and preserves all completed scores.
    end_res = (await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": htok})).json()
    assert end_res["status"] == "FINISHED"
    assert end_res["total_rounds_completed"] == 2
    assert end_res["champion"]["username"] == "Alice"
    assert end_res["champion"]["cumulative_score"] == 100

    # Verify DB persistence directly
    async with test_db_engine() as session:
        m = (await session.execute(select(Match).where(Match.room_id == rid))).scalar_one()
        assert m.status == "FINISHED"
        rounds = (await session.execute(select(Round).where(Round.match_id == m.id).order_by(Round.round_number))).scalars().all()
        assert [r.status for r in rounds] == ["COMPLETED", "COMPLETED"]
        second_round_results = (
            await session.execute(select(PlayerRoundResult).where(PlayerRoundResult.round_id == rounds[1].id))
        ).scalars().all()
        assert len(second_round_results) == 4


@pytest.mark.asyncio
async def test_host_starts_first_round_then_rounds_progress_automatically(client):
    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, htok = room["room_id"], room["host_token"]
    player = (
        await client.post(f"/api/rooms/{rid}/join", json={"username": "FirstRoundPlayer"})
    ).json()

    started = await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})
    assert started.status_code == 200

    details = (await client.get(f"/api/rooms/{rid}")).json()
    assert details["status"] == "IN_PROGRESS"
    assert details["current_round"] == 0
    assert details["active_round"] is None

    reconnect = await client.post(
        f"/api/rooms/{rid}/reconnect",
        json={"role": "player", "token": player["session_token"]},
    )
    assert reconnect.status_code == 200
    assert reconnect.json()["room"]["active_round"] is None

    denied_start = await client.post(
        f"/api/rooms/{rid}/rounds",
        headers={"X-Host-Token": player["session_token"]},
    )
    assert denied_start.status_code == 403

    host_start = await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})
    assert host_start.status_code == 201
    active_round = host_start.json()
    details = (await client.get(f"/api/rooms/{rid}")).json()
    assert details["current_round"] == 1
    assert details["active_round"]["round_number"] == 1
    assert active_round["round_number"] == 1
    assert active_round["status"] == "ACTIVE"
    assert len(active_round["grid_data"]) == 40
    assert player["match_player_id"] in active_round["eligible_player_ids"]

    reconnect = await client.post(
        f"/api/rooms/{rid}/reconnect",
        json={"role": "player", "token": player["session_token"]},
    )
    assert reconnect.status_code == 200
    assert reconnect.json()["room"]["active_round"]["round_number"] == 1
    assert len(reconnect.json()["room"]["active_round"]["grid_data"]) == 40

    duplicate_start = await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})
    assert duplicate_start.status_code == 409
    assert (await client.get(f"/api/rooms/{rid}")).json()["current_round"] == 1
    ended = await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": htok})
    assert ended.json()["status"] == "FINISHED"


@pytest.mark.asyncio
async def test_auto_scheduler_retries_transient_round_initialization_failure(
    client, test_db_engine, monkeypatch, caplog
):
    caplog.set_level("INFO", logger="app.services.match_service")
    original_start_next_round = match_service.start_next_round
    automatic_attempts = 0

    async def fail_once_for_automatic_round(*args, **kwargs):
        nonlocal automatic_attempts
        if kwargs.get("automatic"):
            automatic_attempts += 1
            if automatic_attempts == 1:
                raise RuntimeError("temporary round initialization failure")
        return await original_start_next_round(*args, **kwargs)

    monkeypatch.setattr(match_service, "start_next_round", fail_once_for_automatic_round)

    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, host_token = room["room_id"], room["host_token"]
    player = (await client.post(f"/api/rooms/{rid}/join", json={"username": "RetryPlayer"})).json()
    await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": host_token})
    await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": host_token})

    round_one = await wait_for_round(client, rid)
    target = next(
        button
        for button in round_one["grid_data"]
        if button["number"] == round_one["target_number"]
        and button["colour"] == round_one["target_colour"]
    )
    submitted = await client.post(
        f"/api/rooms/{rid}/rounds/submit",
        json={
            "round_id": round_one["round_id"],
            "button_id": target["button_id"],
            "client_reaction_ms": 180,
        },
        headers={"X-Player-Token": player["session_token"]},
    )
    assert submitted.status_code == 200

    round_two = await wait_for_round(client, rid, after_round=1)
    assert round_two["round_number"] == 2
    assert automatic_attempts >= 2
    assert "NEXT_ROUND_FAILED" in caplog.text
    details = (await client.get(f"/api/rooms/{rid}", headers={"X-Host-Token": host_token})).json()
    assert details["current_round"] == 2
    async with test_db_engine() as db:
        match = (await db.execute(select(Match).where(Match.room_id == rid))).scalar_one()
        rounds = (await db.execute(select(Round).where(Round.match_id == match.id))).scalars().all()
        assert [round_obj.round_number for round_obj in rounds] == [1, 2]
    ended = await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": host_token})
    assert ended.json()["status"] == "FINISHED"


@pytest.mark.asyncio
async def test_match_can_progress_beyond_20_rounds_without_host_round_commands(client):
    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, htok = room["room_id"], room["host_token"]
    p1 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Runner"})).json()
    await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})
    await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})

    for idx in range(1, 22):
        rnd = await wait_for_round(client, rid, after_round=idx - 1)
        target = next(
            b for b in rnd["grid_data"] if b["number"] == rnd["target_number"] and b["colour"] == rnd["target_colour"]
        )
        await client.post(
            f"/api/rooms/{rid}/rounds/submit",
            json={"round_id": rnd["round_id"], "button_id": target["button_id"], "client_reaction_ms": 180},
            headers={"X-Player-Token": p1["session_token"]},
        )

    details = (await client.get(f"/api/rooms/{rid}")).json()
    assert details["current_round"] >= 21
    assert (await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})).status_code == 409


@pytest.mark.asyncio
async def test_active_player_api_hides_full_leaderboard_until_match_finishes(client):
    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, htok = room["room_id"], room["host_token"]
    for index in range(7):
        joined = await client.post(f"/api/rooms/{rid}/join", json={"username": f"Player{index}"})
        assert joined.status_code == 201
    await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})

    public_details = (await client.get(f"/api/rooms/{rid}")).json()
    host_details = (
        await client.get(f"/api/rooms/{rid}", headers={"X-Host-Token": htok})
    ).json()
    public_leaderboard = (await client.get(f"/api/rooms/{rid}/leaderboard")).json()
    host_leaderboard = (
        await client.get(f"/api/rooms/{rid}/leaderboard", headers={"X-Host-Token": htok})
    ).json()

    assert len(public_details["leaderboard"]) == 5
    assert len(public_leaderboard["entries"]) == 5
    assert len(host_details["leaderboard"]) == 7
    assert len(host_leaderboard["entries"]) == 7
    assert (await client.get(f"/api/rooms/{rid}/results")).status_code == 409

    await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": htok})
    final_details = (await client.get(f"/api/rooms/{rid}")).json()
    final_results = (await client.get(f"/api/rooms/{rid}/results")).json()
    assert len(final_details["leaderboard"]) == 7
    assert len(final_results["leaderboard"]) == 7


@pytest.mark.asyncio
async def test_match_deadline_automatically_finishes_match(client, test_db_engine):
    room = (await client.post("/api/rooms", json={"duration_minutes": 1})).json()
    rid, htok = room["room_id"], room["host_token"]
    await client.post(f"/api/rooms/{rid}/join", json={"username": "DeadlinePlayer"})
    await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})
    assert (await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})).status_code == 409
    await client.post(f"/api/rooms/{rid}/rounds", headers={"X-Host-Token": htok})

    async with test_db_engine() as db:
        match = (await db.execute(select(Match).where(Match.room_id == rid))).scalar_one()
        match.deadline_at = utc_now() + timedelta(seconds=0.25)
        await db.commit()

    for _ in range(200):
        state = (await client.get(f"/api/rooms/{rid}")).json()
        if state["status"] == "FINISHED":
            break
        await asyncio.sleep(0.01)
    assert state["status"] == "FINISHED"
    assert state["current_round"] == 1
    assert state["completed_rounds"] == 1
