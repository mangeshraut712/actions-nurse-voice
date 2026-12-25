"""Vercel Python entrypoint for /api and rewritten /api/* routes.

Vercel detects a Python function only when this file defines a top-level
``handler`` class that subclasses ``BaseHTTPRequestHandler``. Importing or
re-exporting ``handler`` from another module is not enough.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (HERE, ROOT):
    path = str(folder)
    if path not in sys.path:
        sys.path.insert(0, path)

from gateway import GatewayHandler


class handler(GatewayHandler, BaseHTTPRequestHandler):
    """Git-connected Vercel deploys load this class for /api and /api/*."""


__all__ = ["handler"]
