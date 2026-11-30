"""Unit tests for write_claims and verify_claim -- the real Open WebUI-backed implementations
of steps 1 and 3 (run_verification_loop's own orchestration tests in test_loop.py mock these two
functions out entirely, so they do not exercise this parsing/prompting logic)."""

import unittest
from unittest.mock import patch

from verify.loop import verify_claim, write_claims


class TestWriteClaims(unittest.TestCase):
    @patch("verify.loop.chat_completion")
    def test_parses_plain_json_array(self, mock_chat):
        mock_chat.return_value = (
            '[{"claim": "a", "url": "https://x", "quote": "q1"}, '
            '{"claim": "b", "url": "https://y", "quote": "q2"}]'
        )

        claims = write_claims("brief")

        self.assertEqual(
            claims,
            [
                {"claim": "a", "url": "https://x", "quote": "q1"},
                {"claim": "b", "url": "https://y", "quote": "q2"},
            ],
        )

    @patch("verify.loop.chat_completion")
    def test_parses_json_array_wrapped_in_prose_or_fence(self, mock_chat):
        mock_chat.return_value = (
            "Here you go:\n```json\n"
            '[{"claim": "a", "url": "https://x", "quote": "q1"}]\n```\nHope that helps!'
        )

        claims = write_claims("brief")

        self.assertEqual(claims, [{"claim": "a", "url": "https://x", "quote": "q1"}])

    @patch("verify.loop.chat_completion")
    def test_drops_unverified_entries(self, mock_chat):
        mock_chat.return_value = (
            '[{"claim": "UNVERIFIED", "url": "https://x", "quote": "UNVERIFIED"}, '
            '{"claim": "b", "url": "https://y", "quote": "q2"}]'
        )

        claims = write_claims("brief", feedback=[{"claim": "a", "url": "https://x", "quote": "q0", "reason": "dead_url"}])

        self.assertEqual(claims, [{"claim": "b", "url": "https://y", "quote": "q2"}])

    @patch("verify.loop.chat_completion")
    def test_feedback_is_included_in_the_prompt(self, mock_chat):
        mock_chat.return_value = "[]"

        write_claims("brief", feedback=[{"claim": "a", "url": "https://x", "quote": "q0", "reason": "quote_not_found"}])

        user_message = mock_chat.call_args[0][1][1]["content"]
        self.assertIn("quote_not_found", user_message)
        self.assertIn("claim a", user_message.lower())

    @patch("verify.loop.chat_completion")
    def test_unparseable_reply_returns_empty_list(self, mock_chat):
        mock_chat.return_value = "I cannot help with that."

        self.assertEqual(write_claims("brief"), [])


class TestVerifyClaim(unittest.TestCase):
    @patch("verify.loop.chat_completion")
    def test_supports(self, mock_chat):
        mock_chat.return_value = "supports"
        self.assertEqual(verify_claim("claim", "paragraph"), "supports")

    @patch("verify.loop.chat_completion")
    def test_contradicts_case_and_whitespace_insensitive(self, mock_chat):
        mock_chat.return_value = "  Contradicts.\n"
        self.assertEqual(verify_claim("claim", "paragraph"), "contradicts")

    @patch("verify.loop.chat_completion")
    def test_unexpected_answer_falls_back_to_insufficient(self, mock_chat):
        mock_chat.return_value = "I'm not sure about that one."
        self.assertEqual(verify_claim("claim", "paragraph"), "insufficient")

    @patch("verify.loop.chat_completion")
    def test_empty_answer_falls_back_to_insufficient(self, mock_chat):
        mock_chat.return_value = ""
        self.assertEqual(verify_claim("claim", "paragraph"), "insufficient")


if __name__ == "__main__":
    unittest.main()
