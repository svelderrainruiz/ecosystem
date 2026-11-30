"""Stdlib-only client for the research pipeline's local Open WebUI instance.

Step 1 (write_claims, in verify/loop.py) and step 3 (verify_claim, in verify/loop.py) are both
model calls against a self-hosted Open WebUI instance (ecosystem-control#454/#458). This module
is the one place that knows how to talk to it: an OpenAI-compatible chat-completions request over
plain HTTP, using urllib only (see pyproject.toml: no third-party dependencies).

Configuration is via environment variables, never hardcoded, so this module carries no secrets
and no network address: a repository-content instance is deliberately not reachable from anywhere
except the machine it's admitted from, and the base URL/API key are operator-specific.

  OWUI_BASE_URL     base URL of the Open WebUI instance, e.g. "http://10.211.0.1:8080"
                     (no default: raises OwuiConfigError if unset, so a misconfigured caller
                     fails loudly instead of silently hitting the wrong host)
  OWUI_API_KEY       bearer token for that instance

Network errors, a non-2xx status, or an unparseable response never raise an uncaught exception
from `chat_completion`: they raise `OwuiRequestError`, a single exception type callers can catch,
matching this package's existing style of returning/raising predictable, structured failures
(see verify/quote_check.py's dead_url handling) rather than letting arbitrary exceptions escape.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class OwuiConfigError(RuntimeError):
    """Raised when a required OWUI_* environment variable is missing."""


class OwuiRequestError(RuntimeError):
    """Raised when the Open WebUI request fails or returns an unusable response."""


def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise OwuiConfigError(f"{name} is not set")
    return value


def chat_completion(
    model: str,
    messages: list[dict[str, str]],
    *,
    timeout_s: float = 60.0,
) -> str:
    """Send a chat-completions request and return the assistant message's text content.

    `messages` follows the OpenAI chat format: a list of {"role": "system"|"user", "content": str}.

    Raises:
      OwuiConfigError    if OWUI_BASE_URL or OWUI_API_KEY is not set.
      OwuiRequestError   on a network error, a non-2xx status, or a response that does not
                         contain the expected `choices[0].message.content` shape.
    """
    base_url = _require_env("OWUI_BASE_URL").rstrip("/")
    api_key = _require_env("OWUI_API_KEY")

    payload = json.dumps({"model": model, "messages": messages}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/api/chat/completions",
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            status = getattr(response, "status", response.getcode())
            if status != 200:
                raise OwuiRequestError(f"HTTP {status}")
            raw = response.read()
    except urllib.error.HTTPError as exc:
        reason = f"HTTP {exc.code}"
        if exc.reason:
            reason += f" ({exc.reason})"
        body = exc.read()[:500] if hasattr(exc, "read") else b""
        exc.close()  # HTTPError is also a file-like object; avoid a ResourceWarning on GC
        raise OwuiRequestError(f"{reason}: {body.decode('utf-8', errors='replace')}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OwuiRequestError(str(exc)[:200]) from exc

    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
        return data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise OwuiRequestError(f"unexpected response shape: {raw[:500]!r}") from exc
