import hashlib
import json

import pytest

from casegen.build import build
from casegen.validate import validate

SMALL_PLAN = [("dev", False), ("dev", True), ("test", True)]


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("data")
    manifests = build(out, base_seed=7, per_family_plan=SMALL_PLAN)
    return out, manifests


def _digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.pdf")):
        h.update(p.read_bytes())
    return h.hexdigest()


def test_dataset_validates(dataset):
    out, _ = dataset
    assert validate(out) == []


def test_same_seed_same_bytes(dataset, tmp_path):
    out, _ = dataset
    build(tmp_path, base_seed=7, per_family_plan=SMALL_PLAN)
    assert _digest(out) == _digest(tmp_path)


def test_twins_change_the_key_label(dataset):
    out, manifests = dataset
    # s04 main is Explained (gross/net); its twin is Contradicted.
    def r05(case):
        m = next(m for m in manifests if m.case_id == case)
        root = out / ("heldout" if m.split == "test" else "synthetic") / m.split / case
        return next(f for f in json.loads((root / "truth/findings.json").read_text()) if f["rule_id"] == "R05")
    assert r05("s04-00-m")["status"] == "explained"
    assert r05("s04-01-t")["status"] == "contradicted"


def test_heldout_uses_template_d_only(dataset):
    _, manifests = dataset
    assert {m.template for m in manifests if m.split == "test"} == {"D"}
    assert "D" not in {m.template for m in manifests if m.split != "test"}
