"""Configuration loading: YAML defaults, overridable by CASEGRAPH_CONFIG."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config" / "default.yaml"


@lru_cache(maxsize=4)
def load_config(path: str | None = None) -> dict:
    path = path or os.environ.get("CASEGRAPH_CONFIG") or str(DEFAULT_CONFIG)
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)
