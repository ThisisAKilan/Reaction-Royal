"""Playwright End-to-End browser verification across desktop & mobile viewports."""

import os
import socket
import subprocess
import sys
import time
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
        }
    )

    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(backend_port)],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.PIPE,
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

            # Check no horizontal overflow on mobile
            overflow = p1_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert overflow is True

            # Host starts the match; rounds proceed automatically.
            host_page.get_by_role("button", name="START MATCH").click()
            host_page.get_by_text("IN_PROGRESS", exact=True).wait_for(timeout=5000)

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

            # Host ends match and verifies champion
            host_page.get_by_role("button", name="END MATCH").click()
            host_page.get_by_role("button", name="View Final Champion").click()
            host_page.wait_for_url(f"**/results/{room_id}")
            assert "MobileAce" in host_page.content()

            browser.close()
    finally:
        backend_proc.terminate()
        frontend_proc.terminate()
        backend_proc.wait(timeout=5)
        frontend_proc.wait(timeout=5)
