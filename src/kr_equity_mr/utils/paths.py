"""Filesystem layout — single source of truth for paths."""

from __future__ import annotations

from pathlib import Path

# Repo root: this file is at <root>/src/kr_equity_mr/utils/paths.py
ROOT = Path(__file__).resolve().parents[3]

DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
CONFIG_DIR = ROOT / "config"

UNIVERSE_CACHE = DATA_DIR / "universe.pkl"

DEFAULT_STRATEGY_CONFIG = CONFIG_DIR / "strategy.example.yaml"
