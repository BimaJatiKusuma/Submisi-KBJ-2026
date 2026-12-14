"""Shared helpers for harness scripts."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "harness" / "config.yaml"


def load_config(path: Path | str = CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def log(event: str, **fields) -> None:
    """One JSON line on stderr, same shape as the application logs."""
    print(json.dumps({"ts": now_ms(), "event": event, **fields}), file=sys.stderr, flush=True)
