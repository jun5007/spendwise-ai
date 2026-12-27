from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from .analysis import spending_only
from .planning import daily_spending_rate


def project_multiverse(
    frame: pd.DataFrame,
    starting_balance: float,
    days: int,
    fixed_expenses: float,
    emergency_fund: float,
    scenarios: list[dict],
    *,
    start_date: date | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate independent conditional daily futures without mutating transactions."""
    start_date = start_date or date.today()
    days = max(int(days), 1)
    spend = spending_only(frame)
    daily_rate, observed_days = daily_spending_rate(frame)
    total = max(float(spend["출금액"].sum()), 1)
    category_shares = spend.groupby("소비카테고리")["출금액"].sum().div(total).to_dict() if not spend.empty else {}
    timelines, summaries = [], []
    for scenario in scenarios:
        reductions = scenario.get("reductions", {})
        weighted_reduction = sum(category_shares.get(category, 0) * min(max(float(rate), 0), 1) for category, rate in reductions.items())
        scenario_daily = daily_rate * (1 - min(weighted_reduction, 1))
        gross_saving = (daily_rate - scenario_daily) * days
        extra_spend = max(float(scenario.get("extra_spend", 0)), 0)
        balance = float(starting_balance) - max(float(fixed_expenses), 0) - extra_spend
        shortage_date = None
        for offset in range(days + 1):
            if offset > 0:
                balance -= scenario_daily
            current_date = start_date + timedelta(days=offset)
            if shortage_date is None and balance < emergency_fund:
                shortage_date = current_date
            timelines.append({"날짜": current_date, "시나리오": scenario["name"], "예상잔액": round(balance), "구분": "조건부 예측"})
        summaries.append({
            "시나리오": scenario["name"], "관측일수": observed_days, "기준일평균": round(daily_rate), "조정일평균": round(scenario_daily),
            "총절감액": round(gross_saving), "추가지출": round(extra_spend), "순효과": round(gross_saving - extra_spend),
            "다음수입일예상잔액": round(balance), "비상금미만예상일": shortage_date,
        })
    return pd.DataFrame(timelines), pd.DataFrame(summaries)
