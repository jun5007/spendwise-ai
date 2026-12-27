from __future__ import annotations

import math
import pandas as pd
from .analysis import spending_only


def visit_reduction_savings(visits_before: int, visits_after: int, average_price: float, weeks: int = 4) -> float:
    """Expected saving from reducing a repeated visit habit for a fixed horizon."""
    before = max(int(visits_before), 0)
    after = min(max(int(visits_after), 0), before)
    return float((before - after) * max(float(average_price), 0) * max(int(weeks), 0))


def simulate(frame: pd.DataFrame, monthly_income: float, current_balance: float, reductions: dict[str, float] | None = None, extra_spend: float = 0, savings_goal: float = 0) -> dict[str, float | int | str]:
    reductions = reductions or {}
    spend = spending_only(frame)
    if spend.empty:
        baseline = 0.0
    else:
        span = max((spend["거래일시"].max() - spend["거래일시"].min()).days / 30.44, 1)
        baseline = float(spend["출금액"].sum()) / span
    saved = 0.0
    for category, rate in reductions.items():
        category_monthly = baseline * (float(spend.loc[spend["소비카테고리"] == category, "출금액"].sum()) / max(float(spend["출금액"].sum()), 1)) if not spend.empty else 0
        saved += category_monthly * min(max(rate, 0), 1)
    extra_spend = max(float(extra_spend), 0)
    net_saved = saved - extra_spend
    projected = max(baseline - net_saved, 0)
    monthly_surplus = monthly_income - projected
    months = 0 if savings_goal <= current_balance else (math.ceil((savings_goal - current_balance) / monthly_surplus) if monthly_surplus > 0 else -1)
    return {
        "기준월지출": round(baseline), "예상월지출": round(projected), "예상월잔액증가": round(monthly_surplus),
        "총절감액": round(saved), "추가지출": round(extra_spend), "순절감액": round(net_saved),
        "월절감액": round(net_saved), "목표달성개월": months, "구분": "조건부 예측",
    }

