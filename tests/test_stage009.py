from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from spendwise.decision_lab import compare_decisions


COLUMNS = [
    "거래일시", "거래내용", "입금액", "출금액", "잔액", "원거래유형",
    "표준거래유형", "소비카테고리", "소비포함여부", "메모", "원본은행", "원본행번호",
]


def _row(
    day: int,
    *,
    amount: float = 1_000,
    category: str = "카페",
    transaction_type: str = "소비",
    included: bool = True,
    deposit: float = 0,
    description: str = "합성 경계 거래",
) -> dict:
    return {
        "거래일시": pd.Timestamp("2026-10-01") + pd.Timedelta(days=day),
        "거래내용": description,
        "입금액": float(deposit),
        "출금액": float(amount),
        "잔액": 1_000_000.0,
        "원거래유형": transaction_type,
        "표준거래유형": transaction_type,
        "소비카테고리": category,
        "소비포함여부": included,
        "메모": "",
        "원본은행": "가상은행",
        "원본행번호": day + 1,
    }


def _run(frame: pd.DataFrame, scenarios: list[dict] | None = None) -> dict:
    return compare_decisions(
        frame, 1_000_000, 30, 100_000, 100_000, 200_000,
        scenarios or [{"name": "A"}, {"name": "B", "reductions": {"카페": 0.5}}],
    )


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame(columns=COLUMNS),
        pd.DataFrame([_row(0, amount=0, transaction_type="입금", included=False, deposit=500_000)]),
        pd.DataFrame([_row(0, amount=100_000, transaction_type="저축", included=False)]),
        pd.DataFrame([_row(0, amount=100_000, transaction_type="본인계좌이체", included=False)]),
        pd.DataFrame([_row(0, amount=0, transaction_type="소비", included=True)]),
    ],
)
def test_decision_lab_rejects_empty_income_transfer_and_zero_spending(frame):
    with pytest.raises(ValueError, match="거래가 없습니다|소비로 확인된 거래가 없어"):
        _run(frame)


def test_tiny_short_history_is_explicitly_limited():
    result = _run(pd.DataFrame([_row(0), _row(1)]))
    evidence = result["evidence"]
    assert evidence["데이터판정"] == "제한적 비교"
    assert "관측 28일 미만" in evidence["판정기준"]
    assert "소비 거래 20건 미만" in evidence["판정기준"]


def test_refund_and_unconfirmed_cancel_are_not_counted_as_spending():
    rows = [_row(day) for day in range(30)]
    rows.extend([
        _row(10, amount=0, transaction_type="환불", included=False, deposit=5_000, description="합성 환불"),
        _row(11, amount=2_000, transaction_type="확인 필요", included=False, description="합성 취소 확인 필요"),
    ])
    result = _run(pd.DataFrame(rows))
    assert result["evidence"]["관측소비기준선"] == 30_000
    assert result["evidence"]["확인필요거래수"] == 1
    assert result["evidence"]["확인필요출금액"] == 2_000


def test_multiple_category_reductions_and_extra_cost_are_applied_once_and_reproducibly():
    rows = []
    for day in range(30):
        rows.extend([_row(day, category="카페"), _row(day, category="쇼핑")])
    frame = pd.DataFrame(rows)
    scenarios = [
        {"name": "A"},
        {"name": "B", "reductions": {"카페": 0.5, "쇼핑": 0.5}, "extra_spend": 10_000},
    ]
    first = _run(frame, scenarios)
    second = _run(frame, scenarios)
    pd.testing.assert_frame_equal(first["summary"], second["summary"])
    summary = first["summary"].set_index("시나리오")
    assert summary.loc["A", "예상시뮬레이션지출"] == 60_000
    assert summary.loc["B", "예상시뮬레이션지출"] == 40_000
    assert summary.loc["B", "관측기준선차이"] == -20_000


def test_essential_candidate_is_protected_from_savings_calculation():
    frame = pd.DataFrame([_row(day, amount=4_000, category="식비") for day in range(30)])
    result = _run(frame, [{"name": "A"}, {"name": "B", "reductions": {"식비": 1.0}}])
    summary = result["summary"].set_index("시나리오")
    assert summary.loc["A", "예상시뮬레이션지출"] == summary.loc["B", "예상시뮬레이션지출"] == 120_000
    assert summary.loc["B", "필수지출유지"] == "보호됨 · 감축 계산 제외"
    assert result["scenarios"][1]["applied_reductions"] == {}


def test_high_value_transaction_remains_numeric_and_deterministic():
    rows = [_row(day) for day in range(30)]
    rows.append(_row(15, amount=10_000_000, category="쇼핑"))
    result = _run(pd.DataFrame(rows), [{"name": "A"}])
    assert result["evidence"]["관측소비기준선"] == 10_030_000
    assert result["summary"].iloc[0]["예상시뮬레이션지출"] == 10_030_000


def test_standalone_terra_game_can_start_and_reset_without_stale_state():
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")
    app = AppTest.from_file(app_path, default_timeout=20).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_4").click().run()
    app.button(key="team_start_game").click().run()
    assert app.session_state["team_terra_state"] is not None
    app.button(key="team_reset_game").click().run()
    assert "team_terra_state" not in app.session_state
    assert any(button.key == "team_start_game" for button in app.button)

