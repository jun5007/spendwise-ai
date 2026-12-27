"""End-to-end calculation invariants for five-team integration preview."""
from datetime import date
from math import inf

import pandas as pd
import pytest

from spendwise.integrated_planner import (
    PlannerError, allocate_exact, build_local_advice, build_month_plan,
    estimate_event_cost, markdown_plan_report, won_int,
)
from spendwise.schedule_budget import ScheduleBudgetError, add_schedule, update_schedule


def transactions():
    return pd.DataFrame([
        {"거래일시": pd.Timestamp("2026-11-04"), "소비카테고리": "카페", "출금액": 4000, "소비포함여부": True, "거래내용": "민감한 상호명"},
        {"거래일시": pd.Timestamp("2026-11-05"), "소비카테고리": "카페", "출금액": 6000, "소비포함여부": True, "거래내용": "개인 메모"},
        {"거래일시": pd.Timestamp("2026-11-06"), "소비카테고리": "카페", "출금액": 8000, "소비포함여부": True, "거래내용": "거래 원문"},
        {"거래일시": pd.Timestamp("2026-11-07"), "소비카테고리": "카페", "출금액": 1_000_000, "소비포함여부": False, "거래내용": "이체 제외"},
        {"거래일시": pd.Timestamp("2026-11-08"), "소비카테고리": "카페", "출금액": 9000, "소비포함여부": True, "거래내용": "환불 전"},
        {"거래일시": pd.Timestamp("2026-12-01"), "소비카테고리": "식비", "출금액": 20_000, "소비포함여부": True, "거래내용": "비밀원문"},
        {"거래일시": pd.Timestamp("2026-12-03"), "소비카테고리": "식비", "출금액": 500_000, "소비포함여부": True, "거래내용": "미래 기록"},
    ])


def test_history_median_excludes_transfers_future_and_original_names():
    res = estimate_event_cost(transactions(), "카페", date(2026, 12, 5), as_of=date(2026, 12, 2))
    assert res["amount"] == 7000  # median of 4k, 6k, 8k, 9k; no 1M transfer
    assert res["count"] == 4
    assert "거래내용" not in str(res) and "민감한 상호명" not in str(res)


def test_fallback_explicit_zero_and_future_leakage():
    assert estimate_event_cost(None, "여가", date(2026, 12, 15), as_of=date(2026, 12, 2))["basis"].startswith("기록 부족")
    assert estimate_event_cost(transactions(), "식비", date(2026, 12, 3), as_of=date(2026, 12, 2))["amount"] == 15_000
    assert estimate_event_cost(None, "여가", date(2026, 12, 15), explicit=0)["amount"] == 0
    with pytest.raises(PlannerError):
        estimate_event_cost(None, "알 수 없음", date(2026, 12, 15))


def test_exact_allocation_and_no_double_counting():
    entries = add_schedule([], date(2026, 12, 10), "합성 일정 A", 80_000)
    entries = add_schedule(entries, date(2026, 12, 11), "합성 일정 B", 40_000)
    result = build_month_plan(transactions(), entries, month="2026-12", as_of=date(2026, 12, 2), monthly_budget=150_000, required_spending=30_000, reserve=20_000)
    # Observed 20k, the future 500k (Dec 3) is not observed as of Dec 2.
    assert result["observed_spent"] == 20_000
    assert result["planning_cap"] == 130_000
    assert result["after_protected"] == 80_000
    assert result["future_expected"] == 120_000
    assert result["future_allocated"] == 80_000
    assert result["unfunded_events"] == 40_000
    assert sum(e["배정예산"] for e in result["events"]) == 80_000
    assert sum(r["일별총권장한도"] for r in result["days"]) == 80_000
    assert result["free_daily_pool"] == 0
    assert result["events"][0]["배정예산"] > result["events"][1]["배정예산"]


def test_balance_and_protected_spending_win_over_plan():
    entry = add_schedule([], date(2026, 12, 10), "합성 여행", 100_000)
    result = build_month_plan(None, entry, month="2026-12", as_of=date(2026, 12, 2), monthly_budget=300_000, available_balance=60_000, required_spending=70_000, reserve=5_000)
    assert result["planning_cap"] == 60_000
    assert result["protected_shortfall"] == 15_000
    assert result["future_allocated"] == 0
    assert result["future_expected"] == 100_000
    assert all(x["일별총권장한도"] == 0 for x in result["days"])


def test_other_month_schedules_not_reserved_and_free_day_budget():
    entry = add_schedule([], date(2027, 1, 2), "합성 일정", 50_000)
    res = build_month_plan(None, entry, month="2026-12", as_of=date(2026, 12, 1), monthly_budget=310_000, reserve=0)
    assert res["future_expected"] == 0 and len(res["days"]) == 31
    assert sum(x["일별총권장한도"] for x in res["days"]) == 310_000


def test_manual_update_preserves_id_and_does_not_create_transactions():
    original = add_schedule([], date(2026, 12, 10), "합성 모임", 15_000)
    updated = update_schedule(original, original[0]["id"], date(2026, 12, 12), "합성 모임", 20_000, category="식비")
    assert updated[0]["id"] == original[0]["id"]
    assert updated[0]["예상지출"] == 20_000 and updated[0]["날짜"] == "2026-12-12"
    assert original[0]["예상지출"] == 15_000
    with pytest.raises(ScheduleBudgetError):
        update_schedule(original, "unknown", date(2026, 12, 12), "없음", 20_000)


def test_report_and_coach_do_not_leak_names_or_transactions():
    entries = add_schedule([], date(2026, 12, 10), "개인 비밀 일정", 150_000)
    plan = build_month_plan(transactions(), entries, month="2026-12", as_of=date(2026, 12, 2), monthly_budget=120_000)
    report = markdown_plan_report(plan)
    advice = " ".join(build_local_advice(plan, transactions()))
    for secret in ("개인 비밀 일정", "민감한 상호명", "비밀원문", "거래 원문"):
        assert secret not in report and secret not in advice
    assert "배정되지 않은 일정 금액" in report


@pytest.mark.parametrize("value", [inf, -1, 1.1, True, None, "no"])
def test_money_safety(value):
    with pytest.raises(PlannerError):
        won_int(value, "테스트")


def test_allocations_preserve_whole_won_and_validate():
    assert allocate_exact(7, [4, 3, 3]) == [3, 2, 2]
    assert allocate_exact(50, [3, 0]) == [3, 0]
    with pytest.raises(PlannerError):
        allocate_exact(100, [-1, 2])


def test_not_confusing_real_observation_with_simulation():
    entries = add_schedule([], date(2026, 12, 10), "합성 모임", 50_000)
    frame = transactions()
    before = frame.copy(deep=True)
    build_month_plan(frame, entries, month="2026-12", as_of=date(2026, 12, 2), monthly_budget=200_000)
    pd.testing.assert_frame_equal(frame, before)
