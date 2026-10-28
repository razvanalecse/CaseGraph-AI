"""One command for the evidence: run the tests and every free benchmark again, compare each number with the
recorded report it comes from, and write a table.

    make verify          # about a minute; no API key, no network, no cost
    make verify-full     # also forensics on 240 + 200 real Kleister reports (several minutes)

Writes reports/verify/VERIFY.md and reports/verify/verify.json. Exits 1 if a test fails or a re-run number
differs from the recorded one. Steps whose data is not on this machine are listed as skipped, with the
command that builds the data.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "verify"
PY = sys.executable
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "CASEGRAPH_LLM_MODE": "replay", "ANTHROPIC_API_KEY": ""}
FULL = "--full" in sys.argv

rows: list[dict] = []          # one row per number in the table
steps: list[dict] = []         # one entry per command run


def sh(name: str, args: list[str], timeout: int = 1800) -> tuple[bool, str, float]:
    t0 = time.perf_counter()
    p = subprocess.run([PY, *args], cwd=ROOT, env=ENV, capture_output=True, text=True, timeout=timeout)
    secs = round(time.perf_counter() - t0, 1)
    out = p.stdout + p.stderr
    shown = "python -c <script>" if args[0] == "-c" else "python " + " ".join(a.replace(str(ROOT) + "/", "") for a in args)
    steps.append({"step": name, "command": shown, "ok": p.returncode == 0, "seconds": secs})
    print(f"[{'ok' if p.returncode == 0 else 'FAIL'}] {name} ({secs} s)", flush=True)
    return p.returncode == 0, out, secs


def skip(name: str, why: str) -> None:
    steps.append({"step": name, "skipped": why})
    print(f"[skip] {name}: {why}", flush=True)


def row(area: str, what: str, now, recorded, source: str, fmt=lambda v: v) -> None:
    same = recorded is None or now == recorded
    rows.append({"area": area, "what": what, "now": now, "recorded": recorded, "same": same, "source": source,
                 "now_s": fmt(now), "recorded_s": "—" if recorded is None else fmt(recorded)})


def pct(v) -> str:
    return f"{v * 100:.1f}%"


def load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ steps

def tests() -> None:
    t0 = time.perf_counter()
    p = subprocess.run([str(ROOT / ".venv/bin/pytest"), "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=ENV,
                       capture_output=True, text=True)
    secs = round(time.perf_counter() - t0, 1)
    m = re.search(r"(\d+) passed", p.stdout)
    f = re.search(r"(\d+) failed", p.stdout)
    steps.append({"step": "tests", "command": "pytest -q", "ok": p.returncode == 0, "seconds": secs})
    print(f"[{'ok' if p.returncode == 0 else 'FAIL'}] tests ({secs} s)", flush=True)
    row("Teste", "teste automate trecute", f"{m.group(1) if m else 0} trecute, {f.group(1) if f else 0} picate", None, "tests/")
    if p.returncode:
        rows[-1]["same"] = False


def lint() -> None:
    ok, out, _ = sh("lint (pyflakes)", ["-m", "pyflakes", "src", "tests", "scripts"])
    n = len([l for l in out.splitlines() if l.strip()])
    row("Teste", "avertismente de lint (nume nedefinite, importuri nefolosite)", n, 0, "make lint")


def findings() -> None:
    for split, root, rec in [("held-out (șablon D, nefolosit la dezvoltare)", "data/heldout/test", "bench_test.json"),
                             ("validare", "data/synthetic/val", "bench_val.json")]:
        if not (ROOT / root).exists():
            skip(f"findings {split}", f"{root} lipsește; îl construiește: python -m casegen.build --out data")
            continue
        out = OUT / f"findings_{Path(root).name}.json"
        ok, _, _ = sh(f"findings {split}", ["-m", "casegraph.bench.findings", root, "--out", str(out)])
        if not ok:
            continue
        now = load(out)["systems"]["B3"]["metrics"]
        old = (load(ROOT / "reports" / rec) or {}).get("systems", {}).get("B3", {}).get("metrics", {})
        src = f"reports/{rec}"
        row("Verificări încrucișate", f"acuratețea stării, {split}", round(now["status_accuracy"], 4), _r(old.get("status_accuracy")), src, pct)
        row("Verificări încrucișate", f"rată de alarme false, {split}", round(now["false_positive_rate"], 4), _r(old.get("false_positive_rate")), src, pct)
        row("Verificări încrucișate", f"recall pe probleme reale, {split}", round(now["flag_recall"], 4), _r(old.get("flag_recall")), src, pct)
        row("Verificări încrucișate", f"explicații fără dovezi acceptate, {split}", round(now["unsupported_resolution_rate"], 4),
            _r(old.get("unsupported_resolution_rate")), src, pct)


def _r(v):
    return None if v is None else round(v, 4)


def extraction() -> None:
    root = "data/heldout/test"
    if not (ROOT / root).exists():
        return skip("extraction held-out", f"{root} lipsește; python -m casegen.build --out data")
    out = OUT / "extraction_test.json"
    ok, _, _ = sh("extraction held-out", ["-m", "casegraph.bench.extraction", root, "--out", str(out)])
    if not ok:
        return
    now, old = load(out), load(ROOT / "reports/extraction_test.json") or {}
    src = "reports/extraction_test.json"
    row("Citirea documentelor", "valori citite corect (held-out)", f"{now['claims_correct']}/{now['claims_total']}",
        f"{old['claims_correct']}/{old['claims_total']}" if old else None, src)
    row("Citirea documentelor", "tranzacții găsite (held-out)", f"{now['tx_correct']}/{now['tx_total']}",
        f"{old['tx_correct']}/{old['tx_total']}" if old else None, src)
    row("Citirea documentelor", "documente clasificate corect", f"{now['docs_classified']}/{now['docs_total']}",
        f"{old['docs_classified']}/{old['docs_total']}" if old else None, src)


def forensics() -> None:
    if not (ROOT / "data/forensics/labels.json").exists():
        return skip("forensics", "documentele falsificate lipsesc; python -m casegen.tamper")
    out = OUT / "forensics.json"
    args = ["-m", "casegraph.bench.forensics", "--out", str(out)] + ([] if FULL else ["--kleister", "0", "--no-heldout-real"])
    ok, _, _ = sh("forensics" + (" (complet)" if FULL else ""), args)
    if not ok:
        return
    now, old = load(out), load(ROOT / "reports/forensics.json") or {}
    src = "reports/forensics.json"
    det = lambda d: f"{sum(v['detected'] for v in d.values())}/{sum(v['files'] for v in d.values())}"
    row("Documente falsificate", "falsuri detectate la nivelul așteptat", det(now["detection"]), det(old["detection"]) if old else None, src)
    c, o = now["cover_original_recovered"], old.get("cover_original_recovered")
    row("Documente falsificate", "suma originală recuperată sub casetă", f"{c['recovered']}/{c['of']}",
        f"{o['recovered']}/{o['of']}" if o else None, src)
    for name, label in [("synthetic_clean", "documente curate generate"), ("bankstatemently_real", "extrase reale publice"),
                        ("ro_templates_real", "formulare reale de bancă RO"), ("kleister_real", "rapoarte reale Kleister (folosite la praguri)"),
                        ("kleister_real_heldout", "rapoarte reale Kleister noi")]:
        if name in now["false_alarms"] and now["false_alarms"][name]["files"]:
            n, r = now["false_alarms"][name], old.get("false_alarms", {}).get(name)
            row("Documente falsificate", f"alarme mari pe {label}", f"{n['high']}/{n['files']}",
                f"{r['high']}/{r['files']}" if r else None, src)


def kleister_replay() -> None:
    if not (ROOT / "data/external/kleister/dev-0").exists() or not (ROOT / "replay").exists():   # PDFs download on demand
        return skip("Kleister cu agentul AI (din înregistrări)",
                    "lipsesc rapoartele Kleister sau înregistrările replay/; vezi JURY.md, întrebarea despre reproducere")
    for label, args, rec in [
        ("agent AI + reguli, 50 rapoarte noi (270–320)", ["--start", "270", "--n", "50", "--llm", "replay", "--vision", "auto"], "kleister_heldout9_llm.json"),
        ("doar reguli, aceleași 50 rapoarte", ["--start", "270", "--n", "50"], "kleister_heldout9_rules.json")]:
        out = OUT / ("k_" + rec)
        ok, _, _ = sh(f"Kleister {label}", ["-m", "casegraph.bench.kleister", "score", *args, "--out", str(out)])
        if not ok:
            continue
        now, old = load(out)["total"], (load(ROOT / "reports" / rec) or {}).get("total")
        f = lambda t: f"{t['correct']}/{t['total']} ({t['correct'] / t['total'] * 100:.1f}%)"
        row("Rapoarte reale (Kleister)", label, f(now), f(old) if old else None, f"reports/{rec}")


def coordinator() -> None:
    code = r"""
import json, tempfile
from datetime import date
from pathlib import Path
from casegraph import adjacent, store
store.DB_PATH = Path(tempfile.mkdtemp()) / "c.db"
adjacent.anaf_check = lambda cui, name: {"status": "ANAF indisponibil", "error": "offline"}
from casegraph.coordinator import coordinate
res = {}
for cid, d in [("s01-00-m", "data/synthetic/dev/s01-00-m"), ("s08-00-m", "data/synthetic/dev/s08-00-m"), ("f01-00-m", "data/synthetic/forensics/f01-00-m"),
                ("c01-00-m", "data/synthetic/checklist/c01-00-m"), ("r01-00-m", "data/synthetic/checklist/r01-00-m"),
                ("p01-00-m", "data/synthetic/checklist/p01-00-m")]:
    meta = json.loads(Path(d, "case.json").read_text())
    out = coordinate(cid, Path(d) / "docs", date.fromisoformat(meta["case_date"]))
    res[cid] = {"routing": out["final"]["routing"], "steps": [s["tool"] for s in out["steps"]]}
print("RESULT" + json.dumps(res))
"""
    ok, out, _ = sh("coordinator, șase dosare", ["-c", code])
    if not ok:
        return
    res = json.loads(out.split("RESULT", 1)[1])
    for cid, label, want in [("s01-00-m", "dosar curat", "clear"), ("s08-00-m", "tranzacții lipsă", "request_evidence"),
                             ("f01-00-m", "adeverință falsificată", "human_review"), ("c01-00-m", "titular și codebitor", "clear"),
                             ("r01-00-m", "refinanțarea a trei credite", "request_evidence"),
                             ("p01-00-m", "imobil cu date diferite între documente", "human_review")]:
        row("Agent coordonator", f"traseu pe {label} ({len(res[cid]['steps'])} pași)", res[cid]["routing"], want, "tests/test_coordinator.py")


def coordinator_ai() -> None:
    rec = ROOT / "reports" / "coordinator_ai.json"
    if not rec.exists():
        return skip("coordonator cu Claude", "nu există o rulare înregistrată (scripts/record_coordinator_ai.py --mode live)")
    if json.loads(rec.read_text()).get("format") != "tool_use":
        return skip("coordonator cu Claude", "înregistrarea e din versiunea anterioară a agentului; se reface cu "
                    "scripts/record_coordinator_ai.py --mode live")
    ok, out, _ = sh("coordonator cu Claude, din înregistrări", ["scripts/record_coordinator_ai.py", "--mode", "replay"])
    if not ok:
        return
    lines = [l for l in out.splitlines() if "steps chosen by Claude" in l]
    same = sum("same steps as recorded: True" in l for l in lines)
    free = all(" 0 live " in l for l in lines)
    row("Agent coordonator", "Claude alege pașii (rulare înregistrată): aceiași pași la reluare", f"{same}/{len(lines)}",
        f"{len(lines)}/{len(lines)}", "reports/coordinator_ai.json")
    row("Agent coordonator", "reluarea rulării cu Claude e gratuită (0 apeluri plătite)", "da" if free else "NU", "da", "replay/")


# ------------------------------------------------------------------ report

def write() -> bool:
    ok = all(r["same"] for r in rows) and all(s.get("ok", True) for s in steps)
    when = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# Verificare CaseGraph AI · {when}", "",
             f"Rezultat: **{'totul se reproduce' if ok else 'DIFERENȚE, vezi rândurile marcate cu ✗'}**. "
             "Fără cheie API, fără rețea, fără cost. Cifrele cu agentul AI vin din răspunsurile înregistrate (`replay/`).", "",
             "| Zonă | Ce se măsoară | Acum | Înregistrat | | Sursa |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['area']} | {r['what']} | {r['now_s']} | {r['recorded_s']} | {'✓' if r['same'] else '✗'} | `{r['source']}` |" for r in rows]
    lines += ["", "## Pași rulați", "", "| Pas | Comandă | Timp |", "|---|---|---|"]
    lines += [f"| {s['step']} | `{s.get('command', '')}` | {s['seconds']} s |" if "skipped" not in s
              else f"| {s['step']} | sărit: {s['skipped']} | — |" for s in steps]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "VERIFY.md").write_text("\n".join(lines) + "\n")
    (OUT / "verify.json").write_text(json.dumps({"when": when, "ok": ok, "full": FULL, "rows": rows, "steps": steps},
                                                ensure_ascii=False, indent=1, default=str))
    print("\n".join(lines))
    return ok


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for step in (tests, lint, findings, extraction, forensics, kleister_replay, coordinator, coordinator_ai):
        step()
    sys.exit(0 if write() else 1)
