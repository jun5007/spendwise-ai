"""Reproducible, aggregate-only consumer choice experiments.

The Decision Lab does not predict an individual's future.  It applies explicit
user assumptions to the same observed spending baseline for every scenario.
"""

from __future__ import annotations

from copy import deepcopy

import pandas as pd

from .analysis import data_quality_report, spending_only

ESSENTIAL_CATEGORIES = {"식비", "교통", "주거/통신", "교육", "의료"}
RESULT_VERSION = "decision-lab-1.0"


def _observed_days(frame: pd.DataFrame) -> int:
    dates = pd.to_datetime(frame["거래일시"], errors="coerce").dropna()
    return max(int((dates.max().normalize() - dates.min().normalize()).days) + 1, 1) if not dates.empty else 1


def _quality_label(observed_days: int, transaction_count: int, review_count: int, total_count: int) -> tuple[str, str]:
    review_share = review_count / max(total_count, 1)
    if observed_days >= 28 and transaction_count >= 20 and review_share <= 0.2:
        return "기본 비교 가능", "28일 이상·소비 20건 이상·확인 필요 20% 이하"
    reasons = []
    if observed_days < 28:
        reasons.append("관측 28일 미만")
    if transaction_count < 20:
        reasons.append("소비 거래 20건 미만")
    if review_share > 0.2:
        reasons.append("확인 필요 거래 20% 초과")
    return "제한적 비교", " · ".join(reasons)


def compare_decisions(
    frame: pd.DataFrame,
    starting_budget: float,
    days: int,
    fixed_expenses: float,
    emergency_fund: float,
    savings_goal: float,
    scenarios: list[dict],
) -> dict:
    """Compare A/B/C choices against one immutable observed baseline.

    Each scenario may define ``reductions`` (category -> 0..1),
    ``extra_spend`` and a user-supplied educational ``satisfaction_delta``.
    """
    if frame is None or frame.empty:
        raise ValueError("소비 선택 실험에 사용할 거래가 없습니다.")
    if not scenarios or len(scenarios) > 5:
        raise ValueError("시나리오는 1개 이상 5개 이하이어야 합니다.")
    names = [str(item.get("name", "")).strip() for item in scenarios]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError("시나리오 이름은 비어 있지 않고 서로 달라야 합니다.")

    days = max(int(days), 1)
    starting_budget = max(float(starting_budget), 0.0)
    fixed_expenses = max(float(fixed_expenses), 0.0)
    emergency_fund = max(float(emergency_fund), 0.0)
    savings_goal = max(float(savings_goal), 0.0)
    spend = spending_only(frame).copy()
    if spend.empty:
        raise ValueError("소비로 확인된 거래가 없어 선택 실험을 제한합니다.")
    spend["소비카테고리"] = spend["소비카테고리"].fillna("기타").replace("", "기타")

    observed_days = _observed_days(frame)
    grouped = (
        spend.groupby("소비카테고리", as_index=False)
        .agg(관측합계=("출금액", "sum"), 거래수=("출금액", "size"), 거래중앙값=("출금액", "median"))
        .sort_values("관측합계", ascending=False)
    )
    grouped["관측일평균"] = grouped["관측합계"] / observed_days
    grouped["실험기간기준"] = grouped["관측일평균"] * days
    grouped["필수후보"] = grouped["소비카테고리"].isin(ESSENTIAL_CATEGORIES)
    category_daily = grouped.set_index("소비카테고리")["관측일평균"].to_dict()
    baseline_spend = float(grouped["실험기간기준"].sum())

    rows = []
    normalized_scenarios = []
    for scenario in deepcopy(scenarios):
        requested_reductions = {
            str(category): min(max(float(rate), 0.0), 1.0)
            for category, rate in scenario.get("reductions", {}).items()
            if float(rate) > 0
        }
        essential_adjustments = sorted(category for category in requested_reductions if category in ESSENTIAL_CATEGORIES)
        reductions = {
            category: rate
            for category, rate in requested_reductions.items()
            if category not in ESSENTIAL_CATEGORIES
        }
        reduction = sum(category_daily.get(category, 0.0) * days * rate for category, rate in reductions.items())
        extra_spend = max(float(scenario.get("extra_spend", 0)), 0.0)
        simulated_spend = max(baseline_spend - reduction + extra_spend, 0.0)
        remaining = starting_budget - fixed_expenses - simulated_spend
        reserve_gap = remaining - emergency_fund
        satisfaction = int(min(max(float(scenario.get("satisfaction_delta", 0)), -100), 100))
        applied = [
            f"{category} {rate:.0%} 감소"
            for category, rate in reductions.items()
            if category in category_daily
        ]
        applied.extend(
            f"{category} {requested_reductions[category]:.0%} 요청(필수 후보 보호·계산 제외)"
            for category in essential_adjustments
        )
        if extra_spend:
            applied.append(f"추가 일정 {extra_spend:,.0f}원")
        rows.append({
            "시나리오": scenario["name"],
            "예상시뮬레이션지출": round(simulated_spend),
            "관측기준선차이": round(simulated_spend - baseline_spend),
            "가상예산잔액": round(remaining),
            "비상금제외여유": round(reserve_gap),
            "저축목표달성": remaining >= emergency_fund + savings_goal,
            "필수지출유지": "유지 가정" if not essential_adjustments else "보호됨 · 감축 계산 제외",
            "생활만족가정": satisfaction,
            "적용조건": " · ".join(applied) if applied else "현재 관측 패턴 유지",
        })
        normalized_scenarios.append({
            "name": scenario["name"],
            "reductions": requested_reductions,
            "applied_reductions": reductions,
            "protected_essential_categories": essential_adjustments,
            "extra_spend": extra_spend,
            "satisfaction_delta": satisfaction,
        })

    quality = data_quality_report(frame)
    review_count = int(quality["확인필요거래수"])
    quality_label, quality_rule = _quality_label(observed_days, len(spend), review_count, len(frame))
    other_amount = float(spend.loc[spend["소비카테고리"] == "기타", "출금액"].sum())
    review_outflow = float(frame.loc[frame["표준거래유형"] == "확인 필요", "출금액"].clip(lower=0).sum())
    evidence = {
        "결과버전": RESULT_VERSION,
        "관측시작일": pd.to_datetime(frame["거래일시"]).min().date(),
        "관측종료일": pd.to_datetime(frame["거래일시"]).max().date(),
        "관측일수": observed_days,
        "전체거래수": int(len(frame)),
        "소비포함거래수": int(len(spend)),
        "분석제외거래수": int(len(frame) - len(spend)),
        "확인필요거래수": review_count,
        "기타카테고리금액": other_amount,
        "확인필요출금액": review_outflow,
        "실험기간일": days,
        "관측소비기준선": round(baseline_spend),
        "데이터판정": quality_label,
        "판정기준": quality_rule,
    }
    assumptions = [
        f"관측 {observed_days}일의 소비 합계를 일평균으로 환산하고 모든 시나리오에 동일한 {days}일 기간을 적용했습니다.",
        "감축액 = 카테고리 관측 일평균 × 실험 일수 × 사용자가 정한 감축률입니다.",
        "식비·교통·주거/통신·교육·의료는 필수 후보로 보호하며 감축을 요청해도 절감액 계산에서 제외합니다.",
        "가상 예산 잔액 = 시작 생활비 - 예정 필수지출 - 예상 시뮬레이션 지출입니다.",
        "저축 목표는 가상 예산 잔액이 보호할 비상금과 목표액의 합 이상일 때만 달성으로 표시합니다.",
        "생활 만족 변화는 예측값이 아니라 사용자가 비교를 위해 정한 교육용 가정입니다.",
        "확인 필요 거래, 현금 사용, 다른 계좌와 관측 기간 밖 소비는 기준선에 포함되지 않을 수 있습니다.",
    ]
    return {
        "summary": pd.DataFrame(rows),
        "category_basis": grouped.reset_index(drop=True),
        "evidence": evidence,
        "assumptions": assumptions,
        "scenarios": normalized_scenarios,
    }

