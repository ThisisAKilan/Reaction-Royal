"""End-to-end API gameplay, round lifecycle, late joining, 20-round cap, and DB persistence tests."""

import pytest
from sqlalchemy import select

from app.models.game import Match, PlayerRoundResult, Round


@pytest.mark.asyncio
async def test_full_gameplay_rules_colour_number_mismatch_and_duplicates(client, test_db_engine):
    room = (await client.post("/api/rooms", json={"max_rounds": 20})).json()
    rid, htok = room["room_id"], room["host_token"]

    p1 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Alice"})).json()
    p2 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Bob"})).json()
    p3 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Charlie"})).json()

    # Unauthorized start rejected
    unauth = await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": "wrong-token"})
    assert unauth.status_code == 403

    assert (await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})).status_code == 200

    # Start Round 1 (countdown=0 so immediately ACTIVE)
    r1 = (
        await client.post(
            f"/api/rooms/{rid}/rounds?countdown_seconds=0&duration_seconds=15",
            headers={"X-Host-Token": htok},
        )
    ).json()
    assert len(r1["grid_data"]) == 30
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

    # Round 2: LateDana IS now eligible!
    r2 = (
        await client.post(
            f"/api/rooms/{rid}/rounds?countdown_seconds=0&duration_seconds=15",
            headers={"X-Host-Token": htok},
        )
    ).json()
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

    # Host ends match during active Round 2 -> Round 2 cancelled, Round 1 preserved!
    end_res = (await client.post(f"/api/rooms/{rid}/end", headers={"X-Host-Token": htok})).json()
    assert end_res["status"] == "FINISHED"
    assert end_res["total_rounds_completed"] == 1
    assert end_res["champion"]["username"] == "Alice"
    assert end_res["champion"]["cumulative_score"] == 100

    # Verify DB persistence directly
    async with test_db_engine() as session:
        m = (await session.execute(select(Match).where(Match.room_id == rid))).scalar_one()
        assert m.status == "FINISHED"
        rounds = (await session.execute(select(Round).where(Round.match_id == m.id).order_by(Round.round_number))).scalars().all()
        assert [r.status for r in rounds] == ["COMPLETED", "CANCELLED"]
        cancelled_results = (
            await session.execute(select(PlayerRoundResult).where(PlayerRoundResult.round_id == rounds[1].id))
        ).scalars().all()
        assert len(cancelled_results) == 0


@pytest.mark.asyncio
async def test_max_20_rounds_limit_enforced(client):
    room = (await client.post("/api/rooms", json={"max_rounds": 20})).json()
    rid, htok = room["room_id"], room["host_token"]
    p1 = (await client.post(f"/api/rooms/{rid}/join", json={"username": "Runner"})).json()
    await client.post(f"/api/rooms/{rid}/start", headers={"X-Host-Token": htok})

    for idx in range(1, 21):
        rnd = (
            await client.post(
                f"/api/rooms/{rid}/rounds?countdown_seconds=0&duration_seconds=10",
                headers={"X-Host-Token": htok},
            )
        ).json()
        assert rnd["round_number"] == idx
        target = next(
            b for b in rnd["grid_data"] if b["number"] == rnd["target_number"] and b["colour"] == rnd["target_colour"]
        )
        await client.post(
            f"/api/rooms/{rid}/rounds/submit",
            json={"round_id": rnd["round_id"], "button_id": target["button_id"], "client_reaction_ms": 180},
            headers={"X-Player-Token": p1["session_token"]},
        )

    # Round 21 must be rejected
    r21 = await client.post(
        f"/api/rooms/{rid}/rounds?countdown_seconds=0&duration_seconds=10",
        headers={"X-Host-Token": htok},
    )
    assert r21.status_code == 409
