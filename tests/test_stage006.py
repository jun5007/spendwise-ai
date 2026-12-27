from __future__ import annotations

import pandas as pd
import pytest

from spendwise.analysis import data_quality_report, summaries
from spendwise.categorizer import classify_type
from spendwise.choice_game import apply_choice, game_events
from spendwise.choice_game import start_game_with_mode
from spendwise.choice_game_analysis import analyze_game_choices
from spendwise.choice_game_feedback import summarize_game_choices
from spendwise.personalized_challenge import (
    build_personalized_plan,
    personalized_challenge_result,
    start_personalized_challenge,
)
from spendwise.reporting import build_category_csv, build_markdown_report


@pytest.mark.parametrize(
    "description,deposit,withdrawal,original_type,expected",
    [
        ("카카오페이 충전", 0, 50_000, "계좌이체", ("간편결제충전", False)),
        ("네이버파이낸셜", 0, 20_000, "계좌이체", ("확인 필요", False)),
        ("네이버페이 결제", 0, 20_000, "체크카드 승인", ("소비", True)),
        ("내 계좌로 이동", 0, 100_000, "이체", ("본인계좌이체", False)),
        ("홍길동", 0, 30_000, "계좌이체", ("확인 필요", False)),
        ("친구에게 송금", 0, 15_000, "이체", ("타인송금", False)),
        ("토스증권 투자", 0, 100_000, "이체", ("투자원금", False)),
        ("토스증권 매매수수료", 0, 1_500, "출금", ("소비", True)),
        ("쇼핑 결제 취소", 12_000, 0, "입금", ("환불", False)),
        ("쇼핑 결제 취소", 0, 12_000, "출금", ("확인 필요", False)),
    ],
)
def test_conservative_transaction_classification(description, deposit, withdrawal, original_type, expected):
    assert classify_type(description, deposit, withdrawal, original_type) == expected


def _quality_frame(days: int = 45) -> pd.DataFrame:
    categories = ["식비", "카페", "쇼핑", "교통", "의료"]
    rows = []
    for index in range(days):
        category = categories[index % len(categories)]
        rows.append({
            "거래일시": pd.Timestamp("2026-09-01") + pd.Timedelta(days=index),
            "거래내용": f"합성 {category} {index}",
            "입금액": 0.0,
            "출금액": float(5_000 + (index % 5) * 1_000),
            "잔액": 500_000.0,
            "원거래유형": "체크카드",
            "표준거래유형": "소비",
            "소비카테고리": category,
            "소비포함여부": True,
            "메모": "",
            "원본은행": "가상은행",
            "원본행번호": index + 1,
        })
    rows.extend([
        {**rows[0], "거래일시": pd.Timestamp("2026-10-20"), "거래내용": "홍길동", "출금액": 30_000.0, "표준거래유형": "확인 필요", "소비카테고리": "기타", "소비포함여부": False, "원본행번호": 100},
        {**rows[0], "거래일시": pd.Timestamp("2026-10-21"), "거래내용": "합성 결제 환불", "입금액": 12_000.0, "출금액": 0.0, "표준거래유형": "환불", "소비카테고리": "기타", "소비포함여부": False, "원본행번호": 101},
        {**rows[0], "거래일시": pd.Timestamp("2026-10-22"), "거래내용": "합성 페이 충전", "출금액": 50_000.0, "표준거래유형": "간편결제충전", "소비카테고리": "기타", "소비포함여부": False, "원본행번호": 102},
    ])
    return pd.DataFrame(rows)


def test_data_quality_separates_refund_review_and_spending():
    frame = _quality_frame()
    quality = data_quality_report(frame)
    assert quality["데이터상태"] == "기본 분석 가능"
    assert quality["소비거래수"] == 45
    assert quality["확인필요거래수"] == 1
    assert quality["환불입금액"] == 12_000
    assert summaries(frame)["total"] == sum(5_000 + (index % 5) * 1_000 for index in range(45))


def test_daily_weekly_monthly_totals_share_the_same_spending_scope():
    frame = _quality_frame()
    summary = summaries(frame)
    assert summary["monthly"]["출금액"].sum() == summary["total"]
    assert summary["weekly"]["출금액"].sum() == summary["total"]
    assert summary["weekday"]["출금액"].sum() == summary["total"]


def test_short_observation_is_not_presented_as_reliable_personalization():
    frame = _quality_frame(7).iloc[:7].copy()
    quality = data_quality_report(frame)
    plan = build_personalized_plan(frame)
    assert quality["데이터상태"] == "부족"
    assert "확정" in plan["주의"]


def test_personalized_challenge_uses_aggregates_and_preserves_essential_spending():
    frame = _quality_frame()
    plan = build_personalized_plan(frame)
    assert len(plan["이벤트"]) == 5
    assert "홍길동" not in str(plan)
    essential_events = [event for event in plan["이벤트"] if event.get("essential")]
    assert essential_events
    assert all(change < 0 for event in essential_events for change, _ in event["choices"].values())

    state = start_personalized_challenge(plan, 500_000, 100_000, 100_000)
    while not state["완료"]:
        event = game_events(state)[state["이벤트번호"]]
        state = apply_choice(state, list(event["choices"])[1])
    result = personalized_challenge_result(state)
    assert len(result["카테고리결과"]) == len(plan["이벤트"])
    assert result["이벤트관측기준"] > 0
    assert "실제 절약액" in result["주의"]


def test_full_twenty_four_event_challenge_completes_with_analysis_and_feedback():
    state = start_game_with_mode(1_000_000, 30, 150_000, 200_000, mode="full")
    while not state["완료"]:
        event = game_events(state)[state["이벤트번호"]]
        state = apply_choice(state, list(event["choices"])[1])
    assert len(state["기록"]) == 24
    analysis = analyze_game_choices(state)
    feedback = summarize_game_choices(state)
    assert analysis["진행"] == analysis["전체이벤트"] == 24
    assert feedback["진행"] == feedback["전체이벤트"] == 24


def test_report_exports_only_aggregates_and_no_transaction_description():
    frame = _quality_frame()
    report = build_markdown_report(frame)
    csv_text = build_category_csv(frame).decode("utf-8-sig")
    assert "홍길동" not in report
    assert "합성 식비 0" not in report
    assert "거래내용" not in report and "원본행번호" not in report
    assert "소비카테고리,거래수,지출합계,소비비중" in csv_text
    assert "홍길동" not in csv_text
