"""Hypercorn / ASGI entry point.

Usage:
    hypercorn asgi:app -c hypercorn.toml
"""
from app import app  # noqa: F401
