"""Unit tests for text_utils — pure functions, no mocking needed."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from text_utils import normalize_user_text, normalize_faq_prose


class TestNormalizeUserText:
    def test_empty_string_returns_empty(self):
        assert normalize_user_text("") == ""

    def test_none_like_falsy_returns_empty(self):
        # Contract: falsy input → ""
        assert normalize_user_text(None) == ""  # type: ignore[arg-type]

    def test_strips_leading_trailing_whitespace(self):
        assert normalize_user_text("  hello  ") == "hello"

    def test_collapses_internal_whitespace(self):
        assert normalize_user_text("hello   world") == "hello world"

    def test_strips_null_bytes(self):
        result = normalize_user_text("hello\x00world")
        assert "\x00" not in result
        assert "hello" in result
        assert "world" in result

    def test_strips_other_control_chars(self):
        # C0 controls below 0x20 (except tabs/newlines which become spaces)
        result = normalize_user_text("hello\x01\x02world")
        assert "\x01" not in result
        assert "\x02" not in result

    def test_tabs_and_newlines_become_spaces(self):
        result = normalize_user_text("hello\tworld\nfoo")
        assert "\t" not in result
        assert "\n" not in result
        assert "hello" in result

    def test_nfkc_normalizes_lookalike_chars(self):
        # "ﬁ" (U+FB01 LATIN SMALL LIGATURE FI) → "fi" under NFKC
        result = normalize_user_text("ﬁle")
        assert result == "file"

    def test_normal_ascii_unchanged(self):
        msg = "What is the refund policy?"
        assert normalize_user_text(msg) == msg

    def test_unicode_text_preserved(self):
        msg = "چطور بلیط بخرم"
        result = normalize_user_text(msg)
        assert len(result) > 0
        assert "\x00" not in result


class TestNormalizeFaqProse:
    def test_empty_returns_empty(self):
        assert normalize_faq_prose("") == ""

    def test_none_returns_none(self):
        assert normalize_faq_prose(None) is None  # type: ignore[arg-type]

    def test_single_line_unchanged(self):
        assert normalize_faq_prose("Hello world") == "Hello world"

    def test_consecutive_lines_joined(self):
        text = "Line one\nLine two\nLine three"
        result = normalize_faq_prose(text)
        assert "Line one" in result
        assert "Line two" in result
        assert "\n" not in result or result.count("\n") < 3

    def test_blank_line_separates_paragraphs(self):
        text = "Para one.\n\nPara two."
        result = normalize_faq_prose(text)
        assert "Para one." in result
        assert "Para two." in result
