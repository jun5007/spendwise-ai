from datetime import date
from pathlib import Path

from spendwise.full_visuals import (
    dashboard_aggregates, original_pace_projection, mcheck_factor_bar,
    mcheck_relative_bar, mcheck_waterfall,
)
from spendwise.parsers import parse_bank_excel
from spendwise.team_integration import mcheck_comparison
from spendwise.terra_adapter import make_terra_game, money_status
from spendwise.price_insight import complete_observed_months
from spendwise.terra_pixel_scene import scene_html
from spendwise.terra_town_state import new_screen, playback_view
from spendwise.optional_ai import api_configuration, aggregate_payload, request_external_coach, ExternalAIError
import pytest


ROOT = Path(__file__).parents[1]


def synthetic_frame():
    path = ROOT / "data" / "samples" / "sample_kakao_bank.xlsx"
    frame = parse_bank_excel(path.read_bytes(), "카카오뱅크")
    frame.attrs["user_period_confirmed"] = True
    return frame


def test_original_pixel_scene_is_self_contained():
    html = scene_html("event", "카페·간식", 3, 31, "2026-12", "합성 선택 장면", 5000)
    assert "data:image/svg+xml;base64" in html
    assert "합성 선택 장면" in html
    assert "http://" not in html and "https://" not in html


def test_original_canvas_playback_view_matches_python_game_state():
    state = make_terra_game(synthetic_frame(), 750_000, seed=42)
    view = playback_view(state, new_screen())
    assert view["day"] == state["day"]
    assert view["money"]["remaining"] == money_status(state)["remaining"]
    assert view["phase"] in {"event", "evening", "complete", "insufficient"}
    assert view["deck"]["events"]


def test_spending_dashboard_aggregates_are_consistent():
    frame = synthetic_frame()
    month = frame["거래일시"].dt.to_period("M").astype(str).value_counts().index[0]
    result = dashboard_aggregates(frame, month)
    assert not result["category"].empty
    assert int(result["category"]["합계"].sum()) == int(result["daily"]["금액"].sum())


def test_original_pace_projection_exposes_formula():
    result = original_pace_projection(100_000, month="2026-12", as_of=date(2026, 12, 10))
    assert result["projected"] == 310_000
    assert "달력 경과일" in result["formula"]


def test_mcheck_original_graph_family_builds_from_same_decomposition():
    frame = synthetic_frame()
    months = complete_observed_months(frame)
    result = mcheck_comparison(frame, str(months[0]), str(months[-1]))
    assert len(mcheck_relative_bar(result["detail"]).data) == 2
    assert len(mcheck_factor_bar(result["detail"]).data) == 3
    assert len(mcheck_waterfall(result["totals"]).data) == 1


def test_external_ai_boundary_requires_consent_and_sends_aggregates_only(monkeypatch):
    dashboard = {"budget": 500_000, "observed_spent": 120_000, "remaining": 380_000,
                 "categories": [{"카테고리": "식비", "관측금액": 120_000, "건수": 10}]}
    plan = {"future_expected": 30_000, "unfunded_events": 0}
    payload = aggregate_payload(dashboard, plan)
    assert "거래내용" not in payload and payload["category_totals"][0]["category"] == "식비"
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-test-key")
    assert api_configuration()["key_present"] is True
    with pytest.raises(ExternalAIError):
        request_external_coach("model", payload, consent=False)

    captured = {}
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"output_text": "집계 근거 설명"}
    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return Response()
    assert request_external_coach("model", payload, consent=True, post=fake_post) == "집계 근거 설명"
    assert "거래내용" not in captured["json"]["input"]
    assert captured["headers"]["Authorization"] == "Bearer synthetic-test-key"
    with pytest.raises(ExternalAIError, match="식별 가능 필드"):
        request_external_coach("model", {"nested": {"거래내용": "금지"}}, consent=True, post=fake_post)


def test_external_ai_key_is_environment_only(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert api_configuration()["key_present"] is False
    with pytest.raises(ExternalAIError, match="OPENAI_API_KEY"):
        request_external_coach("model", {"budget": 1}, consent=True, post=lambda *_args, **_kwargs: None)
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    hub = (ROOT / "src" / "spendwise" / "team_hub.py").read_text(encoding="utf-8")
    assert "API 키 (현재 세션" not in source + hub
    assert "external_key=st.text_input" not in source + hub
