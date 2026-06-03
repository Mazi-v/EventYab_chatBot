"""Logging setup. Call setup_logging() once at process start (config.py does this)."""

import logging
import os
import sys


def setup_logging() -> None:
    root = logging.getLogger()
    if root.handlers:
        return  # already configured (e.g. test re-import)

    level = getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
    root.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    ))
    root.addHandler(handler)

    # Suppress noisy third-party libraries
    for lib in ("urllib3", "pinecone", "sentence_transformers", "openai",
                "httpx", "httpcore", "huggingface_hub", "transformers"):
        logging.getLogger(lib).setLevel(logging.WARNING)
