"""Initialize Pinecone, SentenceTransformer, and OpenAI at import time.

The certifi SSL fix MUST run before SentenceTransformer is imported so that
Hugging Face model downloads use the correct CA bundle.
"""

import logging
import os
import sys

logger = logging.getLogger(__name__)

# Fix SSL certificate errors for Hugging Face downloads (must precede SentenceTransformer import)
try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
except ImportError:
    pass

from pinecone import Pinecone
from sentence_transformers import SentenceTransformer
from openai import OpenAI

from config import (
    PINECONE_API_KEY,
    PINECONE_INDEX_NAME,
    EMBEDDING_MODEL,
    OPENAI_API_KEY,
    OPENAI_ORG_ID,
    GPT_MODEL,
)

logger.info("Initializing services...")

# ── Pinecone (required) ────────────────────────────────────────────────────────
if not PINECONE_API_KEY:
    logger.critical("PINECONE_API_KEY environment variable is not set.")
    sys.exit(1)
pc = Pinecone(api_key=PINECONE_API_KEY)
index = pc.Index(PINECONE_INDEX_NAME)
logger.info("Pinecone connected")

# ── Embedding model ────────────────────────────────────────────────────────────
embedding_model = SentenceTransformer(EMBEDDING_MODEL)
logger.info("Embedding model loaded")

# ── OpenAI (optional) ──────────────────────────────────────────────────────────
openai_client = None
if OPENAI_API_KEY and OPENAI_API_KEY != "YOUR_OPENAI_KEY":
    try:
        openai_client = OpenAI(
            api_key=OPENAI_API_KEY,
            organization=OPENAI_ORG_ID if OPENAI_ORG_ID else None,
        )
        logger.info("OpenAI connected")
    except Exception as e:
        logger.warning("OpenAI client not initialized: %s", e, exc_info=True)
else:
    logger.warning("OpenAI API key not set or is placeholder; GPT responses disabled")

logger.info("All services ready")
