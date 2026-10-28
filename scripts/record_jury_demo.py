"""Record the backup video of the 5-minute jury scenario (JURY.md), in English, with on-screen captions.

    PYTHONPATH=src .venv/bin/python scripts/record_jury_demo.py [--base http://127.0.0.1:8001]
Output: demo/casegraph_jury_demo.mp4

Run it against a server on a copy of the database: the demo reset and the Live Room change demo data. Only
fictitious demo cases are shown; the paid AI is not called (the Claude run is the recorded one).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"
W, H = 1440, 900
PASSWORD = "demo"                     # local demo accounts (README); never a real credential

CAPTION_JS = """t => {
  let d = document.getElementById('__cap');
  if (!d) {
    d = document.createElement('div'); d.id = '__cap';
    Object.assign(d.style, {position: 'fixed', left: '50%', bottom: '26px', transform: 'translateX(-50%)', zIndex: 99999,
      background: 'rgba(11,16,32,.92)', color: '#fff', padding: '12px 24px', borderRadius: '14px',
      font: '600 19px Inter, system-ui, sans-serif', maxWidth: '80%', textAlign: 'center', lineHeight: '1.35',
      boxShadow: '0 12px 32px rgba(0,0,0,.35)', border: '1px solid rgba(129,144,255,.45)', transition: 'opacity .25s'});
    document.body.appendChild(d);
  }
  d.style.opacity = t ? '1' : '0'; d.textContent = t;
}"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8001")
    base = ap.parse_args().base
    OUT.mkdir(exist_ok=True)

    def api(path: str, user: str) -> bytes:
        tok = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/auth/login", method="POST",
              data=json.dumps({"username": user, "password": PASSWORD}).encode(), headers={"Content-Type": "application/json"})).read())["token"]
        return urllib.request.urlopen(urllib.request.Request(base + path, data=b"{}", method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {tok}"}), timeout=120).read()

    api("/api/demo/reset", "admin")                     # the scenario cases analysed, the client case back to its start
    api("/api/live/s03-01-t/restart", "operator")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT / "raw"),
                                  record_video_size={"width": W, "height": H}, device_scale_factor=1)
        page = ctx.new_page()
        t0 = time.monotonic()
        page.goto(base + "/"); time.sleep(1.5)
        page.fill("input >> nth=0", "operator"); page.fill("input[type=password]", PASSWORD)
        page.click("button[type=submit]"); time.sleep(2)

        def cap(text: str, secs: float):
            page.evaluate(CAPTION_JS, text); time.sleep(secs)

        def go(hash_: str, wait: float = 1.8):
            page.evaluate(CAPTION_JS, "")
            page.evaluate(f"location.hash = '{hash_}'"); time.sleep(wait)

        def show(text: str, wait: float = 0.8):
            page.get_by_text(text, exact=True).first.scroll_into_view_if_needed(); time.sleep(wait)

        def click(name: str, wait: float = 1.0):
            page.get_by_role("button", name=name).first.click(); time.sleep(wait)

        # 1. the challenge
        page.goto(f"{base}/#/pitch?slide=1"); page.reload(); time.sleep(1.2)
        start = time.monotonic() - t0          # the video starts on the title slide, not on the sign-in
        time.sleep(1.3)
        cap("CaseGraph AI: an agent for the repetitive work in a loan file, with the evidence for every number", 5)
        page.keyboard.press("ArrowRight"); time.sleep(0.6)
        cap("The four directions of the challenge, and where each one lives in the app", 6)
        page.keyboard.press("Escape"); time.sleep(1)

        # 2. dashboard
        go("#/", 2)
        cap("Every case arrives with a proposed route and the reason for it. The analyst decides.", 4.5)

        # 3. the coordinator on an edited document
        go("#/case/f01-00-m/coordinator", 2.5)
        cap("The coordinator agent picks the next tool after every step, and says why", 3.5)
        click("Run coordinator", 3)
        page.mouse.wheel(0, 500); time.sleep(0.6)
        cap("Step 2: a document looks edited. It skips the affordability calculation and sends the case to a human.", 6)
        page.mouse.wheel(0, -500); time.sleep(0.5)
        click("Recorded run with Claude", 1.5)
        page.mouse.wheel(0, 450); time.sleep(0.6)
        cap("A real run with Claude choosing the steps: same route, because the code computes it. Replayed at no cost.", 6.5)
        page.mouse.wheel(0, -450)

        # 4. forensics and the evidence dossier
        go("#/case/f01-00-m/forensics", 2.5)
        page.mouse.wheel(0, 330); time.sleep(0.6)
        cap("Under a white box the file still holds 9,126.00; the screen shows 11,407.50", 5.5)
        cap("The Evidence dossier button exports a PDF where every figure links to the crop of the original page", 5)

        # 5. refinancing: a different route
        go("#/case/r01-00-m/coordinator", 2)
        click("Run coordinator", 0.5)
        page.get_by_role("button", name="Run again").first.wait_for(timeout=60000); time.sleep(0.8)
        page.mouse.wheel(0, 350); time.sleep(0.6)
        cap("Another case, another route: it checks the loans to refinance and skips the property tools", 5)
        go("#/case/r01-00-m/checklist", 2.5)
        show("Loans to refinance")
        cap("Three loans, each field with its source: one balance is 59 days old, one loan has two different IBANs", 6.5)
        show("Consolidated client request")
        cap("One request to the client, loan by loan, without internal codes", 4.5)

        # 6. mortgage: the property documents
        go("#/case/p01-00-m/checklist", 2.5)
        show("Property")
        cap("A mortgage: the cadastral number differs between the pre-sale contract and the land register; the certificate names another address", 7)

        # 7. co-borrower
        go("#/case/c01-00-m/checklist", 2.5)
        show("Document ownership")
        cap("Applicant and co-borrower, attributed by personal ID number; only the co-borrower is asked for documents", 6)

        # 8. the client portal round trip
        go("#/live/s03-01-t", 2.5)
        cap("Analyst and client on one screen", 3)
        click("Start guided demo", 0.5)
        cap("The request reaches the client, the document comes back, the case is analysed again", 4)
        page.get_by_text("Your documents clarified the case.").first.wait_for(timeout=60000); time.sleep(1.5)
        cap("From 2 open questions to 0, and the history names the document that settled each check", 5.5)

        # 9. unexpected situations
        go("#/resilience", 2)
        click("Run all", 0.5)
        cap("Damaged file, registry down, AI down, hidden instructions, edited document, original data: run live", 4)
        page.get_by_text("6 of 6 pass").first.wait_for(timeout=90000); time.sleep(1.5)
        cap("6 of 6 pass. And every number today is reproduced by make verify, without an API key.", 5.5)

        # 10. close
        page.goto(f"{base}/#/pitch?slide=10"); page.reload(); time.sleep(2.5)
        cap("$0.029 per case with the AI, nothing without it; three steps to adopt", 5)
        page.keyboard.press("ArrowRight"); time.sleep(0.6)
        cap("Reproducible, and honest about its limits", 4)
        cap("", 0.8)

        video = page.video.path()
        ctx.close()
        browser.close()

    webm = OUT / "casegraph_jury_demo.webm"
    shutil.move(video, webm)
    mp4 = OUT / "casegraph_jury_demo.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-i", str(webm), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "21", "-preset", "medium", "-movflags", "+faststart", str(mp4)], check=True)
    webm.unlink()
    shutil.rmtree(OUT / "raw", ignore_errors=True)
    print(mp4)


if __name__ == "__main__":
    main()
