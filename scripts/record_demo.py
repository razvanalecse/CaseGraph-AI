"""Record a ~2.5-minute demo video of the running app, with on-screen captions.

    .venv/bin/python scripts/record_demo.py            # app must run on http://localhost:8000
Output: demo/casegraph_demo.mp4 (H.264) and the raw .webm.

Everything shown is the live app; the LLM agents stay off (no cost), so the
copilot answers from rules. Captions say what the viewer is looking at.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"
W, H = 1440, 900
DEMO_CASE = "s03-01-t"

CAPTION_JS = """t => {
  let d = document.getElementById('__cap');
  if (!d) {
    d = document.createElement('div'); d.id = '__cap';
    Object.assign(d.style, {position: 'fixed', left: '50%', bottom: '26px', transform: 'translateX(-50%)', zIndex: 99999,
      background: 'rgba(11,16,32,.9)', color: '#fff', padding: '12px 24px', borderRadius: '14px',
      font: '600 19px Inter, system-ui, sans-serif', maxWidth: '78%', textAlign: 'center',
      boxShadow: '0 12px 32px rgba(0,0,0,.35)', border: '1px solid rgba(129,144,255,.45)', transition: 'opacity .25s'});
    document.body.appendChild(d);
  }
  d.style.opacity = t ? '1' : '0'; d.textContent = t;
}"""


USER, PASSWORD = os.environ.get("DEMO_USER", "supervizor"), os.environ.get("CASEGRAPH_DEMO_PASSWORD", "demo")
_auth: dict[str, str] = {}


def post(path: str, body: bytes = b"{}"):
    # Bearer token: API clients are exempt from the browser CSRF check
    req = urllib.request.Request(BASE + path, data=body, method="POST", headers={"Content-Type": "application/json", **_auth})
    return urllib.request.urlopen(req, timeout=60).read()


def main():
    OUT.mkdir(exist_ok=True)
    tok = json.loads(post("/api/auth/login", json.dumps({"username": USER, "password": PASSWORD}).encode()))["token"]
    _auth["Authorization"] = f"Bearer {tok}"
    post(f"/api/cases/f01-00-m/investigate", b'{"system": "B3", "use_llm": false}')
    post(f"/api/live/{DEMO_CASE}/restart")              # the Live Room opens on a clean demo case

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT / "raw"),
                                  record_video_size={"width": W, "height": H}, device_scale_factor=1)
        page = ctx.new_page()
        page.goto(BASE + "/"); time.sleep(1)
        page.fill("input >> nth=0", USER); page.fill("input[type=password]", PASSWORD)
        page.click("button:has-text('Intră')"); time.sleep(1.5)

        def go(hash_: str, wait: float = 1.2):
            page.evaluate(CAPTION_JS, "")            # never carry a caption onto the next screen
            page.evaluate(f"location.hash = '{hash_}'")
            time.sleep(wait)

        def cap(text: str, secs: float):
            page.evaluate(CAPTION_JS, text)
            time.sleep(secs)

        def login(user):
            page.goto(BASE + "/"); time.sleep(1.2)
            page.fill("input >> nth=0", user); page.fill("input[type=password]", PASSWORD)
            page.click("button:has-text('Intră')"); time.sleep(1.5)

        # 1. pitch
        page.goto(f"{BASE}/#/pitch?slide=1"); time.sleep(2)
        cap("CaseGraph AI · verificarea dosarelor de credit cu agenți AI și criminalistică documentară", 5)
        page.keyboard.press("ArrowRight"); cap("Problema: documentele unui dosar nu spun aceeași poveste; verificarea e manuală", 5)
        page.evaluate(CAPTION_JS, "")
        for _ in range(5):                               # slide 2 -> 7
            page.keyboard.press("ArrowRight"); time.sleep(0.25)
        time.sleep(1)
        cap("Trei lucruri pe care un om nu le vede ușor: documente editate, rețele între dosare, tot portofoliul în secunde", 6)
        page.keyboard.press("Escape"); time.sleep(0.8)

        # 2. dashboard
        go("#/", 1.8)
        cap("Portofoliul: fiecare cifră vine din analizele rulate în aplicație", 4.5)

        # 3. forged document
        go("#/case/f01-00-m/investigation", 2)
        cap("Un dosar în care toate regulile trec. Și totuși merge la analist.", 4.5)
        page.get_by_role("button", name="Criminalistică").click(); time.sleep(2.5)
        cap("Sub o casetă albă era altă sumă: pe ecran 11.407,50, în fișier 9.126,00", 6)
        cap("Iar suma ascunsă apare în extras, ca transfer de salariu: documentul a fost umflat cu 25%", 6)
        page.mouse.wheel(0, 650); time.sleep(0.8)
        cap("Zona editată, încercuită direct pe PDF. 179 din 179 de falsuri de test prinse.", 5.5)
        page.mouse.wheel(0, -650)

        # 4. network
        go("#/network", 2)
        cap("Rețea de dosare: trei solicitanți diferiți, același cont de încasare", 5)
        cap("Fiecare dosar a trecut individual toate verificările; doar comparația între dosare arată legătura", 5.5)

        # 5. live room
        go(f"#/live/{DEMO_CASE}", 2.5)
        cap("Live Room: analistul și clientul pe același ecran", 3.5)
        page.get_by_role("button", name="Pornește demo-ul ghidat").click()
        cap("Analiza găsește o întrebare deschisă și cere exact documentul care lipsește", 5)
        page.evaluate(CAPTION_JS, "Clientul trimite extrasul complet; dosarul se reanalizează automat")
        page.get_by_text("Documentele tale au clarificat dosarul").wait_for(timeout=40000)
        time.sleep(1.5)
        cap("De la 2 întrebări deschise la 0. Fiecare pas e în jurnalul de audit, înlănțuit criptografic.", 6)
        page.mouse.wheel(0, 600); time.sleep(0.6)
        cap("Net pe fluturaș = suma celor două tranșe din extras; fiecare tranșă se deschide în PDF", 5.5)
        page.mouse.wheel(0, -600)

        # 6. batch
        go("#/batch", 1.8)
        page.get_by_role("button", name="Pornește lotul").click()
        cap("Tot portofoliul prin motorul complet: reguli, agenți, critic, planificator, criminalistică", 5)
        cap("96 de dosare în aproximativ două secunde, măsurat pe acest laptop, fără LLM", 5)

        # 7. compliance
        go("#/compliance", 2)
        cap("Pachet EU AI Act generat din sistem: ce e acoperit, ce e parțial, ce rămâne de făcut de bancă", 6)

        # 8. client portal
        page.locator("button[title='Ieșire']").click(); time.sleep(1)
        login("client")
        cap("Portalul clientului: vede stadiul dosarului și ce mai are de trimis, nu verdictele interne", 6)

        # 9. close
        page.locator("button[title='Ieșire']").click(); time.sleep(1)
        login(USER)
        page.goto(f"{BASE}/#/pitch?slide=8"); page.reload(); time.sleep(2)
        cap("Produs, nu prototip: portal, live room, audit, conformitate, rulează în Docker", 5.5)
        page.keyboard.press("ArrowRight"); cap("Date private procesate local, plafon de cost, decizia rămâne la om", 5)
        cap("", 0.8)

        video = page.video.path()
        ctx.close()
        browser.close()

    webm = OUT / "casegraph_demo.webm"
    shutil.move(video, webm)
    mp4 = OUT / "casegraph_demo.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium", "-movflags", "+faststart", str(mp4)], check=True)
    shutil.rmtree(OUT / "raw", ignore_errors=True)
    print(mp4)


if __name__ == "__main__":
    main()
