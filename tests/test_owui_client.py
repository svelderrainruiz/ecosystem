"""Unit tests for chat_completion -- the stdlib-only Open WebUI client."""

import io
import json
import unittest
import urllib.error
from unittest.mock import patch, MagicMock

from verify.owui_client import OwuiConfigError, OwuiRequestError, chat_completion


def _fake_response(body: dict, status: int = 200):
    resp = MagicMock()
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    resp.status = status
    resp.getcode.return_value = status
    resp.read.return_value = json.dumps(body).encode("utf-8")
    return resp


class TestChatCompletion(unittest.TestCase):
    @patch.dict("os.environ", {"OWUI_BASE_URL": "http://10.211.0.1:8080", "OWUI_API_KEY": "sk-test"})
    @patch("verify.owui_client.urllib.request.urlopen")
    def test_returns_message_content(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(
            {"choices": [{"message": {"content": "hello"}}]}
        )

        result = chat_completion("gemma4:e4b", [{"role": "user", "content": "hi"}])

        self.assertEqual(result, "hello")
        request = mock_urlopen.call_args[0][0]
        self.assertEqual(request.full_url, "http://10.211.0.1:8080/api/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_base_url_raises_config_error(self):
        with self.assertRaises(OwuiConfigError):
            chat_completion("gemma4:e4b", [{"role": "user", "content": "hi"}])

    @patch.dict("os.environ", {"OWUI_BASE_URL": "http://10.211.0.1:8080", "OWUI_API_KEY": "sk-test"})
    @patch("verify.owui_client.urllib.request.urlopen")
    def test_http_error_becomes_request_error(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.HTTPError(
            "http://10.211.0.1:8080/api/chat/completions", 500, "Internal Error",
            {}, io.BytesIO(b"boom"),
        )

        with self.assertRaises(OwuiRequestError):
            chat_completion("gemma4:e4b", [{"role": "user", "content": "hi"}])

    @patch.dict("os.environ", {"OWUI_BASE_URL": "http://10.211.0.1:8080", "OWUI_API_KEY": "sk-test"})
    @patch("verify.owui_client.urllib.request.urlopen")
    def test_unexpected_response_shape_becomes_request_error(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response({"unexpected": "shape"})

        with self.assertRaises(OwuiRequestError):
            chat_completion("gemma4:e4b", [{"role": "user", "content": "hi"}])


if __name__ == "__main__":
    unittest.main()
