"""
Pytest fixtures shared across the test suite.

External services (Pinecone, SentenceTransformer, OpenAI) are mocked via
sys.modules so no network calls are made and no API keys are required.
"""
import os
import sys
from unittest.mock import MagicMock

# Set required env vars before any project module is imported
os.environ.setdefault("PINECONE_API_KEY", "test-pinecone-key")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")
os.environ.setdefault("PINECONE_INDEX_NAME", "test-index")
os.environ.setdefault("FLASK_SECRET_KEY", "test-secret-key-not-for-prod")
os.environ.setdefault("CHATBOT_CORS_ORIGINS", "http://localhost:3000")

# Prevent real external libraries from being imported
_pinecone_mock = MagicMock()
_pinecone_mock.Pinecone.return_value.Index.return_value = MagicMock()
sys.modules.setdefault("pinecone", _pinecone_mock)

_st_mock = MagicMock()
_st_mock.SentenceTransformer.return_value = MagicMock()
sys.modules.setdefault("sentence_transformers", _st_mock)

import pytest  # noqa: E402 — must come after sys.modules patching


@pytest.fixture(scope="session")
def app():
    from app import app as quart_app
    quart_app.config["TESTING"] = True
    return quart_app
