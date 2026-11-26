"""Locust load test simulating concurrent players joining, syncing, and submitting reactions."""

import json
import os
import random
import time

from locust import HttpUser, between, task
import websocket


class ReactionRoyalePlayer(HttpUser):
    wait_time = between(0.2, 0.8)

    def on_start(self):
        self.room_id = os.environ.get("LOAD_TEST_ROOM_ID", "")
        if not self.room_id:
            return
        self.username = f"Bot_{random.randint(100000, 999999)}_{int(time.time() * 1000) % 10000}"
        res = self.client.post(f"/api/rooms/{self.room_id}/join", json={"username": self.username})
        if res.status_code == 201:
            data = res.json()
            self.session_token = data["session_token"]
            self.ws_url = self.host.replace("http", "ws") + f"/ws/rooms/{self.room_id}?role=player&token={self.session_token}"
        else:
            self.session_token = None
            self.ws_url = None

    @task(3)
    def fetch_leaderboard_and_time(self):
        if not self.room_id:
            return
        self.client.get(f"/api/time")
        self.client.get(f"/api/rooms/{self.room_id}/leaderboard?page=1&page_size=25")

    @task(1)
    def websocket_ping_cycle(self):
        if not getattr(self, "ws_url", None):
            return
        try:
            ws = websocket.create_connection(self.ws_url, timeout=3)
            ws.send(json.dumps({"type": "ping", "data": {"client_sent_ms": time.time() * 1000}}))
            ws.recv()
            ws.close()
        except Exception:
            pass
