"""Record the backup video of the 5-minute jury scenario (JURY.md), in English, with on-screen captions.

    PYTHONPATH=src .venv/bin/python scripts/record_jury_demo.py [--base http://127.0.0.1:8001]
Output: video/CaseGraph_AI_demo_3min.mp4, exactly 3:00

Run it against a server on a copy of the database: the demo reset and the Live Room change demo data. Only
fictitious demo cases are shown; the paid AI is not called. The coordinator scene uses the free local model (Ollama):
the run is made once before recording, so the recorded answers replay instantly on screen.
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "video"
W, H = 1440, 900
SECONDS = 180                         # the jury's limit: the video is exactly 3:00, the closing slide held to fill it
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
# the start page of each role, for the opening montage
ROLES = [("client", "#/"), ("operator", "#/"), ("supervizor", "#/queue"), ("admin", "#/settings")]
SHOT_JS = """src => {
  let d = document.getElementById('__shot');
  if (!d) {
    d = document.createElement('img'); d.id = '__shot';
    Object.assign(d.style, {position: 'fixed', inset: '0', width: '100%', height: '100%', objectFit: 'cover', zIndex: 99998,
      background: '#0b1020'});
    document.body.appendChild(d);
  }
  d.style.display = src ? 'block' : 'none'; if (src) d.src = src;
}"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8001")
    base = ap.parse_args().base
    OUT.mkdir(exist_ok=True)

    def api_json(path: str, user: str, body: dict) -> bytes:
        tok = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/auth/login", method="POST",
              data=json.dumps({"username": user, "password": PASSWORD}).encode(), headers={"Content-Type": "application/json"})).read())["token"]
        return urllib.request.urlopen(urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {tok}"}), timeout=600).read()

    def api(path: str, user: str) -> bytes:
        return api_json(path, user, {})

    api("/api/demo/reset", "admin")                     # the scenario cases analysed, the client case back to its start
    api("/api/live/s03-01-t/restart", "operator")
    api_json("/api/cases/f01-00-m/coordinate", "operator", {"policy": "local"})   # warm-up: answers recorded for the replay

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # one screenshot per role, shown in the first seconds of the video: each role's own start page
        roles = {}
        for user, hash_ in ROLES:
            shot_ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1.5)
            shot = shot_ctx.new_page()
            shot.goto(base + "/"); time.sleep(1.2)
            shot.fill("input >> nth=0", user); shot.fill("input[type=password]", PASSWORD)
            shot.click("button[type=submit]"); time.sleep(2)
            shot.evaluate(f"location.hash = '{hash_}'"); time.sleep(3)
            roles[user] = "data:image/png;base64," + base64.b64encode(shot.screenshot()).decode()
            shot_ctx.close()
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT / "raw"),
                                  record_video_size={"width": W, "height": H}, device_scale_factor=1)
        page = ctx.new_page()
        t0 = time.monotonic()
        page.goto(base + "/"); time.sleep(1.5)
        page.fill("input >> nth=0", "operator"); page.fill("input[type=password]", PASSWORD)
        page.click("button[type=submit]"); time.sleep(2)

        def cap(text: str, secs: float):            # long enough to read: about 17 characters a second
            page.evaluate(CAPTION_JS, text); time.sleep(max(secs, len(text) / 17))

        def go(hash_: str, wait: float = 1.8):
            page.evaluate(CAPTION_JS, "")
            page.evaluate(f"location.hash = '{hash_}'"); time.sleep(wait)

        def show(text: str, wait: float = 0.8):
            page.get_by_text(text, exact=True).first.scroll_into_view_if_needed(); time.sleep(wait)

        def role(user: str, text: str):             # a role's screenshot over the page, with its caption
            page.evaluate(SHOT_JS, roles[user]); cap(text, 1.9)

        def click(name: str, wait: float = 1.0):
            page.get_by_role("button", name=name).first.click(); time.sleep(wait)

        # 1. the challenge (the jury's limit is 3 minutes: every scene is kept short, see SECONDS)
        page.goto(f"{base}/#/pitch?slide=1"); page.reload(); time.sleep(1.2)
        start = time.monotonic() - t0          # the video starts on the title slide, not on the sign-in
        cap("CaseGraph AI: an agent for the repetitive work in a loan file, with the evidence for every number", 4)

        # 1b. one app, a page for every role (all four shown before second 12)
        role("client", "Client · tracks the case")
        role("operator", "Operator · works the cases")
        role("supervizor", "Supervisor · runs the queue")
        role("admin", "Admin · rules, budget, access")
        page.evaluate(SHOT_JS, ""); page.keyboard.press("Escape"); time.sleep(0.4)

        # 2. dashboard
        go("#/", 1.6)
        cap("Every case arrives with a proposed route and the reason for it. The analyst decides.", 3.5)

        # 3. the coordinator agent on an edited document, on a free local model, then the recorded Claude run
        go("#/case/f01-00-m/coordinator", 2)
        click("Free local model (Ollama)", 0.4)
        cap("A tool-use agent on a free model on this laptop: it reads each tool's result, then picks the next", 4)
        click("Run coordinator", 0.5)
        page.get_by_role("button", name="Run again").first.wait_for(timeout=300000); time.sleep(0.8)
        page.mouse.wheel(0, 500); time.sleep(0.5)
        cap("It finds the edited document and sends the case to a human; each step names facts that code checks first", 5)
        page.mouse.wheel(0, -500); time.sleep(0.3)
        click("Recorded run with Claude", 1)
        page.mouse.wheel(0, 450); time.sleep(0.5)
        cap("With Claude: 46 of 46 steps chosen by the agent, 77 facts checked, none false, $0.53 for five cases", 5)
        page.mouse.wheel(0, -450)

        # 3b. the agents at work: the work moves from agent to agent, the checklist ticks on the side
        go("#/case/f01-00-m/arena", 2)
        click("Rules · instant", 0.3)
        click("Start investigation", 0.3)
        page.locator(".arena-bg").first.scroll_into_view_if_needed(); time.sleep(0.3)
        cap("Step by step: each agent takes the case in turn, and the 15 checks tick on the side as they close", 7)

        # 4. forensics
        go("#/case/f01-00-m/forensics", 2)
        page.mouse.wheel(0, 330); time.sleep(0.4)
        cap("Under a white box the file still holds 9,126.00; the screen shows 11,407.50", 4.5)

        # 5. refinancing
        go("#/case/r01-00-m/checklist", 2)
        show("Loans to refinance", 0.5)
        cap("Refinancing: three loans, each field with its source; one balance is 59 days old, one loan has two IBANs", 5.5)
        show("Consolidated client request", 0.5)
        cap("One request to the client, loan by loan, without internal codes", 3.5)

        # 6. mortgage
        go("#/case/p01-00-m/checklist", 2)
        show("Property", 0.5)
        cap("A mortgage: the cadastral number differs between the documents; the certificate names another address", 5)

        # 7. co-borrower
        go("#/case/c01-00-m/checklist", 2)
        show("Document ownership", 0.5)
        cap("Applicant and co-borrower, told apart by personal ID number; only the co-borrower is asked for documents", 4.5)

        # 8. the client portal round trip
        go("#/live/s03-01-t", 2)
        click("Start guided demo", 0.3)
        cap("Analyst and client side by side: the request reaches the client, the document comes back, the case is re-run", 4)
        page.get_by_text("Your documents clarified the case.").first.wait_for(timeout=60000); time.sleep(1)
        cap("From 2 open questions to 0, and the history names the document that settled each check", 4.5)

        # 8b. the agents compared
        go("#/agents", 2)
        page.get_by_text("Coordinator agent: rules vs. local models").first.scroll_into_view_if_needed(); time.sleep(0.6)
        cap("22 cases, rules vs. each local model: same routes, no wrong 'no issues', and shuffled tools still work", 5.5)

        # 8c. the time saved, side by side and per task
        go("#/race", 2)
        cap("Manual vs. agents on the same case: the agents do the copying and the checks, the analyst keeps the judgment", 5)
        go("#/efficiency", 2)
        cap("Which repetitive tasks the agents take over; the AI cost is measured, the minutes per task are editable assumptions", 5)

        # 9. unexpected situations
        go("#/resilience", 1.6)
        click("Run all", 0.3)
        cap("Damaged file, registry down, AI down, hidden instructions, edited document, original data: run live", 3.5)
        page.get_by_text("6 of 6 pass").first.wait_for(timeout=90000); time.sleep(1)
        cap("6 of 6 pass, and every number is reproduced by make verify, even on a clean checkout, without an API key", 4)

        # 9b. governance and adoption
        go("#/compliance", 2)
        cap("An AI Act readiness pack built from the live system; the analyst decides every case (GDPR art. 22)", 4.5)
        go("#/adoption", 2)
        cap("Adoption in three steps: on-premise with Docker, connect by API and webhooks, then a shadow pilot", 4.5)

        # 10. close
        page.goto(f"{base}/#/pitch?slide=10"); page.reload(); time.sleep(1.8)
        cap("$0.029 per case with the AI, nothing without it; three steps to adopt", 4.5)
        cap("", 0.5)

        video = page.video.path()
        ctx.close()
        browser.close()

    webm = OUT / "CaseGraph_AI_demo_3min.webm"
    shutil.move(video, webm)
    mp4 = OUT / "CaseGraph_AI_demo_3min.mp4"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    def encode(src: Path, dst: Path, before: list[str], after: list[str]) -> float:
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", *before, "-i", str(src), *after, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-r", "25", "-crf", "21", "-preset", "medium", "-movflags", "+faststart", str(dst)], check=True)
        hh, mm, ss = subprocess.run([ffmpeg, "-i", str(dst)], capture_output=True, text=True).stderr.split("Duration: ")[1].split(",")[0].split(":")
        return int(hh) * 3600 + int(mm) * 60 + float(ss)

    cut = OUT / "raw" / "cut.mp4"
    seconds = encode(webm, cut, ["-ss", f"{start:.2f}"], [])
    print(f"recorded {seconds:.1f} s")
    if seconds > SECONDS:
        raise SystemExit(f"the recording is {seconds:.0f} s, over the jury's limit of {SECONDS} s: shorten the scenes")
    # the closing slide is held until exactly 3:00
    seconds = encode(cut, mp4, [], ["-vf", f"tpad=stop_mode=clone:stop_duration={SECONDS - seconds + 1:.2f}", "-t", str(SECONDS)])
    webm.unlink()
    print(f"duration {seconds:.2f} s")
    shutil.rmtree(OUT / "raw", ignore_errors=True)
    print(mp4)


if __name__ == "__main__":
    main()
