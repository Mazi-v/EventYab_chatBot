"""
Circuit breakers for external dependencies.

Both breakers are module-level singletons shared across all requests in a
worker process. State is per-process (not shared across hypercorn workers),
which is intentional — each worker protects itself independently.

Install: pip install pybreaker
"""

import logging

import pybreaker

from config import (
    OPENAI_BREAKER_FAIL_MAX,
    OPENAI_BREAKER_RESET_TIMEOUT,
    PINECONE_BREAKER_FAIL_MAX,
    PINECONE_BREAKER_RESET_TIMEOUT,
)

logger = logging.getLogger(__name__)


class _LoggingListener(pybreaker.CircuitBreakerListener):
    def state_change(self, cb, old_state, new_state):
        old = old_state.name if hasattr(old_state, "name") else str(old_state)
        new = new_state.name if hasattr(new_state, "name") else str(new_state)
        logger.warning("Circuit breaker '%s': %s -> %s", cb.name, old, new)


_listener = _LoggingListener()

openai_breaker = pybreaker.CircuitBreaker(
    fail_max=OPENAI_BREAKER_FAIL_MAX,
    reset_timeout=OPENAI_BREAKER_RESET_TIMEOUT,
    name="openai",
    listeners=[_listener],
)

pinecone_breaker = pybreaker.CircuitBreaker(
    fail_max=PINECONE_BREAKER_FAIL_MAX,
    reset_timeout=PINECONE_BREAKER_RESET_TIMEOUT,
    name="pinecone",
    listeners=[_listener],
)
