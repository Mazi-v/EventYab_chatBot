"""
Quart Backend — thin entry point.

Responsibilities: create the app, wire CORS, rate limiter, security hooks, and blueprints.
All business logic lives in config, services, router, routes/, and supporting modules.

Hypercorn target: app:app
"""

from routes.search import search_bp
from routes.feedback import feedback_bp
from routes.chat import chat_bp
from routes.health import health_bp
from extensions import limiter
import config
import logging
import os
import time
import uuid

from quart import Quart, g, jsonify, request
from quart_cors import cors

logger = logging.getLogger(__name__)

import services  # noqa: F401 — triggers Pinecone / model initialization at import time

# ── App ────────────────────────────────────────────────────────────────────────
app = Quart(__name__)
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024  # 64 KB
app.config['SECRET_KEY'] = config.FLASK_SECRET_KEY or os.urandom(32)
# Proxy trust is handled by Hypercorn's forwarded_trust_hops (see hypercorn.toml)

# ── CORS ───────────────────────────────────────────────────────────────────────
cors(app, allow_origin=config.CHATBOT_CORS_ORIGINS)

# ── Rate limiter ───────────────────────────────────────────────────────────────
if config.LIMITER_STORAGE_URL:
    import aioredis
    from quart_rate_limiter.redis_store import RedisStore
    _redis = aioredis.from_url(config.LIMITER_STORAGE_URL)
    limiter.init_app(app, store=RedisStore(_redis))
else:
    if os.environ.get("FLASK_ENV") == "production":
        logger.warning(
            "LIMITER_STORAGE_URL is not set. Rate limits will not work correctly "
            "under multi-worker hypercorn. Set LIMITER_STORAGE_URL=redis://127.0.0.1:6379/0"
        )
    limiter.init_app(app)


# ── Before/after request hooks ─────────────────────────────────────────────────
@app.before_request
async def _set_request_id():
    g.request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    g.start_time = time.monotonic()


@app.before_request
async def _require_api_secret():
    if not config.API_SECRET:
        return
    if request.path.startswith("/api/") and request.method != "OPTIONS":
        if request.headers.get("X-Api-Secret") != config.API_SECRET:
            return jsonify({"error": "Unauthorized"}), 401


@app.after_request
async def _log_request(response):
    duration_ms = (time.monotonic() - g.start_time) * 1000
    logger.info(
        "%s %s %d %.1fms req_id=%s",
        request.method,
        request.path,
        response.status_code,
        duration_ms,
        getattr(g, "request_id", "-"),
    )
    return response


@app.after_request
async def _set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
    if request.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    request_id = getattr(g, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


# ── Error handlers ─────────────────────────────────────────────────────────────
@app.errorhandler(429)
async def _ratelimit_handler(e):
    return jsonify({"error": "Too many requests. Please wait a bit and try again."}), 429


# ── Blueprints ─────────────────────────────────────────────────────────────────
app.register_blueprint(health_bp)
app.register_blueprint(chat_bp)
app.register_blueprint(feedback_bp)
app.register_blueprint(search_bp)


# ── Dev server entry point ─────────────────────────────────────────────────────
if __name__ == '__main__':
    print("\n" + "=" * 60)
    print("Quart Backend Server Starting...")
    print("=" * 60)
    print("API Endpoints:")
    print("  GET  /health            - Health check")
    print("  POST /api/v1/chat       - Chat with GPT + FAQ context")
    print("  POST /api/v1/feedback   - Save thumbs feedback for a turn")
    print("  POST /api/v1/search     - Search FAQs only")
    print("=" * 60)
    print("\nServer running on http://localhost:5001")
    print("Press CTRL+C to stop\n")

    _is_prod = os.environ.get("FLASK_ENV") == "production"
    _debug = not _is_prod
    _host = (
        os.environ.get("CHATBOT_BIND_HOST") or (
            "127.0.0.1" if _is_prod else "0.0.0.0")
    ).strip()
    _port = int(os.environ.get("PORT")
                or os.environ.get("CHATBOT_PORT") or 5001)
    app.run(debug=_debug, host=_host, port=_port)
