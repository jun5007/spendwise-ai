"""Evidence-limited event budgeting for the integrated SpendWise preview.

Amounts from observed spending and future scheduled commitments NEVER become
transaction rows. All values are local, in KRW and are educational estimates.
This is an independent implementation based on the five teammates' requirements.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from math import isfinite
from statistics import median
from typing import Any

import pandas as pd

from .analysis import spending_only

CATEGORIES = (
    "식비", "카페", "교통", "쇼핑", "여가", "주거/통신", "교육", "의료", "기타"
)
# Illustrative fallback units, NOT empirical prices or official statistics.
ILLUSTRATIVE_WON = {
    "식비": 15_000, "카페": 6_000, "교통": 5_000,
    "쇼핑": 30_000, "여가": 20_000, "주거/통신": 30_000,
    "교육": 20_000, "의료": 20_000, "기타": 10_000,
}
MAX_BUDGET = 1_000_000_000


class PlannerError(ValueError):
    """Input could not safely be used as a plan."""


def won_int(value: Any, name: str) -> int:
    """Enforce finite, nonnegative whole-won amounts; reject bool and fractions."""
    if isinstance(value, bool):
        raise PlannerError(f"{name}: 숫자 금액을 입력하세요.")
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PlannerError(f"{name}: 올바른 금액을 입력하세요.") from exc
    if not isfinite(numeric) or numeric < 0 or numeric > MAX_BUDGET or not numeric.is_integer():
        raise PlannerError(f"{name}: 0~{MAX_BUDGET:,}원 사이의 정수 금액이어야 합니다.")
    return int(numeric)


def _date(value: Any, name: str = "날짜") -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise PlannerError(f"{name}: YYYY-MM-DD 날짜를 확인하세요.") from exc


def _spending(frame: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["거래일시", "출금액", "소비카테고리"])
    required = {"거래일시", "출금액", "소비카테고리", "소비포함여부"}
    if not required.issubset(frame.columns):
        raise PlannerError("정규화된 거래 데이터가 필요합니다.")
    result = spending_only(frame)
    result["거래일시"] = pd.to_datetime(result["거래일시"], errors="coerce")
    return result.loc[result["거래일시"].notna()].copy()


def estimate_event_cost(
    frame: pd.DataFrame | None,
    category: str,
    when: date,
    *,
    as_of: date | None = None,
    explicit: int | None = None,
) -> dict[str, Any]:
    """Estimate from preceding 90 days' category median, or labeled demo rate.

    Never read transactions occurring on/after as_of or on/after event date.
    A manual 0-won amount is respected as genuinely free.
    """
    when = _date(when)
    as_of = _date(as_of or date.today())
    if category not in CATEGORIES:
        raise PlannerError("지원하지 않는 소비 카테고리입니다.")
    if explicit is not None:
        amount = won_int(explicit, "직접 입력 금액")
        return {"amount": amount, "low": amount, "high": amount,
                "basis": "사용자가 직접 입력", "count": 0, "category": category}
    reference = min(when, as_of)
    since = reference - timedelta(days=90)
    spend = _spending(frame)
    spend = spend.loc[
        (spend["거래일시"] >= pd.Timestamp(since))
        & (spend["거래일시"] < pd.Timestamp(reference))
        & spend["소비카테고리"].eq(category)
    ]
    amounts = pd.to_numeric(spend["출금액"], errors="coerce").dropna()
    if len(amounts) >= 3:
        estimate = int(round(float(median(amounts))))
        return {"amount": estimate, "low": int(round(float(amounts.quantile(.25)))),
                "high": int(round(float(amounts.quantile(.75)))),
                "basis": "직전 90일 같은 카테고리 소비 중앙값", "count": len(amounts), "category": category}
    amount = ILLUSTRATIVE_WON[category]
    return {"amount": amount, "low": int(round(amount*.7)), "high": int(round(amount*1.3)),
            "basis": "기록 부족 · 예시 단가(실제 가격 아님)", "count": len(amounts), "category": category}


def allocate_exact(total: int, weights: list[int]) -> list[int]:
    """Distribute whole won without creating or losing money."""
    total = won_int(total, "배분 금액")
    if any(not isinstance(w, int) or isinstance(w, bool) or w < 0 for w in weights):
        raise PlannerError("배분 가중치는 0 이상의 정수여야 합니다.")
    s = sum(weights)
    if not s or not weights or not total:
        return [0] * len(weights)
    budget = min(total, s)
    q = [divmod(budget * w, s) for w in weights]
    amounts = [base for base, _ in q]
    remainder = budget - sum(amounts)
    for idx in sorted(range(len(weights)), key=lambda i: (-q[i][1], i))[:remainder]:
        amounts[idx] += 1
    return amounts


def build_month_plan(
    frame: pd.DataFrame | None,
    schedules: list[dict] | None,
    *,
    month: str,
    as_of: date,
    monthly_budget: int,
    available_balance: int | None = None,
    required_spending: int = 0,
    reserve: int = 0,
) -> dict[str, Any]:
    """Build a prospective calendar without double counting future events.

    Already observed spending is deducted from the monthly budget; future
    scheduled amounts are deducted only from the remaining planning capacity.
    Required spending and reserve are USER-SUPPLIED inputs. Available balance
    is also USER-SUPPLIED, never inferred from imported account balances.
    """
    try:
        year, m = map(int, month.split("-"))
        if month != f"{year:04d}-{m:02d}" or not 2000 <= year <= 2100:
            raise ValueError
        days = calendar.monthrange(year, m)[1]
    except (ValueError, AttributeError) as exc:
        raise PlannerError("연월을 YYYY-MM 형식으로 입력하세요.") from exc
    first, last = date(year, m, 1), date(year, m, days)
    as_of = _date(as_of)
    budget = won_int(monthly_budget, "월 예산")
    balance = won_int(available_balance, "가용 잔액") if available_balance is not None else None
    required = won_int(required_spending, "남은 필수 지출")
    safety = won_int(reserve, "예비비")
    spend = _spending(frame)
    observed = spend.loc[
        (spend["거래일시"] >= pd.Timestamp(first))
        & (spend["거래일시"] < pd.Timestamp(min(as_of + timedelta(days=1), last + timedelta(days=1))))
    ]
    # Spending data may have missing dates or partial coverage; this is an observed subtotal only.
    already_spent = int(round(float(observed["출금액"].sum())))
    month_remaining = max(0, budget - already_spent)
    available = min(month_remaining, balance) if balance is not None else month_remaining
    after_protected = max(0, available - required - safety)
    start = max(first, as_of)
    future: list[dict] = []
    for item in schedules or []:
        when = _date(item.get("날짜"))
        if first <= when <= last and when >= start:
            amount = won_int(item.get("예상지출", 0), "일정 예상 지출")
            future.append({**item, "날짜": when.isoformat(), "예상지출": amount})
    future.sort(key=lambda item: (item["날짜"], str(item.get("일정명", ""))))
    expected = sum(item["예상지출"] for item in future)
    event_allowance = allocate_exact(after_protected, [item["예상지출"] for item in future])
    for item, allocated in zip(future, event_allowance):
        item["배정예산"] = allocated
        item["부족액"] = max(0, item["예상지출"] - allocated)
    allocated_sum = sum(event_allowance)
    daily_pool = max(0, after_protected - allocated_sum)
    day_count = max(0, (last - start).days + 1)
    per_day, remainder = divmod(daily_pool, day_count) if day_count else (0, 0)
    day_schedule: dict[str, list[dict]] = {}
    for item in future:
        day_schedule.setdefault(item["날짜"], []).append(item)
    rows = []
    for i in range(day_count):
        when = start + timedelta(days=i)
        events = day_schedule.get(when.isoformat(), [])
        base = per_day + (1 if i < remainder else 0)
        rows.append({
            "날짜": when.isoformat(),
            "일정건수": len(events),
            "일정예상지출": sum(item["예상지출"] for item in events),
            "일정배정예산": sum(item["배정예산"] for item in events),
            "기본권장한도": base,
            "일별총권장한도": base + sum(item["배정예산"] for item in events),
        })
    return {
        "month": month, "as_of": as_of.isoformat(), "monthly_budget": budget,
        "observed_spent": already_spent, "budget_remaining": month_remaining,
        "available_balance": balance, "planning_cap": available,
        "required": required, "reserve": safety,
        "after_protected": after_protected, "future_expected": expected,
        "future_allocated": allocated_sum, "unfunded_events": max(0, expected - allocated_sum),
        "protected_shortfall": max(0, required + safety - available),
        "free_daily_pool": daily_pool, "days_remaining": day_count,
        "events": future, "days": rows,
        "limited_coverage": True,
    }


def build_local_advice(plan: dict, frame: pd.DataFrame | None = None) -> list[str]:
    """Non-LLM, transparent calculation-based guidance from aggregates only."""
    notes = []
    if plan["protected_shortfall"]:
        notes.append(f"가용 예산보다 필수지출·예비비가 {plan['protected_shortfall']:,}원 많습니다. 필수 항목을 먼저 다시 확인하세요.")
    if plan["unfunded_events"]:
        notes.append(f"남은 일정의 예상 지출 중 {plan['unfunded_events']:,}원은 현재 입력한 예산으로 배정되지 않았습니다. 일정별 비용을 직접 조정해 보세요.")
    if not plan["events"]:
        notes.append("이번 달 남은 일정이 등록되지 않았습니다. 달력에 일정을 추가하면 예산 배분에 반영됩니다.")
    if plan["days_remaining"]:
        base = plan["free_daily_pool"] // plan["days_remaining"]
        notes.append(f"미래 일정을 따로 확보한 뒤 일별 기본 권장 한도는 약 {base:,}원입니다. 실제 소비 가능액을 보장하는 값은 아닙니다.")
    if frame is None or frame.empty:
        notes.append("실제 거래내역이 없어 일정 금액은 사용자가 직접 입력하거나 예시 단가로 추정합니다.")
    else:
        notes.append("관측된 소비만 월 예산에서 차감합니다. 누락 계좌·현금·미수집 기간은 계산에 포함되지 않습니다.")
    return notes


def markdown_plan_report(plan: dict) -> str:
    """Aggregate-only export; never include event titles or raw transactions."""
    labels = (
        ("월 예산", "monthly_budget"), ("관측된 해당 월 소비", "observed_spent"),
        ("가용 계획 금액", "planning_cap"), ("남은 필수 지출", "required"),
        ("예비비", "reserve"), ("미래 일정 예상액", "future_expected"),
        ("미래 일정 배정액", "future_allocated"), ("배정되지 않은 일정 금액", "unfunded_events"),
        ("일별 자유 예산 합계", "free_daily_pool"),
    )
    lines = [f"# SpendWise AI {plan['month']} 일정 예산 요약", "", "로컬 계산 기반 참고용 보고서 · 원거래명/일정명 미포함", ""]
    lines += [f"- {label}: {plan[key]:,}원" for label, key in labels]
    lines += ["", f"- 미래 일정 건수: {len(plan['events'])}건", f"- 남은 계획 일수: {plan['days_remaining']}일", ""]
    lines += ["예상금액은 실제 결제 결과가 아니며 계획을 거래내역으로 기록하지 않았습니다.", "금융 조언이나 지출 보장이 아닙니다."]
    return "\n".join(lines) + "\n"
