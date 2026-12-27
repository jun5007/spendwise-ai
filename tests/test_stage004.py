from datetime import date
import json

import pandas as pd
import pytest

from spendwise.analysis import detect_recurring
from spendwise.choice_game import EVENTS, apply_choice, game_result, start_game
from spendwise.local_llm import REQUIRED_FIELDS, evaluation_cases, validate_structured_feedback
from spendwise.multiverse import project_multiverse
from spendwise.parsers import parse_bank_excel
from spendwise.sample_data import create_sample_files
from spendwise.simulator import simulate
from spendwise.value_lab import analyze_values, transaction_key, upsert_value_record


@pytest.fixture(scope="module")
def frame(tmp_path_factory):
    path = create_sample_files(tmp_path_factory.mktemp("stage004"))[0]
    return parse_bank_excel(path.read_bytes(), "카카오뱅크")


def test_simulation_separates_gross_extra_and_net_savings(frame):
    result = simulate(frame, 1_000_000, 0, {"카페": 0.4, "식비": 0.2}, extra_spend=40_000)
    assert result["순절감액"] == result["총절감액"] - result["추가지출"]
    assert result["예상월지출"] == max(result["기준월지출"] - result["순절감액"], 0)
    assert result["월절감액"] == result["순절감액"]


def test_multiverse_independent_daily_balances_and_shortage(frame):
    original = frame.copy(deep=True)
    scenarios = [{"name": "기준"}, {"name": "카페감축", "reductions": {"카페": 0.5}}, {"name": "충격", "extra_spend": 300_000}]
    timeline, summary = project_multiverse(frame, 500_000, 30, 100_000, 100_000, scenarios, start_date=date(2026, 12, 1))
    assert len(timeline) == 31 * 3 and len(summary) == 3
    assert summary.set_index("시나리오").loc["카페감축", "다음수입일예상잔액"] > summary.set_index("시나리오").loc["기준", "다음수입일예상잔액"]
    assert summary.set_index("시나리오").loc["충격", "추가지출"] == 300_000
    assert timeline.groupby("시나리오").size().eq(31).all()
    pd.testing.assert_frame_equal(frame, original)


def test_multiverse_fixed_expense_is_charged_once(frame):
    timeline, summary = project_multiverse(frame, 500_000, 5, 120_000, 0, [{"name": "기준"}], start_date=date(2026, 12, 1))
    first = timeline.iloc[0]["예상잔액"]
    assert first == 380_000
    assert summary.iloc[0]["다음수입일예상잔액"] == timeline.iloc[-1]["예상잔액"]


def test_value_lab_records_updates_and_protects_memo(frame):
    selected = frame[frame["소비포함여부"]].iloc[:2]
    first, second = selected.iloc[0], selected.iloc[1]
    records = upsert_value_record(None, transaction_key(first), 5, "경험", "있음", True, "아주 개인적인 메모")
    records = upsert_value_record(records, transaction_key(second), 2, "편의", "없음", False, "외부 전송 금지")
    records = upsert_value_record(records, transaction_key(first), 4, "경험", "있음", True, "수정")
    assert len(records) == 2 and records.loc[records["거래키"] == transaction_key(first), "만족도"].item() == 4
    result = analyze_values(frame, records)
    assert result["응답수"] == 2 and result["판단보류"] is True
    assert "개인메모" not in str(result["메모제외집계"]) and "수정" not in str(result["메모제외집계"])


def test_value_lab_purpose_analysis_after_five_answers(frame):
    records = None
    for index, (_, row) in enumerate(frame[frame["소비포함여부"]].head(5).iterrows()):
        records = upsert_value_record(records, transaction_key(row), index % 5 + 1, "경험" if index < 3 else "필수생활", "미정", index == 0)
    result = analyze_values(frame, records)
    assert result["응답수"] == 5 and result["판단보류"] is False and set(result["목적별"]["소비목적"]) == {"경험", "필수생활"}


def test_choice_game_state_is_separate_and_restartable():
    state = start_game(500_000, 30, 120_000, 100_000)
    assert state["잔액"] == 380_000 and state["이벤트번호"] == 0
    next_state = apply_choice(state, list(EVENTS[0]["choices"])[0])
    assert next_state["잔액"] < state["잔액"] and state["이벤트번호"] == 0
    while not next_state["완료"]:
        event = EVENTS[next_state["이벤트번호"]]
        next_state = apply_choice(next_state, list(event["choices"])[0])
    assert len(next_state["기록"]) == len(EVENTS)
    assert "게임규칙" in game_result(next_state)
    assert start_game(500_000, 30, 120_000, 100_000)["기록"] == []


def test_structured_llm_response_validation_and_amount_guard():
    valid = {field: "검증된 설명" for field in REQUIRED_FIELDS}
    valid["예상 효과"] = "Python 계산 결과 32,000원 절감 예상"
    assert validate_structured_feedback(json.dumps(valid, ensure_ascii=False), {32_000})["예상 효과"].startswith("Python")
    invalid = dict(valid); invalid["예상 효과"] = "근거 없이 99,999원 절감"
    with pytest.raises(ValueError, match="없는 금액"):
        validate_structured_feedback(json.dumps(invalid, ensure_ascii=False), {32_000})
    with pytest.raises(ValueError, match="JSON"):
        validate_structured_feedback("자유 형식 답변", {32_000})


def test_twenty_korean_llm_evaluation_cases_are_separated():
    cases = evaluation_cases()
    assert len(cases) == 20 and len({case["id"] for case in cases}) == 20
    assert all("금액 일치" in case["자동검증"] and "한국어 자연스러움" in case["사람평가"] for case in cases)


def test_recurring_has_prediction_and_can_be_excluded(frame):
    recurring = detect_recurring(frame)
    assert {"반복횟수", "평균금액", "평균결제간격일", "다음예상결제일", "월간반복지출추정", "구독확인"}.issubset(recurring.columns)
    excluded = {recurring.iloc[0]["거래내용"]}
    filtered = detect_recurring(frame, excluded)
    assert excluded.isdisjoint(set(filtered["거래내용"]))


def test_preprocessing_report_is_attached(frame):
    report = frame.attrs["preprocessing_report"]
    assert report["원본행수"] >= report["분석행수"]
    assert report["분석행수"] == len(frame) and report["출금합계"] == frame["출금액"].sum()


def test_llm_evaluation_preparation_uses_twenty_synthetic_cases_without_model_calls():
    from scripts.evaluate_local_llm import run

    results = run(False, "qwen3:4b")
    assert len(results) == 20
    assert all(row["규칙기반생성"] and not row["모델실행"] for row in results)
    assert all(row["응답초"] is None and row["오류"] is None for row in results)
