"""Vercel Python entrypoint for /api and rewritten /api/* routes."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from gateway import handler

__all__ = ["handler"]
