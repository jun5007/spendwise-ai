from __future__ import annotations

import pandas as pd

from spendwise.choice_game import apply_choice, start_game
from spendwise.decision_lab import compare_decisions
from spendwise.reporting import build_decision_lab_report


def _decision_frame() -> pd.DataFrame:
    rows = []
    for day in range(30):
        for category, amount in (("카페", 6_000.0), ("식비", 4_000.0)):
            rows.append({
                "거래일시": pd.Timestamp("2026-10-01") + pd.Timedelta(days=day),
                "거래내용": f"합성 개인 거래 {day} {category}",
                "입금액": 0.0,
                "출금액": amount,
                "잔액": 1_000_000.0,
                "원거래유형": "체크카드",
                "표준거래유형": "소비",
                "소비카테고리": category,
                "소비포함여부": True,
                "메모": "",
                "원본은행": "가상은행",
                "원본행번호": len(rows) + 1,
            })
    return pd.DataFrame(rows)


def test_decision_lab_compares_same_baseline_without_mutating_transactions():
    frame = _decision_frame()
    before = frame.copy(deep=True)
    result = compare_decisions(
        frame,
        starting_budget=1_000_000,
        days=30,
        fixed_expenses=100_000,
        emergency_fund=100_000,
        savings_goal=200_000,
        scenarios=[
            {"name": "A · 유지"},
            {"name": "B · 카페 절반", "reductions": {"카페": 0.5}, "satisfaction_delta": -2},
            {"name": "C · 복합", "reductions": {"카페": 0.5, "식비": 0.5}, "extra_spend": 20_000, "satisfaction_delta": -4},
        ],
    )
    pd.testing.assert_frame_equal(frame, before)
    summary = result["summary"].set_index("시나리오")
    assert result["evidence"]["관측소비기준선"] == 300_000
    assert summary.loc["A · 유지", "예상시뮬레이션지출"] == 300_000
    assert summary.loc["B · 카페 절반", "예상시뮬레이션지출"] == 210_000
    assert summary.loc["C · 복합", "예상시뮬레이션지출"] == 230_000
    assert summary.loc["B · 카페 절반", "필수지출유지"] == "유지 가정"
    assert summary.loc["C · 복합", "필수지출유지"] == "보호됨 · 감축 계산 제외"
    assert result["scenarios"][2]["applied_reductions"] == {"카페": 0.5}
    assert result["evidence"]["데이터판정"] == "기본 비교 가능"


def test_decision_report_is_reproducible_and_excludes_row_level_private_text():
    frame = _decision_frame()
    result = compare_decisions(frame, 1_000_000, 30, 100_000, 100_000, 200_000, [{"name": "A"}, {"name": "B", "reductions": {"카페": 0.25}}])
    report = build_decision_lab_report(result)
    assert "decision-lab-1.0" in report
    assert "감축액 =" in report
    assert "합성 개인 거래" not in report
    assert "거래내용" not in report and "원본행번호" not in report
    assert "실제 미래 지출" in report


def test_choice_receipt_explains_selected_cost_satisfaction_and_alternatives():
    state = start_game(500_000, 30, 100_000, 100_000)
    updated = apply_choice(state, "저렴한 장소를 제안한다")
    receipt = updated["최근결과"]
    assert receipt["선택"] == "저렴한 장소를 제안한다"
    assert receipt["지출금액"] == 12_000
    assert receipt["만족도변화"] == 6
    assert receipt["가장비싼선택대비"] == 13_000
    assert len(receipt["대안"]) == 3
    assert "실제 절약액" in receipt["주의"]
