"""Content invalidation, correction freshness and isolation for incremental parsing."""
import os
import shutil
from pathlib import Path

from casegraph import learning
from casegraph.extract.incremental import DocumentReadCache, extract_cached_case

ROOT = Path(__file__).resolve().parents[1]
SOURCE = next((ROOT / "data/synthetic/dev/s01-00-m/docs").glob("*.pdf"))


def test_reuses_raw_extraction_without_mutating_cached_claims(tmp_path):
    path = tmp_path / "document.pdf"
    shutil.copyfile(SOURCE, path)
    cache = DocumentReadCache()
    first, hit = cache.read("case", path)
    assert not hit
    original = first.claims[0].value
    first.claims[0].value = "not a cached value"
    second, hit = cache.read("case", path)
    assert hit and second.claims[0].value == original
    assert second is not first


def test_changed_bytes_invalidate_even_with_same_size_and_mtime(tmp_path):
    path = tmp_path / "document.pdf"
    original = SOURCE.read_bytes()
    path.write_bytes(original + b"\n% revision A\n")
    cache = DocumentReadCache()
    first, _ = cache.read("case", path)
    stat = path.stat()
    path.write_bytes(original + b"\n% revision B\n")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    second, hit = cache.read("case", path)
    assert path.stat().st_size == stat.st_size
    assert not hit and first.document.sha256 != second.document.sha256


def test_learning_reapplied_after_cache_hit(tmp_path, monkeypatch):
    path = tmp_path / "document.pdf"
    shutil.copyfile(SOURCE, path)
    cache = DocumentReadCache()
    monkeypatch.setattr(learning, "apply", lambda ex: None)
    first, _ = cache.read("case", path)
    def correction(ex):
        ex.claims[0].value = "current analyst correction"
    monkeypatch.setattr(learning, "apply", correction)
    second, hit = cache.read("case", path)
    assert hit and second.claims[0].value == "current analyst correction"
    assert first.claims[0].value != second.claims[0].value


def test_case_provenance_and_bounded_eviction(tmp_path):
    path = tmp_path / "document.pdf"
    shutil.copyfile(SOURCE, path)
    cache = DocumentReadCache(capacity=1)
    a, _ = cache.read("case-a", path)
    b, hit = cache.read("case-b", path)
    assert not hit and a.document.case_id != b.document.case_id
    _, hit = cache.read("case-a", path)
    assert not hit


def test_removed_documents_are_not_returned(tmp_path):
    path = tmp_path / "document.pdf"
    shutil.copyfile(SOURCE, path)
    cache = DocumentReadCache()
    assert len(extract_cached_case("case", tmp_path, cache)) == 1
    path.unlink()
    assert extract_cached_case("case", tmp_path, cache) == []


def test_erasure_discards_case_extractions(tmp_path):
    path = tmp_path / "document.pdf"
    shutil.copyfile(SOURCE, path)
    cache = DocumentReadCache()
    cache.read("case-a", path)
    cache.read("case-b", path)
    cache.discard_case("case-a")
    _, hit = cache.read("case-a", path)
    assert not hit
    _, hit = cache.read("case-b", path)
    assert hit
