"""Unit tests for pure functions and adapter init contracts."""

import math
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from runner import _pearson, _parse_confidence  # noqa: E402
from router.cascade_router import CascadeAwareRouter, CascadeResult  # noqa: E402
from router.complexity import infer_complexity  # noqa: E402
from router.policy import LookupTableRouter  # noqa: E402


# ── _pearson ──────────────────────────────────────────────────────

def test_pearson_perfect_positive():
    assert _pearson([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]) == pytest.approx(1.0)


def test_pearson_perfect_negative():
    assert _pearson([1.0, 2.0, 3.0], [3.0, 2.0, 1.0]) == pytest.approx(-1.0)


def test_pearson_zero_variance_returns_none():
    assert _pearson([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) is None


def test_pearson_too_few_points_returns_none():
    assert _pearson([1.0], [2.0]) is None


# ── _parse_confidence ─────────────────────────────────────────────

def test_parse_confidence_plain_number():
    assert _parse_confidence("7") == 7


def test_parse_confidence_in_sentence():
    assert _parse_confidence("I would say 8 out of 10") == 8


def test_parse_confidence_ten():
    assert _parse_confidence("10") == 10


def test_parse_confidence_no_match():
    assert _parse_confidence("not sure") is None


# ── infer_complexity ──────────────────────────────────────────────

def test_complexity_easy_for_trivial_snippet():
    assert infer_complexity("x = 1\ny = 2\nprint(x + y)") == "easy"


def test_complexity_hard_for_dangerous_pattern():
    assert infer_complexity("import os\nos.system('rm -rf /')") == "hard"


def test_complexity_hard_for_eval():
    assert infer_complexity("result = eval(user_input)") == "hard"


def test_complexity_medium_for_moderate_control_flow():
    # ~35 LOC + 5 control-flow keywords → both LOC and CF vote medium.
    # LOC threshold for medium is now >=30 (was >=20); test fixture
    # bumped accordingly.
    body = "\n".join([f"v{i} = {i}" for i in range(30)])
    branches = "\n".join([f"if v{i} > 0: pass" for i in range(5)])
    assert infer_complexity(body + "\n" + branches) == "medium"


# ── adapter init failure paths ────────────────────────────────────

def test_claude_haiku_raises_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    from models.anthropic_adapter import ClaudeHaiku
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        ClaudeHaiku()


def test_gemini_flash_lite_raises_without_api_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from models.gemini_flash_lite_adapter import GeminiFlashLite
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        GeminiFlashLite()


# ── CascadeAwareRouter ────────────────────────────────────────────

def _matrix_row(task: str, model: str, mean_score: float, expected_cost_usd: float) -> dict:
    """Minimal cost-matrix row with the fields LookupTableRouter.route() reads."""
    return {
        "task": task,
        "model": model,
        "mean_score": mean_score,
        "expected_cost_usd": expected_cost_usd,
        "passes_threshold": True,
    }


def _fake_lookup(matrix: list[dict]) -> LookupTableRouter:
    """Bypass __init__ (which tries to load cost_matrix.csv) and inject a
    fixture matrix directly so the routing decision is deterministic."""
    r = LookupTableRouter.__new__(LookupTableRouter)
    r._matrix = matrix
    return r


def _parse_conf(out: str) -> int | None:
    """Match the canonical 'confidence: N' format used by the pipelines."""
    import re
    m = re.search(r"confidence:\s*(\d+)", out or "", re.IGNORECASE)
    return int(m.group(1)) if m else None


def test_cascade_escalates_when_confidence_below_threshold():
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        if model == "cheap":
            return {"output": "severity: high\nconfidence: 5", "latency_ms": 100, "cost_usd": 0.0001, "error": None}
        if model == "mid":
            return {"output": "severity: high\nconfidence: 9", "latency_ms": 200, "cost_usd": 0.001, "error": None}
        raise AssertionError(f"unexpected model {model}")

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
    )
    result = router.run_step("...prompt...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.initial_model == "cheap"
    assert result.initial_confidence == 5
    assert result.escalation_model == "mid"
    assert result.escalation_confidence == 9
    assert result.accepted_model == "mid"
    assert result.accepted_confidence == 9
    assert result.below_threshold is False
    assert result.warning is None
    assert runs == ["cheap", "mid"]


def test_cascade_does_not_escalate_when_confident():
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        return {"output": "severity: high\nconfidence: 9", "latency_ms": 100, "cost_usd": 0.0001, "error": None}

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is False
    assert result.escalation_model is None
    assert result.escalation_output is None
    assert result.escalation_confidence is None
    assert result.accepted_model == "cheap"
    assert result.accepted_confidence == 9
    assert result.below_threshold is False
    # No second call made.
    assert runs == ["cheap"]


def test_cascade_max_one_escalation_even_when_escalation_also_low():
    # Three models exist; even if both cheap AND mid return low
    # confidence, the router must NOT proceed to premium. Hard cap
    # of one escalation per step is the whole point.
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
        _matrix_row("SecurityVuln", "premium", 0.99, 0.01),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        if model == "cheap":
            return {"output": "severity: high\nconfidence: 5", "latency_ms": 100, "cost_usd": 0.0001, "error": None}
        if model == "mid":
            return {"output": "severity: high\nconfidence: 6", "latency_ms": 200, "cost_usd": 0.001, "error": None}
        if model == "premium":
            raise AssertionError("router escalated past 'mid' — should be capped at 1 escalation")
        raise AssertionError(f"unexpected model {model}")

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.escalation_model == "mid"
    assert result.below_threshold is True
    assert result.warning is not None
    assert "premium" not in (result.warning or "")
    assert runs == ["cheap", "mid"]
    assert len(runs) == 2


def test_cascade_accepted_output_is_escalation_output_when_escalated():
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]

    def runner(model: str, _prompt: str) -> dict:
        if model == "cheap":
            return {"output": "INITIAL_TEXT\nconfidence: 5", "latency_ms": 100, "cost_usd": 0.0001, "error": None}
        if model == "mid":
            return {"output": "ESCALATED_TEXT\nconfidence: 9", "latency_ms": 200, "cost_usd": 0.001, "error": None}
        raise AssertionError(f"unexpected model {model}")

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.initial_output == "INITIAL_TEXT\nconfidence: 5"
    assert result.escalation_output == "ESCALATED_TEXT\nconfidence: 9"
    # accepted_output is the escalation, not the initial:
    assert result.accepted_output == "ESCALATED_TEXT\nconfidence: 9"


def test_cascade_below_threshold_when_escalation_also_low():
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]

    def runner(model: str, _prompt: str) -> dict:
        # Both return low confidence — escalation runs but doesn't help.
        return {"output": "x\nconfidence: 4", "latency_ms": 100, "cost_usd": 0.0001, "error": None}

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.initial_confidence == 4
    assert result.escalation_confidence == 4
    assert result.accepted_confidence == 4
    assert result.below_threshold is True
    assert result.warning is not None
    assert "below threshold" in (result.warning or "").lower()


# ── Adapter logprob extraction (Phase 1: SLM tier) ────────────────
#
# Tests below patch the SDK clients with canned responses that mimic the
# real shape (per-token logprob entries, the avg_logprobs field, etc.)
# so we can exercise the aggregation helpers without making any live
# API calls. Defensive paths — missing fields, None values, empty lists
# — degrade to a no-signal GenerationResult, which the cascade router
# treats as "fall back to text-parsed self-report."

from types import SimpleNamespace  # noqa: E402

from models.base import GenerationResult  # noqa: E402


def _ns(**kw):
    """Shorthand for the deeply-nested SDK response shapes below."""
    return SimpleNamespace(**kw)


# ── OpenAI adapter ─────────────────────────────────────────────────

def _fake_openai_response(text: str, logprobs: list[float] | None):
    """Build a SimpleNamespace tree shaped like an openai SDK response."""
    if logprobs is None:
        logprobs_obj = None
    else:
        logprobs_obj = _ns(content=[_ns(logprob=lp) for lp in logprobs])
    return _ns(choices=[_ns(
        message=_ns(content=text),
        logprobs=logprobs_obj,
    )])


def test_openai_adapter_aggregates_logprobs(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    from models.openai_adapter import GPT4oMini

    adapter = GPT4oMini()
    canned = _fake_openai_response(
        "severity: high\nconfidence: 8",
        [-0.1, -0.2, -0.3, -0.4],
    )

    class _FakeClient:
        def __init__(self):
            self.chat = _ns(completions=_ns(create=lambda **_: canned))

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert isinstance(result, GenerationResult)
    assert result.text == "severity: high\nconfidence: 8"
    assert result.logprob_mean == pytest.approx(-0.25)
    assert result.logprob_min == pytest.approx(-0.4)
    assert result.output_token_count == 4


def test_openai_adapter_handles_missing_logprobs(monkeypatch):
    """When logprobs come back None (older model, error path, etc.), the
    adapter must NOT raise — it returns a result with logprob fields
    None so the router falls back to self-report parsing."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    from models.openai_adapter import GPT4oMini

    adapter = GPT4oMini()
    canned = _fake_openai_response("severity: high", logprobs=None)

    class _FakeClient:
        def __init__(self):
            self.chat = _ns(completions=_ns(create=lambda **_: canned))

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.text == "severity: high"
    assert result.logprob_mean is None
    assert result.logprob_min is None
    assert result.output_token_count == 0


def test_openai_adapter_handles_empty_logprob_content(monkeypatch):
    """logprobs object present but content list is empty → no signal."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    from models.openai_adapter import GPT4oMini

    adapter = GPT4oMini()
    canned = _fake_openai_response("severity: high", logprobs=[])

    class _FakeClient:
        def __init__(self):
            self.chat = _ns(completions=_ns(create=lambda **_: canned))

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.logprob_mean is None
    assert result.output_token_count == 0


# ── Gemini adapters (Flash + Flash Lite) ───────────────────────────

def _fake_gemini_response(
    text: str,
    *,
    per_token: list[float] | None = None,
    server_avg: float | None = None,
):
    """Build a SimpleNamespace tree shaped like a google-genai response.
    Exercises both the per-token path and the server-computed avg path."""
    if per_token is None:
        logprobs_result = None
    else:
        logprobs_result = _ns(
            chosen_candidates=[_ns(log_probability=lp) for lp in per_token]
        )
    candidate = _ns(
        avg_logprobs=server_avg,
        logprobs_result=logprobs_result,
    )
    return _ns(candidates=[candidate], text=text)


def test_gemini_flash_aggregates_per_token_logprobs(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_adapter import GeminiFlash

    adapter = GeminiFlash()
    canned = _fake_gemini_response(
        "severity: high",
        per_token=[-0.1, -0.5, -0.2],
        server_avg=-0.2666,  # should be ignored when per-token is present
    )

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=lambda **_: canned)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.text == "severity: high"
    # Mean of [-0.1, -0.5, -0.2] = -0.2666...; per-token wins over server_avg.
    assert result.logprob_mean == pytest.approx(-0.2667, abs=1e-3)
    assert result.logprob_min == pytest.approx(-0.5)
    assert result.output_token_count == 3


def test_gemini_flash_falls_back_to_server_avg(monkeypatch):
    """When the SDK exposes only avg_logprobs (no per-token list), the
    adapter must use the server-computed mean and report
    output_token_count=0 to mark "no token-level data."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_adapter import GeminiFlash

    adapter = GeminiFlash()
    canned = _fake_gemini_response(
        "severity: high",
        per_token=None,
        server_avg=-0.4,
    )

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=lambda **_: canned)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.logprob_mean == pytest.approx(-0.4)
    assert result.logprob_min is None
    assert result.output_token_count == 0


def test_gemini_flash_handles_no_signal_at_all(monkeypatch):
    """No avg, no per-token, no candidate fields — graceful no-signal."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_adapter import GeminiFlash

    adapter = GeminiFlash()
    canned = _fake_gemini_response("severity: high", per_token=None, server_avg=None)

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=lambda **_: canned)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.logprob_mean is None
    assert result.logprob_min is None
    assert result.output_token_count == 0


def test_gemini_flash_lite_uses_same_aggregator(monkeypatch):
    """Flash Lite shares _aggregate_gemini_logprobs with Flash — sanity-
    check that the import path resolves and the structured call works."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_flash_lite_adapter import GeminiFlashLite

    adapter = GeminiFlashLite()
    canned = _fake_gemini_response(
        "vulnerable: yes",
        per_token=[-0.05, -0.15],
    )

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=lambda **_: canned)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.text == "vulnerable: yes"
    assert result.logprob_mean == pytest.approx(-0.1)
    assert result.logprob_min == pytest.approx(-0.15)
    assert result.output_token_count == 2


def _make_client_error(message: str, code: int = 400):
    """Construct a real google-genai ClientError via its actual __init__
    signature so the test exercises the production attribute layout
    (.code, .message, str(exc) format) — NOT a hand-built mock that
    masks SDK drift. The previous version of these tests bypassed
    __init__ and set .status_code by hand; that hid a real bug where
    the production exception uses .code, not .status_code."""
    from google.genai import errors as genai_errors
    return genai_errors.ClientError(
        code,
        {"error": {"code": code, "message": message}},
    )


def test_gemini_flash_falls_back_when_api_rejects_logprobs(monkeypatch):
    """Production regression: the Gemini 2.5 series rejects
    response_logprobs=True with a 400 INVALID_ARGUMENT 'Logprobs is
    not enabled for models/...'. The adapter must catch that specific
    error and fall back to plain generate() rather than propagating
    the failure (which would empty the cascade step and force the
    router to escalate every Gemini call). Same defensive degradation
    as the Anthropic / o3 / vertex no-logprob path.

    Test uses a real ClientError instance constructed via the SDK's
    own __init__ — NOT a hand-built mock — so we'd catch any future
    drift in the .code attribute name or the str(exc) format."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_adapter import GeminiFlash

    adapter = GeminiFlash()
    fake_400 = _make_client_error(
        "Logprobs is not enabled for models/gemini-2.5-flash"
    )

    structured_call_count = 0
    plain_call_count = 0

    def fake_generate_content(model, contents, config):
        nonlocal structured_call_count, plain_call_count
        # Inspect the config to tell which surface we're being called from.
        if getattr(config, "response_logprobs", False):
            structured_call_count += 1
            raise fake_400
        plain_call_count += 1
        return _ns(text="severity: high\nconfidence: 7", candidates=[])

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=fake_generate_content)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    # Structured call was attempted and rejected; plain call was used.
    assert structured_call_count == 1
    assert plain_call_count == 1
    # Result has text but no logprob signal — router falls through.
    assert result.text == "severity: high\nconfidence: 7"
    assert result.logprob_mean is None
    assert result.logprob_min is None
    assert result.output_token_count == 0


def test_gemini_flash_lite_falls_back_when_api_rejects_logprobs(monkeypatch):
    """Mirror of the Flash regression test for Flash Lite — same 400
    is what the live API returned during the Phase 1 deploy probe."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_flash_lite_adapter import GeminiFlashLite

    adapter = GeminiFlashLite()
    fake_400 = _make_client_error(
        "Logprobs is not enabled for models/gemini-2.5-flash-lite"
    )

    def fake_generate_content(model, contents, config):
        if getattr(config, "response_logprobs", False):
            raise fake_400
        return _ns(text="vulnerable: no\nconfidence: 9", candidates=[])

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=fake_generate_content)

    adapter._client = _FakeClient()
    result = adapter.generate_structured("p")

    assert result.text == "vulnerable: no\nconfidence: 9"
    assert result.logprob_mean is None
    assert result.output_token_count == 0


def test_gemini_flash_propagates_non_logprob_400(monkeypatch):
    """Other 400s (auth issue, malformed prompt, etc.) MUST still
    propagate — the fallback is narrowly scoped to the 'Logprobs is
    not enabled' message so we don't paper over real failures."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    from models.gemini_adapter import GeminiFlash
    from google.genai import errors as genai_errors

    adapter = GeminiFlash()
    other_400 = _make_client_error("malformed prompt")

    def fake_generate_content(model, contents, config):
        raise other_400

    class _FakeClient:
        def __init__(self):
            self.models = _ns(generate_content=fake_generate_content)

    adapter._client = _FakeClient()
    with pytest.raises(genai_errors.ClientError):
        adapter.generate_structured("p")


def test_is_logprob_unsupported_helper_handles_attribute_drift():
    """Guard: the helper must work whether the SDK exposes the HTTP
    code as .code (current) or .status_code (older). This is the
    exact bug class that caused the first hotfix to fail in
    production despite passing mock-based tests."""
    from models.gemini_adapter import _is_logprob_unsupported_error
    from google.genai import errors as genai_errors

    # Production shape: real ClientError has .code, not .status_code.
    real = _make_client_error("Logprobs is not enabled for models/foo")
    assert _is_logprob_unsupported_error(real) is True

    # Older-SDK shape simulation: only .status_code is set.
    class _OldStyle(Exception):
        status_code = 400
        def __str__(self):
            return "400 ... Logprobs is not enabled for models/foo"
    assert _is_logprob_unsupported_error(_OldStyle()) is True

    # Wrong code → False.
    e404 = genai_errors.ClientError(404, {"error": {"code": 404, "message": "Logprobs is not enabled"}})
    assert _is_logprob_unsupported_error(e404) is False

    # 400 but a different message → False (don't paper over real failures).
    e_other = _make_client_error("malformed prompt")
    assert _is_logprob_unsupported_error(e_other) is False


def test_default_generate_structured_is_no_signal():
    """An adapter that doesn't override generate_structured (Anthropic,
    o3, vertex) should inherit the base no-signal path — the router
    then falls back to self-report parsing."""
    from models.base import Model, GenerationResult

    class _Stub(Model):
        def generate(self, prompt: str) -> str:
            return "severity: low"

    result = _Stub().generate_structured("p")
    assert isinstance(result, GenerationResult)
    assert result.text == "severity: low"
    assert result.logprob_mean is None
    assert result.logprob_min is None
    assert result.output_token_count == 0


# ── CascadeAwareRouter — logprob-vs-self-report decision rule ──────
#
# The router prefers the logprob signal when present, falls back to the
# self-report integer when the adapter doesn't expose logprobs (Anthropic,
# o3, vertex), and treats "no signal at all" as below-threshold.

import math  # noqa: E402

from router.cascade_router import (  # noqa: E402
    _logprob_to_probability,
    DEFAULT_LOGPROB_THRESHOLD,
)


def test_logprob_to_probability_round_trip():
    # exp(log(p)) ≈ p for sane inputs; clamps at 1.0 for slightly
    # positive logprobs (which shouldn't happen in practice but
    # shouldn't crash the router either).
    assert _logprob_to_probability(None) is None
    assert _logprob_to_probability(0.0) == pytest.approx(1.0)
    assert _logprob_to_probability(math.log(0.5)) == pytest.approx(0.5)
    assert _logprob_to_probability(-1e6) == 0.0  # underflow → 0


def test_router_uses_logprob_when_above_threshold():
    """Logprob signal present and above threshold → accept, no escalation,
    confidence_signal='logprob' even though self-report says low."""
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        # Self-report says LOW but logprob says HIGH (probability ~0.95)
        # — this is the canonical Level 2 win: model wrote a low digit
        # but its actual token-distribution is confident.
        return {
            "output": "severity: high\nconfidence: 3",
            "latency_ms": 100,
            "cost_usd": 0.0001,
            "error": None,
            "logprob_mean": math.log(0.95),
            "logprob_min": math.log(0.90),
            "output_token_count": 4,
        }

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
        logprob_threshold=0.85,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is False
    assert result.accepted_model == "cheap"
    assert result.confidence_signal == "logprob"
    assert result.initial_logprob_confidence == pytest.approx(0.95, abs=1e-3)
    assert result.accepted_logprob_confidence == pytest.approx(0.95, abs=1e-3)
    # Self-report still recorded for telemetry / divergence study.
    assert result.initial_confidence == 3
    assert runs == ["cheap"]


def test_router_escalates_when_logprob_below_threshold_overriding_high_self_report():
    """Logprob is the source of truth: cheap model writes 'confidence: 9'
    but its token logprobs say probability=0.30. Escalate anyway —
    this is the overconfident-wrong failure mode Level 2 was built to
    catch."""
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        if model == "cheap":
            return {
                "output": "severity: high\nconfidence: 9",  # OVERCONFIDENT
                "latency_ms": 100,
                "cost_usd": 0.0001,
                "error": None,
                "logprob_mean": math.log(0.30),  # but logprob disagrees
                "logprob_min": math.log(0.10),
                "output_token_count": 6,
            }
        if model == "mid":
            return {
                "output": "severity: high\nconfidence: 9",
                "latency_ms": 200,
                "cost_usd": 0.001,
                "error": None,
                "logprob_mean": math.log(0.92),
                "logprob_min": math.log(0.80),
                "output_token_count": 6,
            }
        raise AssertionError(f"unexpected model {model}")

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
        logprob_threshold=0.85,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.initial_model == "cheap"
    assert result.escalation_model == "mid"
    assert result.confidence_signal == "logprob"
    assert result.initial_logprob_confidence == pytest.approx(0.30, abs=1e-3)
    assert result.escalation_logprob_confidence == pytest.approx(0.92, abs=1e-3)
    # Self-report was 9 on both — would have NEVER escalated under v1.
    assert result.initial_confidence == 9
    assert result.below_threshold is False
    assert runs == ["cheap", "mid"]


def test_router_falls_back_to_self_report_when_logprob_missing():
    """Adapter that doesn't override generate_structured (Anthropic, o3,
    vertex) → logprob_mean is None → router uses the self-report path
    with the legacy escalation_threshold."""
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        if model == "cheap":
            return {
                "output": "severity: high\nconfidence: 5",  # below 7
                "latency_ms": 100,
                "cost_usd": 0.0001,
                "error": None,
                "logprob_mean": None,  # no signal — Anthropic-style
                "logprob_min": None,
                "output_token_count": 0,
            }
        return {
            "output": "severity: high\nconfidence: 9",
            "latency_ms": 200,
            "cost_usd": 0.001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
        logprob_threshold=0.85,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.confidence_signal == "self_report"
    assert result.initial_logprob_confidence is None
    assert result.escalation_logprob_confidence is None
    # Decision still works through the legacy 1-10 channel.
    assert result.initial_confidence == 5
    assert result.escalation_confidence == 9
    assert runs == ["cheap", "mid"]


def test_router_escalates_when_no_signal_at_all():
    """Both signals missing — model returned no parseable confidence
    AND adapter exposed no logprobs. Treat as below-threshold so we
    escalate (matches v1 'confidence is None' behavior)."""
    matrix = [
        _matrix_row("SecurityVuln", "cheap", 0.93, 0.0001),
        _matrix_row("SecurityVuln", "mid", 0.97, 0.001),
    ]
    runs: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        runs.append(model)
        return {
            "output": "severity: high",  # no 'confidence: N' line
            "latency_ms": 100,
            "cost_usd": 0.0001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    router = CascadeAwareRouter(
        lookup_router=_fake_lookup(matrix),
        model_runner=runner,
        escalation_threshold=7,
        logprob_threshold=0.85,
    )
    result = router.run_step("...", "SecurityVuln", _parse_conf)

    assert result.escalated is True
    assert result.confidence_signal == "none"
    assert result.initial_confidence is None
    assert result.initial_logprob_confidence is None


def test_router_default_logprob_threshold_is_documented_placeholder():
    """Calibrated 2026-05-06 to 0.96 (Youden's J = 0.643 against 90
    GPT-4o-mini calls). Guard against silent drift — if you change
    the constant, update the calibration comment in cascade_router.py
    and bump this test."""
    assert DEFAULT_LOGPROB_THRESHOLD == 0.96


# ── Live router (route_and_run + compare_all_models) ───────────────
#
# Verifies the end-to-end "classify → pick cheapest passing → call
# model → cascade if low confidence" flow with a mocked model runner.
# Routing uses the real cost_matrix.csv that ships in the repo — the
# cost matrix is the production source of truth, not a fixture, so
# the tests fail loudly if its contents drift in a way the live
# router can't handle.

from router.live_router import (  # noqa: E402
    route_and_run,
    compare_all_models,
    _CONFIDENCE_INSTRUCTION,
)


def test_live_router_routes_security_vuln_to_flash_lite():
    """SecurityVuln's cheapest passing model in the shipped cost matrix
    is Flash Lite. With a runner that returns high-confidence text,
    routing accepts the initial pick without escalating."""
    calls: list[str] = []

    def runner(model: str, prompt: str) -> dict:
        calls.append(model)
        assert _CONFIDENCE_INSTRUCTION in prompt  # confidence wrap applied
        return {
            "output": "vulnerable: yes\nconfidence: 9",
            "latency_ms": 123.0,
            "cost_usd": 0.0001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    result = route_and_run(
        task="Is this code vulnerable? def f(): pass",
        task_type="SecurityVuln",
        model_runner=runner,
    )

    assert result.model_used == "gemini-2.5-flash-lite"
    assert result.cascaded is False
    assert result.initial_model == "gemini-2.5-flash-lite"
    assert result.escalation_model is None
    assert result.confidence == 9
    assert result.below_threshold is False
    assert calls == ["gemini-2.5-flash-lite"]
    assert result.response == "vulnerable: yes\nconfidence: 9"
    assert result.latency_ms == 123.0


def test_live_router_cascades_when_initial_confidence_below_threshold():
    """When the cheapest model returns low confidence the router must
    escalate to the next-cheapest qualifying model — exactly once."""
    calls: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        calls.append(model)
        # First call (cheapest) returns low conf, escalation returns high.
        conf = 4 if model == "gemini-2.5-flash-lite" else 9
        return {
            "output": f"vulnerable: yes\nconfidence: {conf}",
            "latency_ms": 100.0,
            "cost_usd": 0.0001 if model == "gemini-2.5-flash-lite" else 0.001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    result = route_and_run(
        task="Some SQL injection test",
        task_type="SecurityVuln",
        model_runner=runner,
    )

    assert result.cascaded is True
    assert result.initial_model == "gemini-2.5-flash-lite"
    assert result.initial_confidence == 4
    assert result.escalation_model is not None
    assert result.escalation_model != result.initial_model
    assert result.escalation_confidence == 9
    assert result.model_used == result.escalation_model
    # Two calls — initial + one escalation, never more.
    assert len(calls) == 2


def test_lookup_router_all_fail_routes_to_cheapest_not_highest_score():
    """When no model clears MIN_ACCEPTABLE_SCORE, the router must route to
    the CHEAPEST model, not the highest-scoring one. Every output needs
    human review regardless of model, so paying a premium for a
    marginally-higher but still-unreliable score is the opposite of
    CACR's cost-optimization thesis."""
    matrix = [
        # Highest score, most expensive — the old behavior would pick this.
        _matrix_row("CodeSummarization", "premium", 0.52, 0.00325),
        # Lowest cost, lower score — the correct pick now.
        _matrix_row("CodeSummarization", "cheap", 0.42, 0.00006),
        _matrix_row("CodeSummarization", "mid", 0.40, 0.00065),
    ]
    decision = _fake_lookup(matrix).route("CodeSummarization")

    assert decision.recommended_model == "cheap"
    assert decision.recommended_model != "premium"  # never the priciest
    assert decision.expected_cost == 0.00006
    assert decision.below_threshold is True
    assert decision.warning is not None
    assert "cheap" in decision.warning
    assert "human review" in decision.warning.lower()


def test_live_router_flags_below_threshold_for_codesummarization():
    """No model in the shipped matrix scores >= 0.70 on CodeSummarization.
    The router must route to the cheapest model and surface
    below_threshold + warning rather than silently picking a sub-floor
    model — and rather than picking the priciest model by score."""
    def runner(_model: str, _prompt: str) -> dict:
        return {
            "output": "summary text\nconfidence: 6",
            "latency_ms": 50.0,
            "cost_usd": 0.0001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    result = route_and_run(
        task="Summarize this snippet",
        task_type="CodeSummarization",
        model_runner=runner,
    )

    assert result.below_threshold is True
    assert result.warning is not None
    assert "0.7" in result.warning  # references MIN_ACCEPTABLE_SCORE
    # All-fail path routes to the cheapest model in the shipped matrix
    # (Flash Lite on CodeSummarization), not the highest-scoring Opus.
    assert result.model_used == "gemini-2.5-flash-lite"


def test_compare_all_models_returns_per_model_results_and_routing_pick():
    """compare_all_models fans out to every model in MODEL_COSTS and
    flags which one the router would have picked. Mocked runner keeps
    costs/latencies deterministic so the cost-saved math is exact."""
    seen: list[str] = []

    def runner(model: str, _prompt: str) -> dict:
        seen.append(model)
        # Per-model deterministic cost so we can assert the sum.
        cost = 0.001 if model == "claude-opus-4-7" else 0.0001
        return {
            "output": f"{model} says: vulnerable: no\nconfidence: 8",
            "latency_ms": 100.0,
            "cost_usd": cost,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    result = compare_all_models(
        task="Is this vulnerable?",
        task_type="SecurityVuln",
        model_runner=runner,
    )

    from router.cost_model import MODEL_COSTS
    model_count = len(MODEL_COSTS)
    assert len(result["results"]) == model_count
    assert set(seen) == set(MODEL_COSTS.keys())
    # Routed pick exists in the per-model results and matches the
    # cheapest-passing SecurityVuln model from the cost matrix.
    assert result["routed_model"] == "gemini-2.5-flash-lite"
    routed_row = next(r for r in result["results"] if r["model"] == result["routed_model"])
    assert result["routed_cost_estimate"] == routed_row["cost_usd"]
    # Cost-savings math: total - routed.
    expected_total = (model_count - 1) * 0.0001 + 0.001
    assert result["total_cost_if_all_models_run"] == pytest.approx(expected_total, abs=1e-8)
    assert result["cost_saved_vs_running_all"] == pytest.approx(
        expected_total - routed_row["cost_usd"], abs=1e-8
    )


# ── /api/route param-name regression ──────────────────────────────
#
# /api/route used to read `task` only and silently default to
# CodeReview when absent — sending `task_type=SecurityVuln` got
# routed as CodeReview. Endpoint now accepts task_type (canonical) +
# task (legacy alias) and rejects requests that supply neither.

def test_api_route_honors_task_type_param():
    from api.main import app
    client = app.test_client()
    r = client.post(
        "/api/route",
        json={"prompt": "import os; os.system(x)", "task_type": "SecurityVuln"},
    )
    assert r.status_code == 200
    body = r.get_json()
    # The reasoning string carries the resolved task — confirms task_type
    # actually flowed into the routing decision and wasn't dropped.
    assert "SecurityVuln" in (body.get("reasoning") or "")


def test_api_route_still_accepts_legacy_task_param():
    from api.main import app
    client = app.test_client()
    r = client.post(
        "/api/route",
        json={"prompt": "def f(): pass", "task": "CodeReview"},
    )
    assert r.status_code == 200
    assert "CodeReview" in (r.get_json().get("reasoning") or "")


def test_api_route_rejects_missing_task_type():
    """No silent CodeReview default — caller must specify the task."""
    from api.main import app
    client = app.test_client()
    r = client.post("/api/route", json={"prompt": "def f(): pass"})
    assert r.status_code == 400
    assert "task_type" in (r.get_json().get("detail") or "")


def test_api_route_task_type_wins_over_legacy_task():
    """If a caller passes both, task_type (canonical) takes precedence."""
    from api.main import app
    client = app.test_client()
    r = client.post(
        "/api/route",
        json={"prompt": "x", "task": "CodeReview", "task_type": "SecurityVuln"},
    )
    assert r.status_code == 200
    assert "SecurityVuln" in (r.get_json().get("reasoning") or "")


def test_live_router_surfaces_runner_error_on_initial_call():
    """When the model_runner returns an error the route_and_run
    response must include it under .error so the API consumer can see
    the model failed even if the cascade returned text."""
    def runner(model: str, _prompt: str) -> dict:
        # Initial errors, escalation succeeds — error should still surface.
        if model == "gemini-2.5-flash-lite":
            return {
                "output": "",
                "latency_ms": 10.0,
                "cost_usd": 0.0,
                "error": "RuntimeError: API timeout",
                "logprob_mean": None,
                "logprob_min": None,
                "output_token_count": 0,
            }
        return {
            "output": "vulnerable: yes\nconfidence: 9",
            "latency_ms": 100.0,
            "cost_usd": 0.001,
            "error": None,
            "logprob_mean": None,
            "logprob_min": None,
            "output_token_count": 0,
        }

    result = route_and_run(
        task="x",
        task_type="SecurityVuln",
        model_runner=runner,
    )

    assert result.cascaded is True
    assert result.error == "RuntimeError: API timeout"
