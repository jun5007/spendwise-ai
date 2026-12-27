from __future__ import annotations

import json
from datetime import date
from io import BytesIO
from urllib.error import URLError

import pandas as pd
import pytest

from spendwise.price_insight import (
    DEFAULT_CPI_MAPPINGS,
    PriceInsightError,
    annual_rates_for_categories,
    build_price_insight_report,
    compare_price_effects,
    complete_observed_months,
    fetch_ecos_series,
    ratio_from_monthly_index,
    suggested_periods,
)
from spendwise.schedule_budget import ScheduleBudgetError, add_schedule, public_schedule_table, remove_schedule, schedule_total


def _row(date: str, amount: float, category: str = "카페", *, included: bool = True, tx_type: str = "소비") -> dict:
    return {
        "거래일시": pd.Timestamp(date),
        "거래내용": "합성 거래",
        "입금액": 0.0,
        "출금액": float(amount),
        "잔액": 0.0,
        "원거래유형": "체크카드",
        "표준거래유형": tx_type,
        "소비카테고리": category,
        "소비포함여부": included,
        "메모": "",
        "원본은행": "가상은행",
        "원본행번호": 1,
    }


def _frame(rows: list[dict]) -> pd.DataFrame:
    # Observation sentinels make January and February complete without adding spend.
    sentinels = [
        _row("2026-01-01", 0, included=False, tx_type="입금"),
        _row("2026-02-28", 0, included=False, tx_type="입금"),
    ]
    return pd.DataFrame(sentinels + rows)


def _run(rows: list[dict], rates: dict[str, float] | None = None) -> dict:
    return compare_price_effects(_frame(rows), ["2026-01"], ["2026-02"], rates or {"카페": 0.0})


def test_complete_months_exclude_partial_edges_and_suggest_nonoverlap():
    frame = pd.DataFrame([_row("2025-12-03", 1), _row("2026-04-30", 1)])
    assert complete_observed_months(frame) == [pd.Period("2026-01"), pd.Period("2026-02"), pd.Period("2026-03"), pd.Period("2026-04")]
    base, compare, note = suggested_periods(frame)
    assert not set(base) & set(compare) and "계절" in note


def test_suggests_same_months_last_year_when_available():
    frame = pd.DataFrame([_row("2025-01-01", 1), _row("2026-03-31", 1)])
    base, compare, note = suggested_periods(frame)
    assert base == [month - 12 for month in compare] and "전년 동일" in note


def test_price_effect_only():
    result = _run([_row("2026-01-10", 10_000), _row("2026-02-10", 11_000)], {"카페": 120.0})
    row = result["detail"].iloc[0]
    expected_ratio = 2.2 ** (1 / 12)
    assert row["물가기준효과"] == pytest.approx(10_000 * (expected_ratio - 1))
    assert row["물가기준효과"] + row["결제빈도효과"] + row["건당지출변화효과"] == pytest.approx(1_000)


def test_frequency_effect_only():
    rows = [_row("2026-01-05", 5_000), _row("2026-02-05", 5_000), _row("2026-02-15", 5_000)]
    row = _run(rows)["detail"].iloc[0]
    assert row["결제빈도효과"] == 5_000 and row["건당지출변화효과"] == 0


def test_per_payment_amount_effect_only():
    row = _run([_row("2026-01-05", 5_000), _row("2026-02-05", 8_000)])["detail"].iloc[0]
    assert row["결제빈도효과"] == 0 and row["건당지출변화효과"] == 3_000


def test_three_effects_sum_reproducibly_without_mutating_input():
    frame = _frame([
        _row("2026-01-04", 4_000), _row("2026-01-12", 6_000),
        _row("2026-02-03", 7_000), _row("2026-02-11", 8_000), _row("2026-02-21", 9_000),
    ])
    before = frame.copy(deep=True)
    one = compare_price_effects(frame, ["2026-01"], ["2026-02"], {"카페": 12.0})
    two = compare_price_effects(frame, ["2026-01"], ["2026-02"], {"카페": 12.0})
    pd.testing.assert_frame_equal(frame, before)
    pd.testing.assert_frame_equal(one["detail"], two["detail"])
    assert abs(one["totals"]["분해오차"]) < 1e-6


def test_decrease_new_stopped_and_fixed_fee_edges():
    rows = [
        _row("2026-01-03", 10_000, "카페"),
        _row("2026-02-03", 6_000, "카페"),
        _row("2026-01-04", 8_000, "쇼핑"),
        _row("2026-02-05", 12_000, "여가"),
        _row("2026-01-06", 50_000, "주거/통신"),
        _row("2026-02-06", 55_000, "주거/통신"),
    ]
    result = compare_price_effects(_frame(rows), ["2026-01"], ["2026-02"], {c: 0 for c in ("카페", "쇼핑", "여가", "주거/통신")})
    detail = result["detail"].set_index("소비카테고리")
    assert detail.loc["카페", "월평균증감"] == -4_000
    assert detail.loc["쇼핑", "경계처리"] == "소비 중단"
    assert detail.loc["여가", "경계처리"] == "신규 소비"
    assert detail.loc["주거/통신", "결제빈도효과"] == 0
    assert abs(result["totals"]["분해오차"]) < 1e-6


def test_financial_movements_refunds_and_nonpositive_values_are_excluded():
    rows = [
        _row("2026-01-05", 10_000), _row("2026-02-05", 10_000),
        _row("2026-01-10", 90_000, included=False, tx_type="저축"),
        _row("2026-01-11", 80_000, included=False, tx_type="본인계좌이체"),
        _row("2026-01-12", 70_000, included=False, tx_type="간편결제충전"),
        _row("2026-01-13", 60_000, included=False, tx_type="확인 필요"),
        _row("2026-02-10", -10_000, included=True, tx_type="환불"),
        _row("2026-02-11", 0, included=True),
    ]
    result = _run(rows)
    assert result["totals"]["이전월평균"] == 10_000
    assert result["totals"]["비교월평균"] == 10_000


@pytest.mark.parametrize(
    "frame,base,compare,match",
    [
        (pd.DataFrame(), ["2026-01"], ["2026-02"], "거래"),
        (_frame([]), ["2026-01"], ["2026-02"], "소비"),
        (_frame([_row("2026-01-10", 1), _row("2026-02-10", 1)]), ["2026-01"], ["2026-01"], "겹칠"),
        (pd.DataFrame([_row("2026-01-05", 1), _row("2026-02-20", 1)]), ["2026-01"], ["2026-02"], "부분"),
    ],
)
def test_invalid_or_insufficient_periods(frame, base, compare, match):
    with pytest.raises(PriceInsightError, match=match):
        compare_price_effects(frame, base, compare)


@pytest.mark.parametrize("rate", [-100, -120, 1001])
def test_invalid_annual_rate_is_rejected(rate):
    with pytest.raises(PriceInsightError, match="물가율"):
        annual_rates_for_categories(["카페"], {"카페": rate})


def test_mapping_preserves_categories_and_marks_fallbacks():
    rates, table = annual_rates_for_categories(["식비", "카페", "새분류"], {"카페": 4.5})
    assert rates["카페"] == 4.5 and set(table["소비카테고리"]) == {"식비", "카페", "새분류"}
    assert table.set_index("소비카테고리").loc["새분류", "매핑상태"] == "모호"
    assert DEFAULT_CPI_MAPPINGS["식비"].confidence == "대체 매핑"


def test_report_is_aggregate_only_and_reproducible():
    result = _run([_row("2026-01-05", 5_000), _row("2026-02-05", 6_000)])
    report = build_price_insight_report(result)
    assert "price-insight-1.0" in report and "분해 검산 오차" in report
    assert "합성 거래" not in report and "거래내용" not in report
    assert report == build_price_insight_report(result)


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def test_mock_ecos_success_and_ratio_without_key_exposure():
    called = []

    def opener(url, timeout):
        called.append(url)
        return _Response({"StatisticSearch": {"row": [
            {"TIME": "202601", "DATA_VALUE": "100"},
            {"TIME": "202602", "DATA_VALUE": "105"},
        ]}})

    series = fetch_ecos_series("secret-test-key", "0", "2026-01", "2026-02", opener=opener)
    assert ratio_from_monthly_index(series, ["2026-01"], ["2026-02"]) == 1.05
    assert called and "secret-test-key" in called[0]


def test_ecos_auth_missing_month_and_network_errors_hide_key():
    with pytest.raises(PriceInsightError, match="인증키"):
        fetch_ecos_series("", "0", "2026-01", "2026-02", opener=lambda *_args, **_kwargs: None)
    with pytest.raises(PriceInsightError, match="AUTH") as auth:
        fetch_ecos_series("secret", "0", "2026-01", "2026-02", opener=lambda *_args, **_kwargs: _Response({"RESULT": {"CODE": "AUTH", "MESSAGE": "bad secret"}}))
    assert "secret" not in str(auth.value)
    with pytest.raises(PriceInsightError, match="누락"):
        fetch_ecos_series("secret", "0", "2026-01", "2026-02", opener=lambda *_args, **_kwargs: _Response({"StatisticSearch": {"row": [{"TIME": "202601", "DATA_VALUE": "100"}]}}))

    def offline(*_args, **_kwargs):
        raise URLError("secret")

    with pytest.raises(PriceInsightError, match="네트워크") as network:
        fetch_ecos_series("secret", "0", "2026-01", "2026-02", opener=offline)
    assert "secret" not in str(network.value)


def test_ratio_rejects_missing_or_nonpositive_index():
    series = pd.Series({pd.Period("2026-01"): 100.0})
    with pytest.raises(PriceInsightError, match="필요한 월"):
        ratio_from_monthly_index(series, ["2026-01"], ["2026-02"])
    bad = pd.Series({pd.Period("2026-01"): 100.0, pd.Period("2026-02"): 0.0})
    with pytest.raises(PriceInsightError, match="0보다"):
        ratio_from_monthly_index(bad, ["2026-01"], ["2026-02"])


def test_schedule_budget_is_session_only_deduplicated_and_removable():
    original = []
    items = add_schedule(original, date(2026, 12, 5), "학과 회식", 30_000)
    items = add_schedule(items, date(2026, 12, 7), "교재 구매", 25_000)
    assert original == [] and schedule_total(items) == 55_000
    assert set(public_schedule_table(items)[0]) == {"날짜", "일정명", "예상지출"}
    with pytest.raises(ScheduleBudgetError, match="이미"):
        add_schedule(items, date(2026, 12, 5), "학과 회식", 1)
    assert schedule_total(remove_schedule(items, items[0]["id"])) == 25_000


@pytest.mark.parametrize("title,amount", [("", 1), ("x", -1), ("x", 100_000_001)])
def test_schedule_budget_rejects_invalid_inputs(title, amount):
    with pytest.raises(ScheduleBudgetError):
        add_schedule([], date(2026, 12, 1), title, amount)


def test_price_insight_ui_and_decision_lab_link_render():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_2").click().run()
    assert not app.exception
    assert any("물가와 소비 변화" in item.value for item in app.title)
    assert any(metric.label == "이전 월평균" for metric in app.metric)
    assert any(button.label == "Price Insight 보고서" for button in app.download_button)
    link = [button for button in app.button if button.label == "이 카테고리로 Decision Lab 열기"]
    assert len(link) == 1
    link[0].click().run()
    assert app.session_state["nav_page"] == "4. 머니 멀티버스"
    assert app.session_state["price_insight_category"]


def test_windows_installer_has_conda_override_retry_and_crlf():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    raw = (root / "설치.bat").read_bytes()
    text = raw.decode("utf-8")
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    for token in ("SPENDWISE_PYTHON", "CONDA_PREFIX", "conda env list --json", "WinError 32", "--no-cache-dir"):
        assert token in text
    import tomllib
    with (root / "pyproject.toml").open("rb") as f:
        assert tomllib.load(f)["project"]["version"]
