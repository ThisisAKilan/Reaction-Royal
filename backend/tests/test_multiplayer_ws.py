"""WebSocket multiplayer, authorization, clock ping/pong, and reconnection tests."""

import os
from unittest.mock import AsyncMock, patch

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app

TEST_HOST_CREATION_KEY = os.environ["HOST_CREATION_KEY"]


def test_websocket_multiplayer_round_flow(test_db_engine):
    with TestClient(app, headers={"X-Host-Creation-Key": TEST_HOST_CREATION_KEY}) as tc:
        room = tc.post("/api/rooms", json={"duration_minutes": 1}).json()
        rid, htok = room["room_id"], room["host_token"]

        p1 = tc.post(f"/api/rooms/{rid}/join", json={"username": "PlayerOne"}).json()
        p2 = tc.post(f"/api/rooms/{rid}/join", json={"username": "PlayerTwo"}).json()
        for index in range(5):
            tc.post(f"/api/rooms/{rid}/join", json={"username": f"Extra{index}"})

        with pytest.raises(WebSocketDisconnect):
            with tc.websocket_connect(
                f"/ws/rooms/{rid}?role=host&token={p1['session_token']}"
            ):
                pass

        with tc.websocket_connect(f"/ws/rooms/{rid}?role=host&token={htok}") as ws_host, \
             tc.websocket_connect(f"/ws/rooms/{rid}?role=player&token={p1['session_token']}") as ws_p1, \
             tc.websocket_connect(f"/ws/rooms/{rid}?role=player&token={p2['session_token']}") as ws_p2:

            # Ping / Pong clock sync
            ws_p1.send_json({"type": "ping", "data": {"client_sent_ms": 12345}})
            pong_found = False
            for _ in range(5):
                ev = ws_p1.receive_json()
                if ev["type"] == "pong":
                    assert ev["data"]["client_sent_ms"] == 12345
                    pong_found = True
                    break
            assert pong_found

            # Unauthorized player cannot start match
            ws_p1.send_json({"type": "start_match", "data": {}})
            err_ev = ws_p1.receive_json()
            assert err_ev["type"] == "error"
            ws_p1.send_json({"type": "end_match", "data": {}})
            err_ev = ws_p1.receive_json()
            assert err_ev["type"] == "error"

            # The host starts the match, then explicitly starts Round 1.
            def read_until(ws, expected_type):
                for _ in range(15):
                    msg = ws.receive_json()
                    if msg["type"] == expected_type:
                        return msg
                raise AssertionError(f"Did not receive {expected_type}")

            with patch(
                "app.websocket.manager.redis_manager.publish_room_event",
                new_callable=AsyncMock,
                return_value=True,
            ):
                ws_host.send_json({"type": "start_match", "data": {}})
                assert read_until(ws_p1, "match_started")["data"]["status"] == "IN_PROGRESS"
                assert read_until(ws_p2, "match_started")["data"]["status"] == "IN_PROGRESS"
                assert tc.get(f"/api/rooms/{rid}").json()["current_round"] == 0

                ws_host.send_json({"type": "start_round", "data": {}})
                rs1 = read_until(ws_p1, "round_started")
                rs2 = read_until(ws_p2, "round_started")
            assert rs1["data"]["grid_data"] == rs2["data"]["grid_data"]
            assert rs1["data"]["target_number"] == rs2["data"]["target_number"]
            assert rs1["data"]["target_colour"] == rs2["data"]["target_colour"]
            assert len(rs1["data"]["grid_data"]) == 40

            # Player 1 submits correct button via WS
            target_btn = next(
                b
                for b in rs1["data"]["grid_data"]
                if b["number"] == rs1["data"]["target_number"] and b["colour"] == rs1["data"]["target_colour"]
            )
            ws_p1.send_json(
                {
                    "type": "submit_answer",
                    "data": {
                        "round_id": rs1["data"]["round_id"],
                        "button_id": target_btn["button_id"],
                        "client_reaction_ms": 175,
                    },
                }
            )
            accepted = read_until(ws_p1, "answer_accepted")
            assert accepted["data"]["points"] == 90
            player_leaderboard = read_until(ws_p1, "leaderboard_updated")
            host_leaderboard = read_until(ws_host, "leaderboard_updated")
            assert len(player_leaderboard["data"]["leaderboard"]) == 5
            assert len(host_leaderboard["data"]["leaderboard"]) == 7

            # Reconnect REST check restores personal attempt
            rec = tc.post(
                f"/api/rooms/{rid}/reconnect",
                json={"role": "player", "token": p1["session_token"]},
            ).json()
            assert rec["personal_attempt"]["points"] == 90


def test_replaced_player_websocket_keeps_player_connected(test_db_engine):
    with TestClient(app, headers={"X-Host-Creation-Key": TEST_HOST_CREATION_KEY}) as tc:
        room = tc.post("/api/rooms", json={"duration_minutes": 1}).json()
        rid, host_token = room["room_id"], room["host_token"]
        player = tc.post(f"/api/rooms/{rid}/join", json={"username": "ReconnectPlayer"}).json()
        player_ws_url = f"/ws/rooms/{rid}?role=player&token={player['session_token']}"

        with tc.websocket_connect(player_ws_url) as old_ws:
            with tc.websocket_connect(player_ws_url):
                old_ws.close()
                host_details = tc.get(
                    f"/api/rooms/{rid}", headers={"X-Host-Token": host_token}
                ).json()
                assert host_details["connected_participants"] == 1
                assert host_details["leaderboard"][0]["connection_status"] == "CONNECTED"

        host_details = tc.get(
            f"/api/rooms/{rid}", headers={"X-Host-Token": host_token}
        ).json()
        assert host_details["connected_participants"] == 0
        assert host_details["leaderboard"][0]["connection_status"] == "DISCONNECTED"
