"""
Integration tests for HTTP routes — validates input handling without real
Pinecone / OpenAI calls (conftest.py mocks them at import time).
"""
import pytest
from unittest.mock import patch, MagicMock


# ── /health ────────────────────────────────────────────────────────────────────

class TestHealth:
    async def test_health_returns_200(self, app):
        async with app.test_client() as client:
            resp = await client.get("/health")
            assert resp.status_code == 200

    async def test_health_returns_ok_status(self, app):
        async with app.test_client() as client:
            resp = await client.get("/health")
            data = await resp.get_json()
            assert data is not None
            assert data.get("status") == "healthy"


# ── /api/v1/chat ──────────────────────────────────────────────────────────────────

class TestChat:
    async def test_missing_message_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/chat", json={})
            assert resp.status_code == 400
            data = await resp.get_json()
            assert "error" in data

    async def test_empty_message_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/chat", json={"message": "   "})
            assert resp.status_code == 400

    async def test_message_too_long_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/chat", json={"message": "x" * 500})
            assert resp.status_code == 400
            data = await resp.get_json()
            assert "too long" in data.get("error", "").lower()

    async def test_valid_message_returns_200(self, app):
        mock_route_data = {
            "answer": "Refunds take 5-10 business days.",
            "source": "faq_direct",
            "faqs": [{"score": 0.85, "question": "refund", "answer": "5-10 days"}],
            "role": None,
            "query": "refund policy",
        }
        with patch("routes.chat.route_chat", return_value=mock_route_data), \
             patch("routes.chat.insert_chat_turn", return_value="tok-123"):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/chat", json={"message": "refund policy"})
        assert resp.status_code == 200
        data = await resp.get_json()
        assert data["answer"] == "Refunds take 5-10 business days."
        assert data["turn_token"] == "tok-123"

    async def test_valid_message_with_role(self, app):
        mock_route_data = {
            "answer": "You can view payouts in Reports.",
            "source": "gpt_with_context",
            "faqs": [],
            "role": "organizer",
            "query": "how to see payouts",
        }
        with patch("routes.chat.route_chat", return_value=mock_route_data), \
             patch("routes.chat.insert_chat_turn", return_value=None):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/chat", json={"message": "how to see payouts", "role": "organizer"})
        assert resp.status_code == 200
        data = await resp.get_json()
        assert "turn_token" not in data  # insert returned None

    async def test_invalid_role_ignored(self, app):
        """An invalid role should be treated as None, not cause an error."""
        mock_route_data = {
            "answer": "Hello!",
            "source": "greeting",
            "faqs": [],
            "role": None,
            "query": "hello",
        }
        with patch("routes.chat.route_chat", return_value=mock_route_data), \
             patch("routes.chat.insert_chat_turn", return_value=None):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/chat", json={"message": "hello", "role": "superadmin"})
        assert resp.status_code == 200

    async def test_no_json_body_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/chat", data="not json", content_type="text/plain")
            assert resp.status_code == 400


# ── /api/v1/feedback ──────────────────────────────────────────────────────────────

class TestFeedback:
    async def test_missing_turn_token_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/feedback", json={"vote": "up"})
            assert resp.status_code == 400

    async def test_missing_vote_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/feedback", json={"turn_token": "tok-abc"})
            assert resp.status_code == 400

    async def test_invalid_vote_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/feedback", json={"turn_token": "tok-abc", "vote": "meh"})
            assert resp.status_code == 400

    async def test_comment_too_long_returns_400(self, app):
        async with app.test_client() as client:
            resp = await client.post("/api/v1/feedback", json={
                "turn_token": "tok-abc",
                "vote": "down",
                "comment": "x" * 500,
            })
            assert resp.status_code == 400

    async def test_valid_upvote_returns_ok(self, app):
        with patch("routes.feedback.upsert_feedback"):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/feedback", json={
                    "turn_token": "tok-abc",
                    "vote": "up",
                })
        assert resp.status_code == 200
        data = await resp.get_json()
        assert data.get("ok") is True

    async def test_valid_downvote_with_comment(self, app):
        with patch("routes.feedback.upsert_feedback"):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/feedback", json={
                    "turn_token": "tok-abc",
                    "vote": "down",
                    "comment": "Inaccurate",
                })
        assert resp.status_code == 200
        data = await resp.get_json()
        assert data.get("ok") is True

    async def test_invalid_turn_token_returns_400(self, app):
        """upsert_feedback raises ValueError for unknown / session-mismatched tokens."""
        with patch("routes.feedback.upsert_feedback", side_effect=ValueError("Invalid turn_token")):
            async with app.test_client() as client:
                resp = await client.post("/api/v1/feedback", json={
                    "turn_token": "tok-unknown",
                    "vote": "up",
                })
        assert resp.status_code == 400
        data = await resp.get_json()
        assert "invalid" in data.get("error", "").lower()
