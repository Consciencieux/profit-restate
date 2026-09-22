"""Shared paths and tiny helpers."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE = DATA / "cache"
RAW = DATA / "raw"
OUT = ROOT / "out"

for _p in (CACHE, RAW, OUT):
    _p.mkdir(parents=True, exist_ok=True)


def yuan_to_wan(x: float) -> float:
    return x / 10_000.0


def wan_round(x: float, nd: int = 1) -> float:
    return round(x, nd)
