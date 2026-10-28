"""Bounded, process-local cache of raw PDF extractions, never decisions or AI output.

Each lookup hashes the current bytes. Cached values are copied before analyst
corrections are applied, so a correction/template edit takes effect immediately.
Case ID and resolved filename isolate provenance. A process restart drops the cache.
"""
from __future__ import annotations

import copy
import hashlib
import threading
from collections import OrderedDict
from pathlib import Path


class DocumentReadCache:
    def __init__(self, capacity: int = 128):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._entries = OrderedDict()
        self._lock = threading.RLock()

    def read(self, case_id: str, path: Path):
        from casegraph import learning
        from casegraph.extract.pdf_parser import extract_document
        path = Path(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        key = (case_id, str(path.resolve()), digest)
        with self._lock:
            cached = self._entries.get(key)
            hit = cached is not None
            if hit:
                self._entries.move_to_end(key)
                ex = copy.deepcopy(cached)
            else:
                ex = extract_document(case_id, path, apply_learning=False)
                # Never retain a read racing with a replacement of the file.
                if ex.document.sha256 == digest:
                    # Drop superseded versions of this document immediately.
                    for old in list(self._entries):
                        if old[:2] == key[:2]:
                            del self._entries[old]
                    self._entries[key] = copy.deepcopy(ex)
                    while len(self._entries) > self.capacity:
                        self._entries.popitem(last=False)
        learning.apply(ex)
        return ex, hit

    def discard_case(self, case_id: str):
        with self._lock:
            for key in list(self._entries):
                if key[0] == case_id:
                    del self._entries[key]

    def clear(self):
        with self._lock:
            self._entries.clear()


DOCUMENT_READ_CACHE = DocumentReadCache()


def extract_cached_case(case_id: str, docs_dir: Path, cache=None, stats: dict | None = None):
    cache = DOCUMENT_READ_CACHE if cache is None else cache
    extractions = []
    counts = {"parsed": 0, "reused": 0}
    for path in sorted(Path(docs_dir).glob("*.pdf")):
        ex, reused = cache.read(case_id, path)
        extractions.append(ex)
        counts["reused" if reused else "parsed"] += 1
    if stats is not None:
        stats.update(counts)
    return extractions
