"""Playwright End-to-End browser verification across desktop & mobile viewports."""

import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.e2e
def test_full_browser_multiplayer_e2e(tmp_path):
    dist_dir = FRONTEND_DIR / "dist"
    if not dist_dir.exists():
        pytest.skip("frontend/dist not built yet; run `npm run build` first.")

    backend_port = _free_port()
    frontend_port = _free_port()
    db_path = tmp_path / "e2e.sqlite"
    backend_log_path = tmp_path / "backend.log"
    backend_log = backend_log_path.open("w+b")

    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "test",
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
            "REDIS_URL": "memory://",
            "PUBLIC_APP_URL": f"http://127.0.0.1:{frontend_port}",
            "FRONTEND_URL": f"http://127.0.0.1:{frontend_port}",
            "BACKEND_URL": f"http://127.0.0.1:{backend_port}",
            "CORS_ORIGINS": f"http://127.0.0.1:{frontend_port}",
            "ROUND_COUNTDOWN_SECONDS": "1",
            "ROUND_DURATION_SECONDS": "15",
            "ROUND_TRANSITION_SECONDS": "3",
            "HOST_CREATION_KEY": "test-e2e-host-creation-key-long-enough-0001",
        }
    )

    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(backend_port),
            "--no-access-log",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=backend_log,
        stderr=subprocess.STDOUT,
    )

    vite_env = os.environ.copy()
    vite_env["VITE_PROXY_TARGET"] = f"http://127.0.0.1:{backend_port}"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    frontend_proc = subprocess.Popen(
        [npm_cmd, "run", "preview", "--", "--host", "127.0.0.1", "--port", str(frontend_port), "--strictPort"],
        cwd=str(FRONTEND_DIR),
        env=vite_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    test_passed = False
    try:
        # Wait for servers
        import httpx

        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                r1 = httpx.get(f"http://127.0.0.1:{backend_port}/api/health", timeout=1)
                r2 = httpx.get(f"http://127.0.0.1:{frontend_port}/", timeout=1)
                if r1.status_code == 200 and r2.status_code == 200:
                    break
            except Exception:
                time.sleep(0.3)
        else:
            raise RuntimeError("Servers failed to start for E2E test.")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # Host desktop context
            host_ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            host_page = host_ctx.new_page()
            host_page.goto(f"http://127.0.0.1:{frontend_port}/")
            host_page.get_by_role("button", name="Create Competition").first.click()
            host_page.get_by_label("Host Creation Key").fill("random-wrong-key")
            host_page.get_by_role("button", name="Launch Room & Generate QR").click()
            host_page.get_by_text("A valid host creation key is required.").wait_for(timeout=5000)
            assert "/host/" not in host_page.url

            host_page.get_by_label("Host Creation Key").fill(
                "test-e2e-host-creation-key-long-enough-0001"
            )
            host_page.get_by_role("button", name="Launch Room & Generate QR").click()
            host_page.wait_for_url("**/host/RR-*")
            room_id = host_page.url.split("/host/")[1]

            # Mobile player 1 context (390x844)
            p1_ctx = browser.new_context(viewport={"width": 390, "height": 844})
            p1_page = p1_ctx.new_page()
            p1_page.goto(f"http://127.0.0.1:{frontend_port}/join/{room_id}")
            p1_page.fill("#username", "MobileAce")
            p1_page.get_by_role("button", name="Join Competition").click()
            p1_page.wait_for_url(f"**/player/{room_id}")

            player_token = p1_page.evaluate(
                "JSON.parse(localStorage.getItem('rr_player_auth')).sessionToken"
            )
            player_page_url = p1_page.url
            p1_page.locator("header a").click()
            assert p1_page.url == player_page_url

            p1_page.goto(f"http://127.0.0.1:{frontend_port}/host/{room_id}")
            p1_page.wait_for_url(f"**/player/{room_id}")

            player_host_headers = {"X-Host-Token": player_token}
            assert httpx.post(
                f"http://127.0.0.1:{backend_port}/api/rooms/{room_id}/start",
                headers=player_host_headers,
                timeout=3,
            ).status_code == 403
            assert httpx.post(
                f"http://127.0.0.1:{backend_port}/api/rooms/{room_id}/end",
                headers=player_host_headers,
                timeout=3,
            ).status_code == 403
            assert httpx.post(
                f"http://127.0.0.1:{backend_port}/api/rooms/{room_id}/rounds",
                headers=player_host_headers,
                timeout=3,
            ).status_code == 403
            assert httpx.post(
                f"http://127.0.0.1:{backend_port}/api/rooms",
                json={"duration_minutes": 3},
                headers={"X-Host-Creation-Key": player_token},
                timeout=3,
            ).status_code == 403

            # Check no horizontal overflow on mobile
            overflow = p1_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert overflow is True

            # Host starts the match, but must explicitly start the first round.
            host_page.get_by_role("button", name="START MATCH").click()
            host_page.get_by_text("IN_PROGRESS", exact=True).wait_for(timeout=5000)
            p1_page.get_by_text("Waiting for Host to Start Round 1", exact=True).wait_for(timeout=5000)
            assert p1_page.locator('[data-testid^="grid-button-"]').count() == 0

            host_page.reload()
            host_page.get_by_text("IN_PROGRESS", exact=True).wait_for(timeout=5000)
            host_page.get_by_role("button", name="START ROUND 1").click()
            host_page.get_by_text(
                "Round 1 · next rounds start automatically", exact=True
            ).wait_for(timeout=5000)

            # Wait for target card & 40-button grid on mobile player
            p1_page.get_by_test_id("target-card").wait_for(timeout=8000)
            grid_buttons = p1_page.locator('[data-testid^="grid-button-"]')
            assert grid_buttons.count() == 40
            grid = p1_page.get_by_test_id("forty-button-grid")
            assert grid.evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length") == 5
            assert grid.evaluate("(el) => getComputedStyle(el).gridTemplateRows.split(' ').length") == 8
            assert p1_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth") is True
            p1_page.set_viewport_size({"width": 1280, "height": 800})
            assert grid.evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length") == 8
            assert grid.evaluate("(el) => getComputedStyle(el).gridTemplateRows.split(' ').length") == 5
            p1_page.set_viewport_size({"width": 390, "height": 844})

            # A refreshed player restores the currently active server round and grid.
            p1_page.reload()
            p1_page.get_by_test_id("forty-button-grid").wait_for(timeout=5000)
            assert p1_page.locator('[data-testid^="grid-button-"]').count() == 40

            # Read target colour & number from target card and click matching button
            target_text = p1_page.get_by_test_id("target-card").inner_text()
            lines = [ln.strip() for ln in target_text.splitlines() if ln.strip()]
            # Format: FIND THIS BUTTON!, COLOUR, NUMBER
            target_colour = lines[-2]
            target_number = lines[-1]
            p1_page.locator(
                f'button[data-colour="{target_colour}"][data-number="{target_number}"]'
            ).click()

            p1_page.get_by_test_id("personal-result-card").wait_for(timeout=5000)
            assert "CORRECT!" in p1_page.get_by_test_id("personal-result-card").inner_text()

            # Round 2 starts without host interaction after the configured transition.
            p1_page.get_by_text("Round 2", exact=True).first.wait_for(timeout=10000)
            p1_page.get_by_test_id("forty-button-grid").wait_for(timeout=5000)
            assert p1_page.locator('[data-testid^="grid-button-"]').count() == 40
            host_page.get_by_text(
                "Round 2 · next rounds start automatically", exact=True
            ).wait_for(timeout=5000)

            round_two_target_text = p1_page.get_by_test_id("target-card").inner_text()
            round_two_lines = [line.strip() for line in round_two_target_text.splitlines() if line.strip()]
            round_two_colour, round_two_number = round_two_lines[-2], round_two_lines[-1]
            p1_page.locator(
                f'button[data-colour="{round_two_colour}"][data-number="{round_two_number}"]'
            ).click()
            p1_page.get_by_test_id("personal-result-card").wait_for(timeout=5000)

            p1_page.get_by_text("Round 3", exact=True).first.wait_for(timeout=10000)
            p1_page.get_by_test_id("forty-button-grid").wait_for(timeout=5000)
            assert p1_page.locator('[data-testid^="grid-button-"]').count() == 40
            host_page.get_by_text(
                "Round 3 · next rounds start automatically", exact=True
            ).wait_for(timeout=5000)

            round_three_target_text = p1_page.get_by_test_id("target-card").inner_text()
            round_three_lines = [line.strip() for line in round_three_target_text.splitlines() if line.strip()]
            round_three_colour, round_three_number = round_three_lines[-2], round_three_lines[-1]
            p1_page.locator(
                f'button[data-colour="{round_three_colour}"][data-number="{round_three_number}"]'
            ).click()
            p1_page.get_by_test_id("personal-result-card").wait_for(timeout=5000)
            p1_page.wait_for_timeout(300)

            # End during the next transition; a fourth round must not be created.
            host_page.get_by_role("button", name="END MATCH").click()
            p1_page.get_by_text("Competition Finished!", exact=True).wait_for(timeout=5000)
            final_results = httpx.get(
                f"http://127.0.0.1:{backend_port}/api/rooms/{room_id}/results",
                timeout=3,
            ).json()
            assert final_results["total_rounds_completed"] == 3
            time.sleep(3.2)
            final_room = httpx.get(f"http://127.0.0.1:{backend_port}/api/rooms/{room_id}", timeout=3).json()
            assert final_room["current_round"] == 3
            host_page.get_by_role("button", name="View Final Champion").click()
            host_page.wait_for_url(f"**/results/{room_id}")
            host_page.get_by_text("MobileAce", exact=True).first.wait_for(timeout=5000)
            assert "MobileAce" in host_page.content()

            browser.close()
            backend_log.flush()
            backend_log.seek(0)
            lifecycle_logs = backend_log.read().decode(errors="replace")
            for stage in (
                "HOST_START_MATCH_REQUEST_RECEIVED",
                "MATCH_STATUS_CHANGED_TO_IN_PROGRESS",
                "MATCH_DEADLINE_INITIALIZED",
                "ROUND_1_INITIALIZATION_STARTED",
                "ROUND_1_DATA_GENERATED",
                "ROUND_1_STATE_SAVED",
                "ROUND_START_EVENT_BROADCAST",
                "PLAYER_WEBSOCKET_EVENT_DELIVERED",
                "ROUND_COMPLETED",
                "NEXT_ROUND_SCHEDULED",
                "NEXT_ROUND_TASK_STARTED",
                "NEXT_ROUND_TASK_EXECUTED",
                "MATCH_STATE_VALIDATED",
                "ROUND_INITIALIZATION_CALLED",
                "ROUND_STATE_SAVED",
                "ROUND_START_BROADCAST",
            ):
                assert stage in lifecycle_logs
            stage_payloads = {}
            for stage in ("ROUND_COMPLETED", "ROUND_INITIALIZATION_CALLED", "NEXT_ROUND_SCHEDULED"):
                stage_payloads[stage] = [
                    json.loads(line.split(f"{stage} ", 1)[1])
                    for line in lifecycle_logs.splitlines()
                    if f"{stage} " in line
                ]
            for round_number in (2, 3):
                completed = next(
                    entry
                    for entry in stage_payloads["ROUND_COMPLETED"]
                    if entry["round_number"] == round_number - 1
                )
                initialized = next(
                    entry
                    for entry in stage_payloads["ROUND_INITIALIZATION_CALLED"]
                    if entry["round_number"] == round_number and entry["automatic"]
                )
                delay_seconds = (
                    datetime.fromisoformat(initialized["timestamp"])
                    - datetime.fromisoformat(completed["timestamp"])
                ).total_seconds()
                assert 2.5 <= delay_seconds <= 6.5
            assert any(
                entry["round_number"] == 4 for entry in stage_payloads["NEXT_ROUND_SCHEDULED"]
            )
            assert not any(
                entry["round_number"] == 4 and entry["automatic"]
                for entry in stage_payloads["ROUND_INITIALIZATION_CALLED"]
            )
            test_passed = True
    finally:
        backend_proc.terminate()
        frontend_proc.terminate()
        backend_proc.wait(timeout=5)
        backend_log.flush()
        backend_log.seek(0)
        backend_output = backend_log.read()
        backend_log.close()
        frontend_proc.wait(timeout=5)
        if not test_passed and backend_output:
            print("Backend log output:\n", backend_output.decode(errors="replace"))
