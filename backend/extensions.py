"""Quart-Rate-Limiter singleton. Call limiter.init_app(app) in app.py."""

from quart_rate_limiter import RateLimiter

limiter = RateLimiter()
