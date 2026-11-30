"""Orchestration for the 3-step claim-verification loop (ecosystem-control#454/#458), steps 4-5.

Step 1 (write_claims) is a writer model; step 2 (check_quote) is the deterministic no-model
check in this package; step 3 (verify_claim) is a separate local verifier model. This module
runs all three per claim, applies exactly one feedback round to anything that failed, and
reports the final accept/reject decision per claim plus the run's precision.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from verify.owui_client import chat_completion
from verify.quote_check import check_quote

# Model names are not secrets (unlike OWUI_BASE_URL/OWUI_API_KEY, see verify/owui_client.py), so
# they get sensible defaults matching this pipeline's actual deployed models (ecosystem-control#461:
# writer = gemma4:e4b; bespoke-minicheck is a fact-verification-tuned model, a natural fit for
# step 3). Still overridable via env var in case the deployed models ever change.
_WRITER_MODEL = os.environ.get("OWUI_WRITER_MODEL", "gemma4:e4b")
_VERIFIER_MODEL = os.environ.get("OWUI_VERIFIER_MODEL", "bespoke-minicheck:latest")

_WRITER_SYSTEM_PROMPT = (
    "You write verifiable claims for a research brief. For each claim, cite a URL and an exact, "
    "verbatim quote (copied character-for-character, not paraphrased) from that URL that supports "
    "the claim. Respond with ONLY a JSON array, no other text, where each element is "
    '{"claim": str, "url": str, "quote": str}. Do not invent URLs or quotes.'
)

_VERIFIER_SYSTEM_PROMPT = (
    'You judge whether a cited paragraph supports a claim. Respond with exactly one word: '
    '"supports" if the paragraph supports the claim, "contradicts" if it contradicts the claim, '
    'or "insufficient" if the paragraph neither supports nor contradicts the claim clearly enough. '
    "No other text."
)


def _parse_claims_json(text: str) -> list[dict[str, str]]:
    """Extract the first JSON array from `text` (writer models sometimes wrap it in prose or a
    fenced code block despite being told not to) and keep only well-formed claim/url/quote
    entries, dropping anything the writer marked "UNVERIFIED" per the feedback-round contract.
    """
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match is None:
        return []
    try:
        parsed = json.loads(match.group(0))
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []

    claims: list[dict[str, str]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        claim, url, quote = item.get("claim"), item.get("url"), item.get("quote")
        if not (isinstance(claim, str) and isinstance(url, str) and isinstance(quote, str)):
            continue
        if claim.strip().upper() == "UNVERIFIED" or quote.strip().upper() == "UNVERIFIED":
            continue
        claims.append({"claim": claim, "url": url, "quote": quote})
    return claims


def write_claims(brief_text: str, feedback: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """Step 1 (a writer model). Returns a list of {"claim": str, "url": str, "quote": str}.

    If `feedback` is given, it is the failed claims from a prior round (each with a "reason" key
    added), and the writer gets ONE chance to fix or mark them UNVERIFIED (then they are dropped,
    not retried again -- see _parse_claims_json).
    """
    user_content = f"Brief:\n{brief_text}"
    if feedback:
        failed_lines = "\n".join(
            f'- claim: "{f["claim"]}", url: {f["url"]}, quote: "{f["quote"]}", reason: {f["reason"]}'
            for f in feedback
        )
        user_content += (
            "\n\nThe following claims failed verification. For each one, either replace it with a "
            'claim you can support with a real, verbatim quote, or mark it UNVERIFIED (use the '
            'literal string "UNVERIFIED" for both claim and quote) if you cannot. Do not retry the '
            f"same unsupported quote.\n{failed_lines}"
        )

    reply = chat_completion(
        _WRITER_MODEL,
        [
            {"role": "system", "content": _WRITER_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    return _parse_claims_json(reply)


def verify_claim(claim: str, paragraph: str) -> str:
    """Step 3 (a local verifier model that wrote neither the claims nor step 2's code). Returns
    exactly one of "supports", "contradicts", "insufficient" -- an unparseable or unexpected model
    answer is treated as "insufficient" (the conservative choice: never silently count an
    ambiguous verifier answer as support, see _run_steps_2_and_3's accept/reject logic)."""
    reply = chat_completion(
        _VERIFIER_MODEL,
        [
            {"role": "system", "content": _VERIFIER_SYSTEM_PROMPT},
            {"role": "user", "content": f'Claim: "{claim}"\n\nParagraph: "{paragraph}"'},
        ],
    )
    first_word = re.sub(r"[^a-z]", "", reply.strip().lower().split()[0]) if reply.strip() else ""
    if first_word in ("supports", "contradicts", "insufficient"):
        return first_word
    return "insufficient"


def _run_steps_2_and_3(
    claims: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Run step 2 then (only if step 2 supports) step 3 on each claim.

    Returns (accepted_claims, failed_claims). Each accepted claim carries claim/url/quote/
    paragraph; each failed claim carries claim/url/quote/reason.
    """
    accepted: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []

    for c in claims:
        claim_text, url, quote = c["claim"], c["url"], c["quote"]

        step2 = check_quote(url, quote)
        if step2["result"] != "supported":
            failed.append({"claim": claim_text, "url": url, "quote": quote, "reason": step2["result"]})
            continue

        paragraph = step2["paragraph"]
        verdict = verify_claim(claim_text, paragraph)
        if verdict == "supports":
            accepted.append({"claim": claim_text, "url": url, "quote": quote, "paragraph": paragraph})
        else:
            failed.append({"claim": claim_text, "url": url, "quote": quote, "reason": f"verifier_{verdict}"})

    return accepted, failed


def run_verification_loop(brief_text: str) -> dict[str, Any]:
    """Run claims through steps 1-3, with one feedback round for failures, and accept only
    claims that pass both step 2 (quote genuinely on the page) and step 3 (verifier says
    "supports"). Never retry a claim a second time after the feedback round -- a claim that
    still fails after the feedback round is rejected, not looped again.

    Per-claim rejection reasons: "dead_url", "quote_not_found", "empty_quote" (step 2, passed
    straight through), or "verifier_contradicts" / "verifier_insufficient" (step 3).

    Returns:
      {
        "accepted": [ {"claim", "url", "quote", "paragraph"}, ... ],
        "rejected": [ {"claim", "url", "quote", "reason"}, ... ],
        "precision": float,  # len(accepted) / (len(accepted) + len(rejected)), 0.0 if none
        "round1_count": int, "round2_count": int,
      }
    """
    round1_claims = write_claims(brief_text)
    accepted, round1_failed = _run_steps_2_and_3(round1_claims)

    # A claim that fails round 1 is NOT final: the writer gets exactly one chance to replace it
    # in round 2, and only round 2's outcome for that claim counts -- round 1's failure entry is
    # superseded, never kept alongside round 2's result for the same slot (that would double-count
    # a claim that round 2 fixed as both rejected and accepted).
    if round1_failed:
        round2_claims = write_claims(brief_text, feedback=round1_failed)
        round2_accepted, rejected = _run_steps_2_and_3(round2_claims)
        accepted.extend(round2_accepted)
    else:
        round2_claims = []
        rejected = []

    total = len(accepted) + len(rejected)
    precision = len(accepted) / total if total else 0.0

    return {
        "accepted": accepted,
        "rejected": rejected,
        "precision": precision,
        "round1_count": len(round1_claims),
        "round2_count": len(round2_claims),
    }
