"""Record the full product tour (~5 minutes): every screen, with chapter cards and captions.

    .venv/bin/python scripts/record_tour.py            # app must run on http://localhost:8000
Output: demo/casegraph_tur_complet.mp4

Only fictitious demo cases are shown. The LLM agents stay off, so recording costs nothing. Everything the
tour changes (queue assignments, the Live Room case) is put back at the end.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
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
PASSWORD = "demo"

CAPTION_JS = """t => {
  let d = document.getElementById('__cap');
  if (!d) {
    d = document.createElement('div'); d.id = '__cap';
    Object.assign(d.style, {position: 'fixed', left: '50%', bottom: '24px', transform: 'translateX(-50%)', zIndex: 99999,
      background: 'rgba(11,16,32,.92)', color: '#fff', padding: '12px 24px', borderRadius: '14px',
      font: '600 19px Inter, system-ui, sans-serif', maxWidth: '80%', textAlign: 'center', lineHeight: '1.35',
      boxShadow: '0 12px 32px rgba(0,0,0,.35)', border: '1px solid rgba(129,144,255,.45)', transition: 'opacity .25s'});
    document.body.appendChild(d);
  }
  d.style.opacity = t ? '1' : '0'; d.textContent = t;
}"""

CHAPTER_JS = """([n, title, sub]) => {
  let d = document.getElementById('__chap');
  if (!d) { d = document.createElement('div'); d.id = '__chap'; document.body.appendChild(d); }
  Object.assign(d.style, {position: 'fixed', inset: '0', zIndex: 100000, display: 'flex', flexDirection: 'column',
    alignItems: 'center', justifyContent: 'center', background: 'radial-gradient(900px 500px at 50% 40%, #1e2a6e, #070b1a)',
    color: '#fff', fontFamily: 'Inter, system-ui, sans-serif', opacity: '1', transition: 'opacity .4s'});
  d.innerHTML = `<div style="font-size:15px;letter-spacing:.35em;color:#8b9bff;font-weight:700">CAPITOLUL ${n}</div>
    <div style="margin-top:14px;font-size:54px;font-weight:800">${title}</div>
    <div style="margin-top:14px;font-size:21px;color:#b8c2e8;max-width:900px;text-align:center;line-height:1.4">${sub}</div>`;
}"""

HIDE_CHAPTER_JS = "() => { const d = document.getElementById('__chap'); if (d) { d.style.opacity = '0'; setTimeout(() => d.remove(), 400) } }"

_auth: dict[str, str] = {}


def post(path: str, body: bytes = b"{}"):
    req = urllib.request.Request(BASE + path, data=body, method="POST", headers={"Content-Type": "application/json", **_auth})
    return urllib.request.urlopen(req, timeout=120).read()


def main():
    OUT.mkdir(exist_ok=True)
    tok = json.loads(post("/api/auth/login", json.dumps({"username": "supervizor", "password": PASSWORD}).encode()))["token"]
    _auth["Authorization"] = f"Bearer {tok}"
    post("/api/cases/f01-00-m/investigate", b'{"system": "B3", "use_llm": false}')
    post("/api/live/s03-01-t/restart")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(OUT / "raw_tour"),
                                  record_video_size={"width": W, "height": H}, device_scale_factor=1)
        page = ctx.new_page()

        def cap(text: str, secs: float):
            page.evaluate(CAPTION_JS, text)
            time.sleep(secs)

        def chapter(n: int, title: str, sub: str, secs: float = 3.2):
            page.evaluate(CAPTION_JS, "")
            page.evaluate(CHAPTER_JS, [n, title, sub])
            time.sleep(secs)
            page.evaluate(HIDE_CHAPTER_JS)
            time.sleep(0.5)

        def go(hash_: str, wait: float = 1.6):
            page.evaluate(CAPTION_JS, "")
            page.evaluate(f"location.hash = '{hash_}'")
            time.sleep(wait)

        def login(user: str):
            page.goto(BASE + "/"); time.sleep(1.2)
            page.fill("input >> nth=0", user)
            page.type("input[type=password]", PASSWORD, delay=90)
            page.click("button:has-text('Intră')"); time.sleep(1.8)

        def logout():
            page.locator("button[title='Ieșire']").first.click(); time.sleep(1)

        # 0. intro
        page.goto(BASE + "/"); time.sleep(0.8)
        chapter(0, "CaseGraph AI", "Verificarea dosarelor de credit: agenți AI care propun, cod care verifică, om care decide. "
                                   "Tot ce vezi e aplicația reală, pe dosare demo fictive.", 4.5)
        time.sleep(3.5)
        cap("Încă de la intrare: rezultatele măsurate pe documente reale, nu promisiuni", 4.5)
        cap("Autentificare cu roluri: operator, supervizor, administrator și client; 2FA pentru conturile sensibile", 2.5)
        page.fill("input >> nth=0", "supervizor"); page.type("input[type=password]", PASSWORD, delay=90)
        page.click("button:has-text('Intră')"); time.sleep(1.8)

        # 1. dashboard
        chapter(1, "Dashboard", "Punctul de plecare al zilei pentru fiecare analist")
        cap("„Azi”: dosarele mele, cele peste termen, ce așteaptă clientul și următorul dosar recomandat", 5)
        cap("Următorul dosar recomandat se deschide cu un clic; alertele și activitatea recentă sunt alături", 4.5)
        page.mouse.wheel(0, 420); time.sleep(0.6)
        cap("Munca preluată de sistem până acum, în ore și în lei, numărată din activitatea reală", 5)
        page.mouse.wheel(0, 220); time.sleep(0.6)
        cap("Indicatorii portofoliului, calculați din analizele reale: documente editate, legături între dosare, coada de lucru", 5)
        page.mouse.wheel(0, -640)

        # 2. intake
        chapter(2, "Dosar nou", "Verificare la primire: aplicația înțelege documentele înainte ca dosarul să existe")
        go("#/intake", 1.5)
        page.get_by_role("button", name="Adeverință și fluturaș editate sub casetă albă").click()
        cap("Clientul trimite PDF-urile; fiecare e recunoscut automat, cu miniatură și datele cheie", 4.5)
        page.get_by_text("lucruri de știut").first.wait_for(timeout=20000)
        cap("CNP, CUI și IBAN cu cifra de control verificată; documentele obligatorii bifate pe loc", 5)
        cap("Și, înainte de orice analiză: două documente au fost editate după emitere", 4.5)
        page.mouse.wheel(0, 500); time.sleep(0.5)
        cap("Fișierele se citesc temporar; la creare pot fi anonimizate local, iar cererile pentru documentele lipsă pleacă automat", 5)
        page.mouse.wheel(0, -500)

        # 2b. mixed pile
        chapter(3, "Teanc de documente", "30 de PDF-uri amestecate, de la 6 clienți, devin dosare gata analizate")
        go("#/pile", 1.5)
        page.get_by_role("button", name="Sortează teancul demo").click()
        cap("Fișiere cu nume de scaner, în orice ordine: agenții citesc și recunosc fiecare document", 3.5)
        page.get_by_text("solicitanți găsiți").wait_for(timeout=30000); time.sleep(0.8)
        cap("Grupate pe client după CNP, IBAN sau nume; ce lipsește sau se repetă e semnalat", 5)
        page.get_by_role("button", name="Creează și analizează").click()
        page.get_by_text("dosare create, anonimizate").wait_for(timeout=120000); time.sleep(0.8)
        cap("Șase dosare create, anonimizate, analizate și puse în coadă în mai puțin de o secundă", 5.5)

        # 3. cases
        chapter(4, "Dosare", "Toate dosarele, ordonate după prioritate")
        go("#/cases", 1.8)
        cap("Filtre rapide: la analist, cer documente, documente editate, legate în rețea, peste termen", 4.5)
        page.get_by_role("button", name="Documente editate").first.click(); time.sleep(1)
        cap("Fiecare rând arată verdictul, întrebările deschise, semnalele, analistul și termenul SLA", 4)
        page.get_by_role("button", name="Toate").first.click(); time.sleep(0.6)
        cap("Acțiuni în masă: reanalizează, preia, export CSV", 3)

        # 4. forensics
        chapter(5, "Criminalistică documentară", "Ce vede omul pe ecran nu e întotdeauna ce scrie în fișier")
        go("#/case/f01-00-m/forensics", 2.5)
        cap("Un dosar în care toate regulile trec. Detectorul găsește o casetă albă peste salariu.", 5)
        cap("Pe ecran 11.407,50 lei; sub casetă, în fișier, 9.126,00 lei — exact salariul din extrasul de cont", 6)
        page.mouse.wheel(0, 650); time.sleep(0.6)
        cap("Zona editată, încercuită direct pe pagină. Testat: 179 din 179 de falsuri prinse", 5)
        page.mouse.wheel(0, -650)

        # 5. agents in action
        chapter(6, "Agenții la lucru", "Opt agenți analizează un dosar, pas cu pas")
        go("#/case/s03-01-t/arena", 2)
        cap("Salariul a venit în două tranșe: o comparație simplă ar da alarmă falsă", 3.5)
        page.get_by_role("button", name="Lansează investigația").click()
        cap("Dispecer, citire documente, identitate, reguli, investigator, critic, planificator, raportor", 6)
        cap("Investigatorul testează explicații; criticul le contestă; nimic nu intră în dosar fără dovadă", 6)
        time.sleep(2)
        page.mouse.wheel(0, -2000); time.sleep(0.5)
        cap("„Dosarul pe scurt”: unde e, de ce și pasul următor, în cuvinte simple", 5)
        page.get_by_role("button", name="Fișă de credit").click(); time.sleep(1.8)
        cap("Fișa de credit precompletată: 26 de câmpuri, fiecare cu sursa în documente; zero tastare", 5.5)
        page.keyboard.press("Escape"); time.sleep(0.5)
        page.get_by_role("button", name="Istoric și cereri").click(); time.sleep(1.5)
        cap("Istoricul: ce s-a schimbat între analize, cererile către client și notițele analistului", 5)

        # 6. live room
        chapter(7, "Sesiune cu clientul", "Analistul și clientul pe același ecran")
        post("/api/live/s03-01-t/restart")
        go("#/live/s03-01-t", 2.5)
        page.get_by_role("button", name="Pornește demo-ul ghidat").click()
        cap("Analiza găsește o întrebare deschisă și cere exact documentul care lipsește", 5)
        page.evaluate(CAPTION_JS, "Clientul trimite extrasul complet; dosarul se reanalizează automat")
        page.get_by_text("Documentele tale au clarificat dosarul").wait_for(timeout=60000)
        time.sleep(1)
        cap("De la 2 întrebări deschise la 0. Fiecare pas intră în jurnalul de audit, înlănțuit criptografic", 5.5)

        # 7. queue
        chapter(8, "Coada de lucru", "Fiecare dosar cu termen SLA, fiecare analist cu încărcarea lui")
        go("#/queue", 2)
        cap("Coloane: peste termen, neasignate, în lucru, așteaptă clientul; cronometru SLA pe fiecare dosar", 5)
        page.get_by_role("button", name="Distribuie automat").click(); time.sleep(1.5)
        cap("„Distribuie automat”: cele mai urgente dosare, mereu analistului cel mai liber", 5)

        # 8. network
        chapter(9, "Rețea de dosare", "Ce nu se vede când te uiți la un singur dosar")
        go("#/network", 2)
        cap("Aceeași persoană, același cont sau același document în dosare diferite", 4.5)
        cap("Dosarele cu cont comun au trecut individual toate verificările; doar rețeaua arată legătura", 5)
        page.get_by_role("button", name="Hartă completă").click(); time.sleep(1.2)
        cap("Harta completă: analistul marchează fiecare legătură ca explicată sau escaladată", 4.5)

        # 9. batch and policy simulation
        chapter(10, "Procesare în lot", "Tot portofoliul în câteva secunde și simularea unei politici noi")
        go("#/batch", 2)
        page.locator("select").nth(1).select_option("tolerances.certificate_max_age_days")
        page.locator("input[type=number]").first.fill("365")
        cap("Întrebarea unui manager de risc: ce s-ar întâmpla dacă am accepta adeverințe de până la un an?", 4)
        page.get_by_role("button", name="Simulează").click(); time.sleep(3)
        cap("96 de dosare reanalizate în ~2 secunde: 5 și-ar schimba verdictul. Nimic nu se salvează.", 6)

        # 10. agents page
        chapter(11, "Agenții AI", "Ce face fiecare agent și cât contează, măsurat")
        go("#/agents", 2)
        cap("Fluxul celor opt agenți, cu timpul real al fiecăruia; costul AI e plafonat", 4.5)
        page.mouse.wheel(0, 500); time.sleep(0.5)
        cap("Contribuția măsurată: de exemplu, fără investigator alarmele false cresc de 8 ori", 5)
        page.mouse.wheel(0, -500)

        # 10b. operational efficiency
        chapter(12, "Eficiență și economii", "Cât din munca repetitivă cu documente preiau agenții și cât valorează")
        go("#/efficiency", 2.2)
        cap("Numărat din activitatea reală: documente sortate, câmpuri copiate, verificări, cereri, comparații", 5.5)
        page.mouse.wheel(0, 330); time.sleep(0.6)
        cap("Calculatorul de economii: volumul lunar și costul orar ale băncii; costul AI e cel măsurat, ~$0,03 pe dosar", 6)
        page.mouse.wheel(0, 700); time.sleep(0.6)
        cap("Omul rămâne pe excepții: dosarele cu neconcordanțe, cu dovezile deja decupate", 4.5)
        page.mouse.wheel(0, -700)

        # 10b2. race
        chapter(13, "Manual vs. agenți", "Același dosar, în paralel: un analist și agenții")
        go("#/race", 1.5)
        page.get_by_role("button", name="Pornește cursa").click()
        cap("În stânga, pașii unui analist, cu timpi estimați; în dreapta, analiza reală a agenților", 6)
        page.get_by_text("ori mai repede").wait_for(timeout=60000)
        time.sleep(7)
        cap("Aproape o oră și un sfert de muncă manuală, față de câteva secunde, cu fișa de credit gata", 6)

        # 10b3. ask the portfolio
        chapter(14, "Întreabă portofoliul", "Întrebări în română despre toate dosarele, fără AI plătit")
        go("#/ask", 1.5)
        page.fill("input[placeholder^='ex.:']", "câte dosare cer documente și au extrasul incomplet?"); page.keyboard.press("Enter"); time.sleep(1.5)
        cap("Răspuns în câteva milisecunde, cu lista de dosare; „Am înțeles” arată exact cum a fost citită întrebarea", 6)
        page.get_by_role("button", name="top angajatori la dosarele la analist").click(); time.sleep(1.5)
        cap("Și agregări: media salariului, angajatorii cu cele mai multe dosare la analist", 4.5)

        # 10c. model card
        chapter(15, "Fișa modelului", "Ce face sistemul, cât de bine, unde greșește și cine decide")
        go("#/model", 2.2)
        cap("90,8% corect pe 50 de rapoarte financiare reale nevăzute, cu AI; 79,2% gratuit, pe 170", 5.5)
        cap("Valorile completate automat au 97,6% precizie; restul le confirmă analistul", 5)
        page.mouse.wheel(0, 900); time.sleep(0.6)
        cap("Limitările sunt scrise deschis; fișa se descarcă în PDF pentru validarea internă a modelului", 5)
        page.mouse.wheel(0, -900)

        # 11. governance
        chapter(16, "Guvernanță", "Monitorizare, conformitate EU AI Act, jurnal de audit")
        go("#/monitoring", 2.2)
        cap("Monitorizare: volum, verdicte, durata, suprascrieri umane și alerte automate la deviere", 5)
        go("#/compliance", 2)
        cap("Pachet EU AI Act generat din sistem: ce e acoperit, ce e parțial, ce rămâne de făcut", 5)
        go("#/audit", 2)
        cap("Jurnal de audit înlănțuit SHA-256: orice modificare a istoricului e detectată", 4.5)

        # 12. admin
        chapter(17, "Administrare", "Integrare cu sistemele băncii, securitate și GDPR")
        logout(); login("admin")
        go("#/integrations", 2)
        cap("Chei API pentru core banking și webhook-uri semnate HMAC, cu receptor de test integrat", 5)
        go("#/settings", 2)
        cap("Praguri, SLA-uri și plafonul de cost se schimbă fără repornire; totul intră în audit", 4)
        page.mouse.wheel(0, 900); time.sleep(0.6)
        cap("Autentificare în doi pași, retenție automată și ștergere GDPR cu certificat", 5)

        # 13. client portal
        chapter(18, "Portalul clientului", "Ce vede clientul: stadiul dosarului și un asistent care îl ghidează")
        post("/api/live/s03-01-t/restart")
        post("/api/cases/s03-01-t/requests", json.dumps({"kind": "request_full_statement", "rule_ids": ["R07"],
             "message": "Vă rugăm să transmiteți extrasul de cont complet pentru perioada 2026-05-15 - 2026-07-10."}).encode())
        logout(); login("client")
        cap("Clientul vede exact ce mai are de trimis; asistentul îl ghidează", 4.5)
        page.get_by_role("button", name="Asistentul tău").first.click(); time.sleep(1)   # the chat opens on request
        page.get_by_role("button", name="Cum obțin extrasul de cont?").click(); time.sleep(1.2)
        cap("„Cum obțin extrasul?” — pași concreți, și butonul „Încarcă” direct din conversație", 5.5)
        page.fill("input[placeholder='Scrie o întrebare…']", "în ce stadiu e dosarul meu?"); page.keyboard.press("Enter"); time.sleep(1.2)
        cap("Răspunsurile vin din dosarul real, fără AI plătit: cost zero și nimic inventat", 5)
        page.get_by_role("button", name="Vreau să vorbesc cu un analist").first.click(); time.sleep(1.2)
        cap("„Vreau să vorbesc cu un analist” — analistul primește imediat notificare", 4)
        page.get_by_role("button", name="Analistul tău").click(); time.sleep(0.6)
        page.fill("input[placeholder='Mesaj pentru analist…']", "Bună ziua! Extrasul îl am doar pe hârtie. E în regulă dacă îl scanez?")
        page.keyboard.press("Enter"); time.sleep(1)
        cap("Mesaje directe client ↔ analist; analistul răspunde din dosar, clientul primește notificare", 5)

        # 14. close
        logout(); login("supervizor")
        page.goto(f"{BASE}/#/pitch?slide=7"); page.reload(); time.sleep(2)
        cap("Ce nu vede nimeni altcineva: documente editate, rețele între dosare, portofoliul în secunde", 5.5)
        page.keyboard.press("ArrowRight"); time.sleep(0.6)
        cap("Produs, nu prototip: rulează local sau în Docker, cu date care nu pleacă din bancă", 5.5)
        page.goto(f"{BASE}/#/pitch?slide=10"); page.reload(); time.sleep(2)
        cap("Ce câștigă banca: ore de analist eliberate și costul AI, din cifrele măsurate", 6)
        page.evaluate(CAPTION_JS, "")
        chapter(19, "CaseGraph AI", "Agenții propun · codul verifică · omul decide", 4)

        video = page.video.path()
        ctx.close()
        browser.close()

    webm = OUT / "casegraph_tur_complet.webm"
    shutil.move(video, webm)
    mp4 = OUT / "casegraph_tur_complet.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "22", "-preset", "medium", "-movflags", "+faststart", str(mp4)], check=True)
    shutil.rmtree(OUT / "raw_tour", ignore_errors=True)
    webm.unlink(missing_ok=True)
    # put back what the tour changed
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from casegraph import demo
    demo.reset()                                     # due dates, assignments and the client case back to the demo start
    post("/api/live/s03-01-t/restart")
    print(mp4)


if __name__ == "__main__":
    main()
