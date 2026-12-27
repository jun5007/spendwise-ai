from __future__ import annotations

from datetime import date, datetime, timedelta
import pandas as pd

from .analysis import spending_only


def daily_spending_rate(frame: pd.DataFrame, window_days: int = 28) -> tuple[float, int]:
    spend = spending_only(frame)
    if spend.empty:
        return 0.0, 0
    end = pd.Timestamp(spend["거래일시"].max()).to_pydatetime()
    window_days = int(window_days)
    start = end - timedelta(days=window_days - 1)
    recent = spend[spend["거래일시"] >= start]
    observed = max(min((end - recent["거래일시"].min()).days + 1, window_days), 1)
    return float(recent["출금액"].sum()) / observed, observed


def survival_forecast(frame: pd.DataFrame, available_budget: float, next_income_date: date, fixed_expenses: float, emergency_fund: float, adjustment_rate: float = 0.0, today: date | None = None) -> dict[str, float | int | str]:
    today = today or date.today()
    days = max((next_income_date - today).days, 0)
    rate, observed = daily_spending_rate(frame)
    adjusted_rate = rate * (1 - min(max(adjustment_rate, 0), 0.9))
    usable = available_budget - fixed_expenses - emergency_fund
    projected_variable = adjusted_rate * days
    remaining = usable - projected_variable
    depletion_days = int(usable // adjusted_rate) if usable > 0 and adjusted_rate > 0 else (0 if usable <= 0 else 9999)
    recommended = max(usable / days, 0) if days else max(usable, 0)
    risk = "높음" if remaining < 0 else ("주의" if remaining < max(emergency_fund * 0.2, adjusted_rate * 2) else "낮음")
    return {
        "남은일수": days, "관측일수": observed, "관측일평균소비": round(rate), "조정일평균소비": round(adjusted_rate),
        "가용변동예산": round(usable), "예상변동지출": round(projected_variable), "예상여유금액": round(remaining),
        "예상부족금액": round(max(-remaining, 0)), "권장하루한도": round(recommended), "소진예상일수": depletion_days,
        "위험수준": risk, "계산식": "(사용 가능 생활비 - 예정 고정지출 - 비상금) - 최근 28일 일평균 소비 × 남은 일수",
        "구분": "조건부 예측",
    }


def compare_purchase_options(base: dict, purchase_price: float, discretionary_cut: float = 0.0) -> pd.DataFrame:
    base_remaining = float(base["예상여유금액"])
    options = [
        ("구매 보류", 0.0, 0.0),
        ("지금 구매", purchase_price, 0.0),
        ("다음 수입 이후 구매", 0.0, purchase_price),
        ("선택지출 감축 후 구매", purchase_price, min(max(discretionary_cut, 0), purchase_price)),
    ]
    rows = []
    for name, now_cost, later_cost in options:
        saved = min(max(discretionary_cut, 0), now_cost) if "감축" in name else 0.0
        remaining = base_remaining - now_cost + saved
        rows.append({"선택": name, "다음 수입 전 추가지출": round(now_cost), "선택지출 감축": round(saved), "예상여유금액": round(remaining), "다음 수입 후 예정지출": round(later_cost), "부족여부": remaining < 0})
    return pd.DataFrame(rows)


def compare_scenarios(frame: pd.DataFrame, monthly_income: float, current_balance: float, scenarios: list[dict]) -> pd.DataFrame:
    from .simulator import simulate
    rows = []
    for item in scenarios:
        result = simulate(frame, monthly_income, current_balance, item.get("reductions", {}), item.get("extra_spend", 0), item.get("goal", 0))
        rows.append({"시나리오": item["name"], **result})
    return pd.DataFrame(rows)


def recommend_adjustments(frame: pd.DataFrame, shortage: float, protected_categories: set[str] | None = None) -> pd.DataFrame:
    protected = protected_categories or set()
    spend = spending_only(frame)
    if shortage <= 0 or spend.empty:
        return pd.DataFrame(columns=["대안", "예상절감액", "부족액충족", "근거"])
    totals = spend.groupby("소비카테고리")["출금액"].sum().sort_values(ascending=False)
    candidates = [(category, float(amount)) for category, amount in totals.items() if category not in protected]
    rows = []
    for category, amount in candidates[:4]:
        saving = min(amount * 0.2, shortage)
        rows.append({"대안": f"{category} 20% 조정", "예상절감액": round(saving), "부족액충족": saving >= shortage, "근거": f"관측 기간 {category} 지출 {amount:,.0f}원 기준"})
    if candidates:
        combined = sum(amount * 0.1 for _, amount in candidates[:3])
        rows.append({"대안": "상위 선택지출을 각각 10% 조정", "예상절감액": round(combined), "부족액충족": combined >= shortage, "근거": "한 항목에 부담을 집중하지 않는 대안"})
    return pd.DataFrame(rows).sort_values(["부족액충족", "예상절감액"], ascending=[False, False])

