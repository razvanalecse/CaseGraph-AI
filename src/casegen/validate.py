"""Automated dataset validation.

    python -m casegen.validate data

Checks: every printed truth value is present in the PDF text; identifiers pass
their checksums; every family appears in every split; finding labels cover all
14 rules; held-out templates are not used in dev/val.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import pymupdf

from casegraph import romania as ro
from casegraph.models import RULE_IDS


NOT_GENERATED = {"real", "realforms", "uploads", "external", "scanned"}   # annotated real cases, uploads, copies


def case_dirs(root: Path):
    return sorted(p.parent for p in root.rglob("case.json") if not NOT_GENERATED & set(p.relative_to(root).parts))


def validate_case(case_dir: Path) -> list[str]:
    errors = []
    manifest = json.loads((case_dir / "case.json").read_text())
    texts = {}
    for name in manifest["documents"]:
        with pymupdf.open(case_dir / "docs" / name) as doc:
            texts[name] = "\n".join(page.get_text() for page in doc)
    if not (case_dir / "truth" / "claims.json").exists():  # demo cases (loans, property, co-borrower) are scored by their tests
        if "DOCUMENT SINTETIC" not in "".join(texts.values()):
            errors.append(f"{case_dir.name}: synthetic footer missing")
        return errors
    for c in json.loads((case_dir / "truth" / "claims.json").read_text()):
        if c["printed"] not in texts.get(c["doc_file"], ""):
            errors.append(f"{case_dir.name}: '{c['printed']}' ({c['key']}) not found in {c['doc_file']}")
        if c["key"] == "cnp" and not ro.cnp_is_valid(c["value"]):
            errors.append(f"{case_dir.name}: invalid CNP {c['value']}")
        if c["key"] == "employer_cui" and not ro.cui_is_valid(c["value"]):
            errors.append(f"{case_dir.name}: invalid CUI {c['value']}")
        if c["key"] == "iban" and not ro.iban_is_valid(c["value"]):
            errors.append(f"{case_dir.name}: invalid IBAN {c['value']}")
    fpath = case_dir / "truth" / "findings.json"            # the network scenario has claims but no findings
    findings = json.loads(fpath.read_text()) if fpath.exists() else None
    if findings is not None and sorted(f["rule_id"] for f in findings) != RULE_IDS:
        errors.append(f"{case_dir.name}: findings do not cover R01..R14")
    if "DOCUMENT SINTETIC" not in "".join(texts.values()):
        errors.append(f"{case_dir.name}: synthetic footer missing")
    return errors


def validate(root: Path) -> list[str]:
    errors = []
    coverage = defaultdict(set)
    templates = defaultdict(set)
    for d in case_dirs(root):
        m = json.loads((d / "case.json").read_text())
        if m["split"] in ("dev", "val", "test") and not m["family"].startswith("demo"):   # benchmark families only
            coverage[m["split"]].add(m["family"])
            templates[m["split"]].add(m["template"])
        errors += validate_case(d)
    families = set().union(*coverage.values()) if coverage else set()
    for split, fams in coverage.items():
        missing = families - fams
        if missing:
            errors.append(f"split {split} missing families {sorted(missing)}")
    if "D" in templates.get("dev", set()) | templates.get("val", set()):
        errors.append("held-out template D used in dev/val")
    return errors


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
    errors = validate(root)
    n = len(case_dirs(root))
    if errors:
        print(f"{len(errors)} problems in {n} cases")
        for e in errors[:50]:
            print(" -", e)
        sys.exit(1)
    print(f"ok: {n} cases valid")


if __name__ == "__main__":
    main()
