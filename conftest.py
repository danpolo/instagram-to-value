"""Puts the repo root and scripts/ on sys.path so tests/ can import `itv` and `quota_router`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
