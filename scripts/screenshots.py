"""Capture UI screenshots for the final report (`docs/screenshots/`).

Prerequisites:
  * backend running with a seeded admin and an imported corpus,
  * frontend dev server running and proxying `/api` to that backend,
  * an offline evaluation run imported so `/admin/evaluation` has data,
  * a demo user (defaults below) for the chat screens.

Install once, outside the project venv so the backend stays clean:

    python -m venv /tmp/pw-venv
    /tmp/pw-venv/bin/pip install playwright

Run:

    /tmp/pw-venv/bin/python scripts/screenshots.py docs/screenshots

Environment overrides: `FRONTEND_URL` (default http://localhost:5173),
`DEMO_EMAIL` / `DEMO_PASSWORD` (default demo user), `CHROME_PATH` (default
`/usr/bin/google-chrome-stable`). Admin credentials come from `.env`
(`ADMIN_EMAIL` / `ADMIN_PASSWORD`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

REPO = Path(__file__).resolve().parent.parent
FRONTEND = os.environ.get("FRONTEND_URL", "http://localhost:5173")
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else REPO / "docs" / "screenshots")
CHROME = os.environ.get("CHROME_PATH", "/usr/bin/google-chrome-stable")
DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "mahasiswa.demo@pens.ac.id")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "demo-mahasiswa-2026")

# A question the corpus answers well, so the answer carries citations.
QUESTION = "Berapa minimal satuan kredit SKEM yang harus dipenuhi mahasiswa D3 dan STr?"


def env_value(key: str) -> str:
    """Read one key from the repository `.env`."""
    path = REPO / ".env"
    if not path.is_file():
        raise SystemExit(f"missing {path}; copy .env.example and fill it in")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    raise SystemExit(f"missing {key} in .env")


def shot(page: Page, name: str, full: bool = False) -> None:
    page.wait_for_timeout(700)
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    print("saved", name)


def login(page: Page, email: str, password: str) -> None:
    page.goto(f"{FRONTEND}/login", wait_until="networkidle")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Masuk").click()
    page.wait_for_timeout(2500)


def admin_shots(page: Page) -> None:
    login(page, env_value("ADMIN_EMAIL"), env_value("ADMIN_PASSWORD"))
    shot(page, "02-admin-dashboard")

    page.goto(f"{FRONTEND}/admin/documents", wait_until="networkidle")
    shot(page, "03-admin-documents")

    page.goto(f"{FRONTEND}/admin/users", wait_until="networkidle")
    shot(page, "04-admin-users")

    page.goto(f"{FRONTEND}/admin/conversations", wait_until="networkidle")
    shot(page, "05-admin-conversations")

    page.goto(f"{FRONTEND}/admin/evaluation", wait_until="networkidle")
    page.wait_for_timeout(1200)
    shot(page, "06-admin-evaluation")

    page.goto(f"{FRONTEND}/admin/documents", wait_until="networkidle")
    link = page.locator("table tbody tr a").first
    if link.count():
        link.click()
        page.wait_for_timeout(2000)
        shot(page, "07-admin-document-detail", full=True)


def chat_shots(page: Page) -> None:
    login(page, DEMO_EMAIL, DEMO_PASSWORD)
    page.goto(f"{FRONTEND}/chat", wait_until="networkidle")
    page.wait_for_timeout(1200)
    shot(page, "08-chat-empty")

    page.get_by_role("textbox", name="Pertanyaan").fill(QUESTION)
    page.get_by_role("button", name="Kirim pertanyaan").click()
    page.wait_for_timeout(5000)
    shot(page, "09-chat-streaming")

    # The copy button only appears once the streamed answer is complete.
    for _ in range(240):
        if page.get_by_role("button", name="Salin jawaban").count():
            break
        page.wait_for_timeout(2000)
    page.wait_for_timeout(1500)
    shot(page, "10-chat-answer")

    source = page.get_by_role("button", name="Lihat sumber 1")
    if source.count():
        source.first.click()
        page.wait_for_timeout(1400)
        shot(page, "11-chat-citation")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=CHROME,
            args=["--no-sandbox", "--force-color-profile=srgb"],
        )
        viewport = {"width": 1440, "height": 900}

        # Separate contexts: an authenticated admin is redirected away from /login,
        # so the demo user needs its own session.
        admin = browser.new_context(viewport=viewport, device_scale_factor=2)
        admin_page = admin.new_page()
        admin_page.goto(f"{FRONTEND}/login", wait_until="networkidle")
        shot(admin_page, "01-login")
        admin_shots(admin_page)
        admin.close()

        user = browser.new_context(viewport=viewport, device_scale_factor=2)
        chat_shots(user.new_page())
        user.close()

        browser.close()
    print("done", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
