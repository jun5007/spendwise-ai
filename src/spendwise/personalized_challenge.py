"""Aggregate-only personalized challenge construction.

The module never exposes transaction descriptions.  Observed spending is used
only to scale synthetic educational events.  Result differences are game
simulation values, not realized savings or financial advice.
"""

from __future__ import annotations

from copy import deepcopy

import pandas as pd

from .analysis import data_quality_report, spending_only
from .choice_game import start_game


ESSENTIAL_CATEGORIES = {"교통", "주거/통신", "교육", "의료"}
EVENT_TITLES = {
    "식비": "한 끼 식사 예산 선택",
    "카페": "카페·음료 소비 선택",
    "교통": "필수 이동비 선택",
    "쇼핑": "쇼핑 구매 시점 선택",
    "여가": "여가 활동 예산 선택",
    "주거/통신": "주거·통신비 점검",
    "교육": "학습 비용 선택",
    "의료": "건강 관련 필수지출 선택",
    "금융수수료": "금융 수수료 확인",
    "기타": "기타 지출 목적 확인",
}


def _rounded_amount(value: float) -> int:
    return max(int(round(float(value) / 500) * 500), 500)


def _event_for_category(category: str, median_amount: float) -> dict:
    baseline = _rounded_amount(median_amount)
    essential = category in ESSENTIAL_CATEGORIES
    if essential:
        amounts = [baseline, baseline * 0.85, baseline * 0.7, baseline * 0.6]
        labels = [
            "관측 기준과 비슷하게 사용한다",
            "필요한 수준을 유지하며 비교한다",
            "할인·지원 조건을 확인한다",
            "필수 기능을 지키는 최소 대안을 고른다",
        ]
        moods = [7, 7, 6, 5]
        details = [
            "실제 관측 중앙값을 반올림한 교육용 기준입니다.",
            "필수 목적은 유지하고 가격이나 조건만 비교합니다.",
            "할인이나 지원이 실제로 가능한지는 별도로 확인해야 합니다.",
            "필수지출을 없애지 않고 기능을 유지하는 가상 대안입니다.",
        ]
    else:
        amounts = [baseline, baseline * 0.75, baseline * 0.45, 0]
        labels = [
            "관측 기준과 비슷하게 사용한다",
            "예산 상한을 정하고 선택한다",
            "더 낮은 비용의 대안을 선택한다",
            "이번 선택은 보류하고 목적을 다시 확인한다",
        ]
        moods = [7, 6, 5, 3]
        details = [
            "실제 관측 중앙값을 반올림한 교육용 기준입니다.",
            "지출 전에 상한을 정했다는 게임상의 선택입니다.",
            "같은 목적을 더 낮은 비용으로 달성할 수 있다고 가정합니다.",
            "필수지출이 아닌 경우에만 가능한 가상 대안입니다.",
        ]
    rounded = [_rounded_amount(amount) if amount else 0 for amount in amounts]
    return {
        "id": f"personal-{category}",
        "category": category,
        "title": EVENT_TITLES.get(category, f"{category} 지출 선택"),
        "essential": essential,
        "observed_basis": baseline,
        "choices": {
            label: (-amount, mood)
            for label, amount, mood in zip(labels, rounded, moods)
        },
        "details": details,
    }


def build_personalized_plan(frame: pd.DataFrame | None, event_limit: int = 5) -> dict:
    """Build category baselines and at most five aggregate-only events."""
    quality = data_quality_report(frame)
    if frame is None or frame.empty:
        return {
            "품질": quality,
            "월간관측기준": 0.0,
            "카테고리기준": [],
            "이벤트": [],
            "주의": quality["안내"],
        }

    spend = spending_only(frame)
    if spend.empty:
        return {
            "품질": quality,
            "월간관측기준": 0.0,
            "카테고리기준": [],
            "이벤트": [],
            "주의": "소비로 확인된 출금 거래가 없어 개인화 이벤트를 만들지 않았습니다.",
        }

    days = quality["분석기간일"]
    total = float(spend["출금액"].sum())
    rows = []
    for category, group in spend.groupby("소비카테고리"):
        daily = (
            group.assign(날짜=group["거래일시"].dt.normalize())
            .groupby("날짜")["출금액"]
            .sum()
            .reindex(pd.date_range(quality["시작일"].normalize(), quality["종료일"].normalize()), fill_value=0)
        )
        weekly = daily.resample("7D").sum()
        variability = (
            float(weekly.std(ddof=0) / weekly.mean())
            if len(weekly) >= 2 and weekly.mean() > 0
            else None
        )
        rows.append({
            "카테고리": str(category),
            "관측합계": float(group["출금액"].sum()),
            "월간환산기준": float(group["출금액"].sum() / days * 30),
            "거래중앙값": float(group["출금액"].median()),
            "거래수": int(len(group)),
            "소비비중": float(group["출금액"].sum() / total) if total else 0.0,
            "주간변동계수": round(variability, 3) if variability is not None else None,
            "필수후보": str(category) in ESSENTIAL_CATEGORIES,
        })
    rows.sort(key=lambda item: (-item["관측합계"], item["카테고리"]))
    selected = rows[: max(1, int(event_limit))]
    events = [
        _event_for_category(row["카테고리"], row["거래중앙값"])
        for row in selected
    ]
    warning = quality["안내"]
    if quality["데이터상태"] != "기본 분석 가능":
        warning += " 개인화 금액은 확정 예산이 아니라 합성 게임 선택지를 조정하는 데만 사용합니다."
    return {
        "품질": quality,
        "월간관측기준": float(total / days * 30),
        "카테고리기준": rows,
        "이벤트": events,
        "주의": warning,
    }


def start_personalized_challenge(
    plan: dict,
    budget: float,
    essential_expenses: float,
    savings_goal: float,
) -> dict:
    if not plan.get("이벤트"):
        raise ValueError("개인화 이벤트를 만들 수 있는 소비 거래가 없습니다.")
    state = start_game(budget, 30, essential_expenses, savings_goal)
    state["_game_mode"] = "personalized"
    state["개인화이벤트"] = deepcopy(plan["이벤트"])
    state["개인화계획"] = deepcopy(plan)
    return state


def personalized_challenge_result(state: dict) -> dict:
    if state.get("_game_mode") != "personalized":
        raise ValueError("개인화 챌린지 상태가 아닙니다.")
    history = state.get("기록", [])
    reference = float(sum(record.get("관측기준금액", 0) for record in history))
    selected = float(-sum(min(float(record.get("잔액변화", 0)), 0) for record in history))
    difference = reference - selected
    category_rows = []
    for record in history:
        category_rows.append({
            "카테고리": record.get("카테고리", "기타"),
            "관측기준금액": float(record.get("관측기준금액", 0)),
            "게임선택금액": float(-min(float(record.get("잔액변화", 0)), 0)),
            "선택": record.get("선택", ""),
        })
    if difference > 0:
        feedback = f"게임 선택 지출이 이벤트 기준보다 {difference:,.0f}원 낮았습니다. 이는 시뮬레이션 차이이며 실제 절약액이 아닙니다."
    elif difference < 0:
        feedback = f"게임 선택 지출이 이벤트 기준보다 {abs(difference):,.0f}원 높았습니다. 선택 목적과 필수 여부를 함께 확인하세요."
    else:
        feedback = "게임 선택 지출이 이벤트 기준과 같았습니다. 실제 지출 변화는 다음 관측 기간에서 별도로 확인해야 합니다."
    plan = state.get("개인화계획", {})
    return {
        "월간관측기준": float(plan.get("월간관측기준", 0)),
        "이벤트관측기준": reference,
        "게임선택지출": selected,
        "시뮬레이션차이": difference,
        "카테고리결과": category_rows,
        "피드백": feedback,
        "주의": "관측 소비와 게임 규칙을 비교한 교육용 결과입니다. 실제 절약액·잔액·미래 소비를 의미하지 않습니다.",
    }
