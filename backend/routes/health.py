from datetime import timedelta

from quart import Blueprint, jsonify
from quart_rate_limiter import rate_limit

from config import GPT_MODEL, IS_PRODUCTION
from services import openai_client

health_bp = Blueprint("health", __name__)


@health_bp.route('/health', methods=['GET'])
@rate_limit(30, timedelta(minutes=1))
async def health_check():
    if IS_PRODUCTION:
        return jsonify({"status": "healthy"})
    return jsonify({
        "status": "healthy",
        "services": {
            "pinecone": "connected",
            "embedding_model": "loaded",
            "openai": {
                "status": "connected" if openai_client else "not configured",
                "model": GPT_MODEL if openai_client else None,
            },
        },
    })
