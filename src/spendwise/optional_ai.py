"""Opt-in aggregate-only OpenAI boundary.

The caller may pass a Streamlit session-only key; otherwise OPENAI_API_KEY is used.
This module never returns, writes, or logs a secret.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from typing import Any, Callable

import pandas as pd
import requests

from .analysis import spending_only


class ExternalAIError(RuntimeError):
    """Safe user-facing external AI failure."""


FORBIDDEN_FIELDS = {
    "거래내용", "거래원문", "가맹점", "가맹점명", "계좌번호", "카드번호", "승인번호",
    "이름", "전화번호", "이메일", "password", "api_key", "apikey", "secret",
    "merchant", "account", "filename", "일정명", "일정원문",
}
ALLOWED_KINDS = {"game_review", "consumer_coach", "combined_report"}
MAX_PAYLOAD_BYTES = 50_000
DEFAULT_MODEL = "gpt-6-luna"


def api_configuration(session_key: str | None = None) -> dict[str, Any]:
    """Return secret-free provider metadata for the UI."""
    session_key_present = bool((session_key or "").strip())
    environment_key_present = bool(os.environ.get("OPENAI_API_KEY", "").strip())
    return {
        "key_present": bool(session_key_present or environment_key_present),
        "session_key_present": session_key_present,
        "environment_key_present": environment_key_present,
        "available": bool(session_key_present or environment_key_present),
        "provider": "session" if session_key_present else ("environment" if environment_key_present else "unavailable"),
        "configured_model": os.environ.get("OPENAI_MODEL", "").strip() or DEFAULT_MODEL,
    }


def provider_label(config: dict[str, Any] | None = None) -> str:
    config = config or api_configuration()
    if config["provider"] == "session":
        return "직접 입력한 API 키 사용 중"
    if config["provider"] == "environment":
        return "환경변수 API 키 사용 중"
    return "외부 GPT 연결 없음 · 규칙 기반 사용"


def resolve_api_key(session_key: str | None = None) -> str:
    """Session input takes priority; the environment itself is never modified."""
    return (session_key or "").strip() or os.environ.get("OPENAI_API_KEY", "").strip()


def _contains_forbidden_field(value: Any, forbidden: set[str] = FORBIDDEN_FIELDS) -> bool:
    if isinstance(value, dict):
        return any(str(key).casefold() in {x.casefold() for x in forbidden}
                   or _contains_forbidden_field(item, forbidden) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_forbidden_field(item, forbidden) for item in value)
    return False


def validate_aggregate_payload(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict) or not payload:
        raise ExternalAIError("전송할 집계 데이터가 없습니다.")
    if _contains_forbidden_field(payload):
        raise ExternalAIError("원문 또는 식별 가능 필드는 외부 AI에 보낼 수 없습니다.")
    try:
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ExternalAIError("전송 집계의 형식을 확인하세요.") from exc
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise ExternalAIError("전송 집계가 너무 큽니다. 기간이나 항목을 줄여 주세요.")


def payload_fingerprint(kind: str, model: str, payload: dict[str, Any]) -> str:
    value = {"kind": kind, "model": model, "payload": payload}
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def aggregate_payload(
    dashboard: dict,
    plan: dict,
    mcheck: dict | None = None,
    *,
    decision: dict | None = None,
    recurring_summary: dict | None = None,
    game_summary: dict | None = None,
    goal: str | None = None,
    protected: list[str] | None = None,
) -> dict[str, Any]:
    """Build one source-labelled payload for menu 7 without raw rows or schedule names."""
    payload: dict[str, Any] = {
        "context": "actual_spending_aggregates_and_separate_planning_assumptions",
        "actual_spending": {
            "budget": int(dashboard["budget"]),
            "observed_spent": int(dashboard["observed_spent"]),
            "remaining": int(dashboard["remaining"]),
            "category_totals": [
                {"category": str(row["카테고리"]), "amount": int(row["관측금액"]), "count": int(row["건수"])}
                for row in dashboard.get("categories", [])
            ],
        },
        "future_schedule_plan": {
            "expected_amount": int(plan["future_expected"]),
            "unfunded_event_count": int(plan["unfunded_events"]),
            "note": "계획값이며 실제 거래가 아님",
        },
        "user_goal": str(goal or "미설정"),
        "protected_categories": [str(item) for item in (protected or [])],
    }
    # Keep the established public helper shape while the richer source-labelled
    # section is used by menu 7.
    payload["category_totals"] = payload["actual_spending"]["category_totals"]
    if mcheck:
        payload["price_and_behavior_change"] = {
            key: round(float(mcheck["totals"][key]), 2)
            for key in ("change", "price", "freq", "upgrade")
        } | {"note": "물가·빈도·건당 금액의 설명용 분해이며 인과 판정이 아님"}
    if decision:
        summary = decision.get("summary", [])
        if hasattr(summary, "to_dict"):
            summary = summary.to_dict("records")
        payload["decision_lab"] = {
            "scenario_count": len(summary),
            "estimated_balances": [
                int(round(float(row.get("예상잔액", row.get("가상예산잔액", 0)))))
                for row in summary[:6] if isinstance(row, dict)
            ],
            "note": "가정 기반 예상값이며 확정 금액이 아님",
        }
    if recurring_summary:
        payload["recurring_spending"] = recurring_summary
    if game_summary:
        payload["educational_game"] = game_summary
    validate_aggregate_payload(payload)
    return payload


def coaching_payload(frame: pd.DataFrame, goal: str, protected: list[str]) -> dict[str, Any]:
    """Build an external-coach payload without merchant names or transaction rows."""
    spend = spending_only(frame).copy()
    spend["출금액"] = pd.to_numeric(spend["출금액"], errors="coerce").fillna(0)
    grouped = spend.groupby("소비카테고리", dropna=False)["출금액"].agg(["sum", "count"]).reset_index()
    payload = {
        "context": "actual_spending_aggregates",
        "goal": str(goal),
        "protected_categories": [str(item) for item in protected],
        "spending_total": int(round(float(spend["출금액"].sum()))),
        "spending_count": int(len(spend)),
        "category_totals": [
            {"category": str(row["소비카테고리"]), "amount": int(round(row["sum"])), "count": int(row["count"])}
            for _, row in grouped.iterrows()
        ],
    }
    validate_aggregate_payload(payload)
    return payload


def game_review_payload(state: dict[str, Any]) -> dict[str, Any]:
    """Return allowlisted game aggregates without event text, IDs, dates, or transaction rows."""
    from .terra_engine.game import category_results, goals_status, money_status

    status = money_status(state)
    decisions = Counter(
        action.get("option") for action in state.get("actions", [])
        if action.get("kind") == "choose" and action.get("option") in {"save", "small", "usual", "planned"}
    )
    categories = [
        {
            "category": str(row["category"]),
            "planned": int(row["target"]),
            "game_spent": int(row["actual"]),
            "baseline": int(row["baseline"]),
        }
        for row in category_results(state)
    ]
    payload = {
        "context": "educational_budget_game_only_not_actual_finance",
        "game_status": str(state.get("status", "unknown")),
        "played_day": int(state.get("day", 0)),
        "game_budget": int(state.get("config", {}).get("budget", 0)),
        "game_remaining": int(status["remaining"]),
        "reserve_remaining": int(status["reserve_left"]),
        "choices": {key: int(decisions[key]) for key in ("save", "small", "usual", "planned")},
        "category_results": categories,
        "goals": [
            {"goal": str(row["goal"]), "passed": bool(row["passed"])}
            for row in goals_status(state)
        ],
        "protected_categories": [str(item) for item in state.get("config", {}).get("keep", [])],
        "reduce_categories": [str(item) for item in state.get("config", {}).get("reduce", [])],
        "limitations": [
            "게임 선택과 잔액은 실제 거래·계좌·미래 지출이 아님",
            "금액은 Python 게임 엔진이 계산하며 GPT는 설명만 담당",
        ],
    }
    validate_aggregate_payload(payload)
    return payload


def rule_based_game_review(payload: dict[str, Any]) -> dict[str, list[str] | str]:
    """Deterministic fallback that remains available without any AI provider."""
    choices = payload.get("choices", {})
    categories = payload.get("category_results", [])
    strengths: list[str] = []
    improvements: list[str] = []
    actions: list[str] = []
    if choices.get("save", 0):
        strengths.append(f"추가 지출을 피한 선택을 {choices['save']}회 했습니다.")
    if payload.get("reserve_remaining", 0) > 0:
        strengths.append(f"교육용 게임 예비비를 {payload['reserve_remaining']:,}원 남겼습니다.")
    over = sorted(
        (row for row in categories if row["game_spent"] > row["planned"]),
        key=lambda row: row["game_spent"] - row["planned"],
        reverse=True,
    )
    for row in over[:2]:
        gap = row["game_spent"] - row["planned"]
        improvements.append(f"{row['category']} 게임 지출이 배정액보다 {gap:,}원 많았습니다.")
        actions.append(f"다음 게임에서는 {row['category']} 선택 전에 남은 배정액을 확인해 보세요.")
    if not strengths:
        strengths.append("필수지출과 선택지출을 구분해 결과를 확인한 점이 좋습니다.")
    if not improvements:
        improvements.append("현재 집계에서는 배정액을 넘긴 카테고리가 두드러지지 않았습니다.")
    if not actions:
        actions.append("다음 게임에서도 필수지출과 예비비를 먼저 남겨 두세요.")
    return {
        "summary": (
            f"실제 소비와 분리된 교육용 게임 결과입니다. 게임 잔액은 "
            f"{int(payload.get('game_remaining', 0)):,}원이며 확정 금융 결과가 아닙니다."
        ),
        "strengths": strengths,
        "improvements": improvements,
        "actions": actions,
    }


def _response_text(data: dict[str, Any]) -> str:
    text = data.get("output_text") or data.get("text")
    if not text:
        text = "\n".join(
            part.get("text", "")
            for item in data.get("output", [])
            for part in item.get("content", [])
            if isinstance(part, dict) and part.get("type") in {"output_text", "text"}
        ).strip()
    if not text:
        raise ExternalAIError("외부 AI 응답에서 설명 텍스트를 찾지 못했습니다.")
    return str(text)


def _raise_for_response(response: Any) -> None:
    status = int(getattr(response, "status_code", 200))
    if status in {401, 403}:
        raise ExternalAIError("API 키 만료 또는 인증 오류 · 키와 모델 사용 권한을 확인하세요.")
    if status == 429:
        raise ExternalAIError("API 사용량 또는 잔액 부족 · 계정 한도와 크레딧을 확인하세요.")
    if status >= 500:
        raise ExternalAIError("AI 서비스가 일시적으로 응답하지 않습니다. 규칙 기반 결과를 사용하세요.")
    response.raise_for_status()


def test_api_connection(
    model: str,
    *,
    api_key: str | None = None,
    post: Callable[..., Any] = requests.post,
) -> str:
    """Perform one explicit, minimal Responses API request after a user click."""
    key = resolve_api_key(api_key)
    if not key:
        raise ExternalAIError("API 키 미등록")
    if not model.strip():
        raise ExternalAIError("사용할 모델 이름을 입력하세요.")
    try:
        response = post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": model.strip(),
                "input": "연결 확인용으로 '연결 확인'이라고만 답하세요.",
                "store": False,
                "max_output_tokens": 16,
            },
            timeout=20,
        )
        _raise_for_response(response)
        _response_text(response.json())
        return "API 연결 성공"
    except ExternalAIError:
        raise
    except Exception as exc:
        raise ExternalAIError("API 연결 실패 · 네트워크와 모델 설정을 확인하세요.") from exc


def request_external_coach(
    model: str,
    payload: dict[str, Any],
    *,
    consent: bool,
    kind: str = "consumer_coach",
    api_key: str | None = None,
    post: Callable[..., Any] = requests.post,
) -> str:
    """Call OpenAI directly after explicit consent using a session or environment key."""
    if not consent:
        raise ExternalAIError("외부 전송 동의가 필요합니다.")
    if kind not in ALLOWED_KINDS:
        raise ExternalAIError("허용되지 않은 AI 요청 종류입니다.")
    validate_aggregate_payload(payload)
    resolved_key = resolve_api_key(api_key)
    if not resolved_key:
        raise ExternalAIError("API 키 미등록 · 7번 메뉴에서 키를 연결하거나 OPENAI_API_KEY를 설정하세요.")
    if not model.strip():
        raise ExternalAIError("사용할 모델 이름을 입력하세요.")

    prompt = (
        "제공된 집계만 사용해 한국어로 답하세요. 실제 소비, 미래 계획, 교육용 게임을 명확히 구분하세요. "
        "발견한 패턴, 수치 근거, 잘한 점, 개선 행동, 예상 효과, 가정과 한계를 설명하되 "
        "새 금액을 계산하거나 성격·건강·소득·신원을 추론하지 마세요. 필수지출과 보호 항목을 존중하세요.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )
    try:
        response = post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {resolved_key}", "Content-Type": "application/json"},
            json={
                "model": model.strip(), "input": prompt, "store": False,
                "max_output_tokens": 1400,
            },
            timeout=30,
        )
        _raise_for_response(response)
        return _response_text(response.json())
    except ExternalAIError:
        raise
    except Exception as exc:
        raise ExternalAIError("외부 AI 요청에 실패했습니다. 설정·네트워크·요금 상태를 확인하세요.") from exc

