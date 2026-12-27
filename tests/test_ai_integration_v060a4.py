from __future__ import annotations

import json
from pathlib import Path

import pytest

from spendwise.optional_ai import (
    DEFAULT_MODEL, ExternalAIError, api_configuration, game_review_payload,
    payload_fingerprint, request_external_coach, resolve_api_key,
    rule_based_game_review, test_api_connection as check_api_connection,
)
from spendwise.parsers import parse_bank_excel
from spendwise.terra_adapter import make_terra_game
from spendwise.terra_engine.game import choose, finish_day, option_reason, pending_events


class FakeResponse:
    def __init__(self, data=None, status=200):
        self._data = data or {"output_text": "모의 집계 근거 설명"}
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("simulated HTTP error")

    def json(self):
        return self._data


def _clear_ai_env(monkeypatch):
    for name in ("OPENAI_API_KEY", "OPENAI_MODEL"):
        monkeypatch.delenv(name, raising=False)


def _game_state():
    path = Path(__file__).parents[1] / "data" / "samples" / "sample_kakao_bank.xlsx"
    frame = parse_bank_excel(path.read_bytes(), "카카오뱅크")
    frame.attrs["synthetic"] = True
    state = make_terra_game(frame, 750_000, seed=42)
    for _ in range(32):
        pending = pending_events(state)
        if pending:
            event = pending[0]
            option = next(item for item in event["options"] if not option_reason(state, event, item))
            choose(state, event["id"], option["id"])
            break
        finish_day(state, state["day"])
    return state


def test_no_key_keeps_rule_based_mode(monkeypatch):
    _clear_ai_env(monkeypatch)
    config = api_configuration()
    assert config["provider"] == "unavailable"
    assert not config["available"] and not config["key_present"]
    with pytest.raises(ExternalAIError, match="API 키 미등록"):
        request_external_coach("model", {"budget": 1}, consent=True)


def test_environment_key_is_detected_without_exposure(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-environment-key")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
    config = api_configuration()
    assert config == {
        "key_present": True, "session_key_present": False,
        "environment_key_present": True, "available": True,
        "provider": "environment", "configured_model": "synthetic-model",
    }
    assert "synthetic-environment-key" not in repr(config)


def test_session_key_priority_and_removal_falls_back_to_environment(monkeypatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-environment-key")
    assert resolve_api_key("synthetic-session-key") == "synthetic-session-key"
    assert api_configuration("synthetic-session-key")["provider"] == "session"
    assert resolve_api_key("") == "synthetic-environment-key"
    assert api_configuration("")["provider"] == "environment"


def test_session_key_calls_responses_api_without_storage(monkeypatch):
    _clear_ai_env(monkeypatch)
    captured = {}

    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse()

    result = request_external_coach(
        "synthetic-model", {"context": "actual_spending_aggregates", "budget": 1000},
        consent=True, kind="consumer_coach", api_key="synthetic-session-key", post=post,
    )
    assert result == "모의 집계 근거 설명"
    assert captured["url"] == "https://api.openai.com/v1/responses"
    assert captured["json"]["store"] is False
    assert captured["json"]["max_output_tokens"] == 1400
    assert captured["headers"]["Authorization"] == "Bearer synthetic-session-key"
    assert "synthetic-session-key" not in json.dumps(captured["json"], ensure_ascii=False)


def test_explicit_connection_test_is_minimal_and_mocked(monkeypatch):
    _clear_ai_env(monkeypatch)
    captured = {}

    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse({"output_text": "연결 확인"})

    assert check_api_connection(DEFAULT_MODEL, api_key="synthetic-session-key", post=post) == "API 연결 성공"
    assert captured["json"]["store"] is False
    assert captured["json"]["max_output_tokens"] == 16
    assert captured["timeout"] == 20


@pytest.mark.parametrize(
    "status, message",
    [(401, "만료 또는 인증"), (403, "만료 또는 인증"),
     (429, "사용량 또는 잔액 부족"), (503, "일시적")],
)
def test_safe_api_errors_keep_rule_fallback(monkeypatch, status, message):
    _clear_ai_env(monkeypatch)
    with pytest.raises(ExternalAIError, match=message):
        request_external_coach(
            "model", {"context": "actual_spending_aggregates", "budget": 1}, consent=True,
            api_key="synthetic-session-key",
            post=lambda *_args, **_kwargs: FakeResponse(status=status),
        )


def test_game_review_is_aggregate_only_and_reproducible():
    payload = game_review_payload(_game_state())
    serialized = json.dumps(payload, ensure_ascii=False)
    for forbidden in ("ledger", "title", "event", "거래내용", "가맹점", "계좌번호", "일정명"):
        assert forbidden not in serialized
    assert payload["context"] == "educational_budget_game_only_not_actual_finance"
    review = rule_based_game_review(payload)
    assert "실제 소비와 분리" in review["summary"]
    assert review["strengths"] and review["actions"]
    assert payload_fingerprint("game_review", "model", payload) == payload_fingerprint("game_review", "model", payload)


def test_forbidden_raw_field_is_rejected(monkeypatch):
    _clear_ai_env(monkeypatch)
    with pytest.raises(ExternalAIError, match="식별 가능"):
        request_external_coach(
            "model", {"nested": {"거래내용": "원문"}}, consent=True,
            api_key="synthetic-session-key",
        )
