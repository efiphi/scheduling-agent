"""Every refusal the system can produce has an explanation and a rule (E13)."""

import re
from pathlib import Path

from shared import refusals

ROOT = Path(__file__).resolve().parents[3]
EXECUTOR = ROOT / "services/google_gateway/src/google_gateway/executor.py"
THREAT_MODEL = ROOT / "docs/02-threat-model.md"

# The codes the api returns when an approval or rejection is refused (api.store.ApproveResult,
# plus "paused" from the route itself).
API_CODES = {
    "not_found",
    "expired",
    "hash_mismatch",
    "already_approved",
    "already_rejected",
    "already_failed",
    "paused",
}


def test_e13_every_api_refusal_is_in_the_catalog() -> None:
    assert refusals.REFUSALS.keys() >= API_CODES


def test_e13_every_executor_failure_reason_is_explained() -> None:
    # Read from the source, so a new reason added there without an explanation fails here.
    reasons = set(re.findall(r'_fail\([^)]*?"([a-z_]+)"', EXECUTOR.read_text(), re.DOTALL))
    assert reasons, "no failure reasons found: did the executor change shape?"
    for reason in reasons:
        assert refusals.for_failure(reason) is not refusals.UNKNOWN, reason


def test_every_cited_threat_exists_in_the_threat_model() -> None:
    model = THREAT_MODEL.read_text()
    for r in refusals.REFUSALS.values():
        if r.threat:
            assert f"**{r.threat} — " in model, r.threat


def test_an_unknown_code_still_gets_an_honest_message() -> None:
    assert refusals.refusal("something new") is refusals.UNKNOWN
    assert refusals.refusal(None) is refusals.UNKNOWN
    assert "לא" in refusals.UNKNOWN.title


def test_executor_hash_mismatch_means_content_changed_after_approval() -> None:
    assert refusals.for_failure("hash_mismatch").code == "content_changed"
    assert refusals.refusal("hash_mismatch").code == "hash_mismatch"


def test_whatsapp_text_carries_the_rule() -> None:
    text = refusals.as_text("expired")
    assert text.startswith("הפעולה פגה") and "למה:" in text
