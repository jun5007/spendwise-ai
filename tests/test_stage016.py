from __future__ import annotations

from io import BytesIO
from pathlib import Path
import time

import pandas as pd
import pytest

from spendwise.decision_reliability import analyze_decision_reliability, build_reliability_report
from spendwise.editing import apply_transaction_edits
from spendwise.errors import UnsupportedFormatError, ValidationError
from spendwise.multi_bank import combine_transaction_sources, file_fingerprint, source_spending_summary
from spendwise.parsers import SUPPORTED_BANKS, parse_transaction_file
from spendwise.price_insight import (
    compare_price_effects,
    observation_month_evidence,
    recommend_decision_adjustment,
)
from spendwise.preprocessing import NORMALIZED_COLUMNS, inspect_transaction_file
from spendwise.tabular_io import MAX_UPLOAD_BYTES, load_tabular_source


ROOT = Path(__file__).resolve().parents[1]


def _csv_bytes(encoding: str = "utf-8-sig", *, suffix: str = "") -> bytes:
    text = (
        "거래일자,거래시간,적요,입금액,출금액,잔액,거래구분\n"
        "2026-01-01,09:00:00,합성 급여,2000000,0,2000000,입금\n"
        "2026-01-08,12:30:00,합성 카페,0,5000,1995000,체크카드\n"
        "2026-02-12,18:10:00,합성 식당,0,15000,1980000,체크카드\n"
        "2026-03-31,20:00:00,합성 교통,0,3000,1977000,체크카드\n"
    )
    return (text + suffix).encode(encoding)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp949"])
def test_csv_encodings_are_content_detected_and_normalized(encoding):
    data = _csv_bytes(encoding)
    inspection = inspect_transaction_file(data, "synthetic.csv")
    frame = parse_transaction_file(data, "기타 은행", filename="synthetic.csv")
    assert inspection.source_format == "CSV"
    assert inspection.encoding in {encoding, "utf-8-sig", "utf-8"}
    assert list(frame.columns) == NORMALIZED_COLUMNS
    assert len(frame) == 4 and frame["거래일시"].dt.hour.tolist()[1] == 12


def test_actual_legacy_xls_fixture_is_read_with_period_metadata():
    data = (ROOT / "data" / "samples" / "sample_generic_bank.xls").read_bytes()
    inspection = inspect_transaction_file(data, "sample_generic_bank.xls")
    frame = parse_transaction_file(data, "기타 은행", filename="sample_generic_bank.xls")
    assert inspection.source_format == "XLS"
    assert inspection.observation_start == "2026-01-01"
    assert inspection.observation_end == "2026-03-31"
    assert len(frame) == 4 and frame.attrs["preprocessing_report"]["수집완전성확인"]


@pytest.mark.parametrize("bank", sorted(SUPPORTED_BANKS))
def test_requested_banks_share_the_same_verified_schema(bank):
    frame = parse_transaction_file(_csv_bytes(), bank, filename=f"{bank}.csv")
    assert list(frame.columns) == NORMALIZED_COLUMNS
    assert frame["원본은행"].eq(bank).all()


def test_empty_oversized_and_ambiguous_single_amount_files_are_rejected():
    with pytest.raises(UnsupportedFormatError, match="비어"):
        load_tabular_source(b"", "empty.csv")
    with pytest.raises(ValidationError, match="20MB"):
        load_tabular_source(b"x" * (MAX_UPLOAD_BYTES + 1), "huge.csv")
    ambiguous = "날짜,내용,금액\n2026-01-01,합성 거래,10000\n".encode("utf-8")
    with pytest.raises(UnsupportedFormatError, match="입출금 방향"):
        parse_transaction_file(ambiguous, "기타 은행", filename="ambiguous.csv")


def _source(data: bytes, bank: str, source_id: str) -> dict:
    frame = parse_transaction_file(data, bank, filename=f"{source_id}.csv")
    return {"frame": frame, "sha256": file_fingerprint(data), "source_id": source_id}


def test_two_and_three_file_integration_preserves_rows_and_only_marks_candidates():
    a = _source(_csv_bytes(suffix="\n"), "카카오뱅크", "A")
    b = _source(_csv_bytes(suffix="\n\n"), "토스뱅크", "B")
    combined = combine_transaction_sources([a, b], same_owner_confirmed=True)
    report = combined.attrs["multi_bank_report"]
    assert len(combined) == len(a["frame"]) + len(b["frame"])
    assert report["파일수"] == 2 and not report["중복후보"].empty
    assert report["정책"].startswith("동일 파일 해시만 차단")
    c = _source(_csv_bytes(suffix="\n\n\n"), "KB국민은행", "C")
    combined3 = combine_transaction_sources([a, b, c], same_owner_confirmed=True)
    assert len(combined3) == 12 and combined3["원본은행"].nunique() == 3
    assert source_spending_summary(combined3)["소비합계"].sum() == pytest.approx(69_000)


def test_integration_requires_same_owner_and_distinct_file_hashes():
    data = _csv_bytes()
    source = _source(data, "카카오뱅크", "A")
    with pytest.raises(ValidationError, match="같은 사용자"):
        combine_transaction_sources([source], same_owner_confirmed=False)
    duplicate = {**source, "source_id": "B"}
    with pytest.raises(ValidationError, match="동일한 파일"):
        combine_transaction_sources([source, duplicate], same_owner_confirmed=True)


def test_transfer_card_candidates_are_flagged_but_same_amount_normal_payments_survive():
    template = parse_transaction_file(_csv_bytes(), "기타 은행", filename="base.csv").iloc[[1]].copy()

    outgoing = template.copy()
    outgoing.loc[:, ["거래내용", "입금액", "출금액", "표준거래유형"]] = ["내 계좌 이체", 0, 50_000, "본인계좌이체"]
    incoming = template.copy()
    incoming.loc[:, ["거래내용", "입금액", "출금액", "표준거래유형"]] = ["계좌 입금", 50_000, 0, "입금"]
    transfer = combine_transaction_sources([
        {"frame": outgoing, "sha256": "1" * 64, "source_id": "OUT"},
        {"frame": incoming, "sha256": "2" * 64, "source_id": "IN"},
    ], same_owner_confirmed=True)
    assert "계좌 간 이체 후보" in transfer.attrs["multi_bank_report"]["중복후보"]["후보유형"].tolist()
    assert len(transfer) == 2

    card_a = template.copy()
    card_b = template.copy()
    card_a.loc[:, ["거래내용", "출금액"]] = ["신용카드 대금", 30_000]
    card_b.loc[:, ["거래내용", "출금액"]] = ["합성 카드결제", 30_000]
    cards = combine_transaction_sources([
        {"frame": card_a, "sha256": "3" * 64, "source_id": "BANK"},
        {"frame": card_b, "sha256": "4" * 64, "source_id": "CARD"},
    ], same_owner_confirmed=True)
    assert "카드대금·중복 반영 후보" in cards.attrs["multi_bank_report"]["중복후보"]["후보유형"].tolist()

    normal_a, normal_b = template.copy(), template.copy()
    normal_a.loc[:, ["거래내용", "출금액"]] = ["합성 서점 A", 12_000]
    normal_b.loc[:, ["거래내용", "출금액"]] = ["합성 식당 B", 12_000]
    normal = combine_transaction_sources([
        {"frame": normal_a, "sha256": "5" * 64, "source_id": "N1"},
        {"frame": normal_b, "sha256": "6" * 64, "source_id": "N2"},
    ], same_owner_confirmed=True)
    assert normal.attrs["multi_bank_report"]["중복후보"].empty and len(normal) == 2


def test_classification_review_reports_before_after_scope():
    frame = parse_transaction_file(_csv_bytes(), "기타 은행", filename="review.csv")
    edited = frame.copy()
    spend_index = edited.index[edited["소비포함여부"]][0]
    edited.loc[spend_index, "표준거래유형"] = "확인 필요"
    reviewed = apply_transaction_edits(frame, edited)
    report = reviewed.attrs["classification_review"]
    assert report["수정거래수"] == 1
    assert report["수정후소비금액"] < report["수정전소비금액"]
    assert report["소비금액변화"] == -float(frame.loc[spend_index, "출금액"])


def test_observation_evidence_never_equates_date_edges_with_complete_collection():
    frame = parse_transaction_file(_csv_bytes(), "기타 은행", filename="period.csv")
    evidence = observation_month_evidence(frame)
    assert not evidence["confirmed"] and "모든 거래" in evidence["warning"]
    frame.attrs["user_period_confirmed"] = True
    assert observation_month_evidence(frame)["confirmed"]


def _decision_frame() -> pd.DataFrame:
    rows = []
    values = [
        ("2026-01-01", "합성 식사", 20_000, "식비", "소비", True),
        ("2026-01-10", "합성 카페", 10_000, "카페", "소비", True),
        ("2026-01-20", "합성 쇼핑", 30_000, "쇼핑", "소비", True),
        ("2026-02-28", "합성 확인 거래", 15_000, "기타", "확인 필요", False),
    ]
    for index, (day, text, amount, category, kind, included) in enumerate(values, start=1):
        rows.append({
            "거래일시": pd.Timestamp(day), "거래내용": text, "입금액": 0.0, "출금액": amount,
            "잔액": 0.0, "원거래유형": "합성", "표준거래유형": kind,
            "소비카테고리": category, "소비포함여부": included, "메모": "",
            "원본은행": "합성은행", "원본행번호": index,
        })
    return pd.DataFrame(rows)


def test_price_personalization_uses_only_behaviour_effect_and_is_bounded():
    frame = _decision_frame()
    frame.loc[len(frame)] = {
        **frame.iloc[1].to_dict(), "거래일시": pd.Timestamp("2026-02-10"), "출금액": 20_000,
        "원본행번호": 5,
    }
    result = compare_price_effects(frame, ["2026-01"], ["2026-02"], {"카페": 0.0, "식비": 0.0, "쇼핑": 0.0})
    recommendation = recommend_decision_adjustment(result, "카페")
    assert 5 <= recommendation["추천감축률"] <= 60
    assert "실제 절약" in recommendation["한계"]


def test_reliability_map_is_deterministic_private_and_does_not_mutate_source():
    frame = _decision_frame()
    before = frame.copy(deep=True)
    scenarios = [
        {"name": "A · 유지"},
        {"name": "B · 카페 조정", "reductions": {"카페": 0.5}},
        {"name": "C · 복합", "reductions": {"카페": 0.5, "쇼핑": 0.3}, "extra_spend": 20_000},
    ]
    kwargs = dict(
        starting_budget=500_000, days=30, fixed_expenses=100_000, emergency_fund=50_000,
        savings_goal=100_000, scenarios=scenarios, review_rates=(0.0, 1.0),
        cpi_deltas=(-0.02, 0.02), optional_variations=(-0.1, 0.1), schedule_variations=(-0.2, 0.2),
    )
    first = analyze_decision_reliability(frame, **kwargs)
    second = analyze_decision_reliability(frame, **kwargs)
    pd.testing.assert_frame_equal(frame, before)
    pd.testing.assert_frame_equal(first["ranges"], second["ranges"])
    assert first["passport"]["가정조합수"] == 16
    assert first["thresholds"]["목표유지가능추가비용상한"].ge(0).all()
    assert first["ranges"]["최대잔액"].ge(first["ranges"]["최소잔액"]).all()
    report = build_reliability_report(first)
    assert "합성 식사" not in report and "합성 확인 거래" not in report and "Evidence Passport" in report


def test_reliability_handles_no_uncertainty_and_reports_limited_data():
    frame = _decision_frame().loc[lambda data: ~data["표준거래유형"].eq("확인 필요")].copy()
    result = analyze_decision_reliability(
        frame, 500_000, 30, 100_000, 50_000, 100_000,
        [{"name": "A"}, {"name": "B", "reductions": {"카페": 0.5}}],
        review_rates=(0.0, 1.0), cpi_deltas=(0.0,), optional_variations=(0.0,), schedule_variations=(0.0,),
    )
    assert result["detail"]["미확인포함건수"].eq(0).all()
    assert result["passport"]["데이터판정"] == "제한적 비교"
    assert "소비 거래 20건 미만" in result["passport"]["판정기준"]


def test_reliability_finds_rank_reversal_and_no_reversal_in_disclosed_range():
    frame = _decision_frame()
    scenarios = [
        {"name": "B", "reductions": {"카페": 0.5}},
        {"name": "C", "reductions": {"카페": 0.5, "쇼핑": 0.3}, "extra_spend": 5_000},
    ]
    reversal = analyze_decision_reliability(
        frame, 500_000, 30, 0, 0, 0, scenarios,
        review_rates=(0.0,), cpi_deltas=(0.0,), optional_variations=(0.0,), schedule_variations=(-0.5, 0.5),
    )
    assert reversal["rank_reversal"] and set(reversal["winner_names"]) == {"B", "C"}
    stable_scenarios = [scenarios[0], {**scenarios[1], "extra_spend": 100_000}]
    stable = analyze_decision_reliability(
        frame, 500_000, 30, 0, 0, 0, stable_scenarios,
        review_rates=(0.0,), cpi_deltas=(0.0,), optional_variations=(0.0,), schedule_variations=(-0.2, 0.2),
    )
    assert not stable["rank_reversal"] and stable["winner_names"] == ["B"]


def test_reliability_goal_states_and_essential_protection():
    frame = _decision_frame()
    scenarios = [
        {"name": "A"},
        {"name": "B", "reductions": {"카페": 0.5, "쇼핑": 0.5, "식비": 1.0}},
    ]
    common = dict(
        frame=frame, days=30, fixed_expenses=0, emergency_fund=0, savings_goal=100_000,
        scenarios=scenarios, review_rates=(0.0,), cpi_deltas=(0.0,),
        optional_variations=(0.0,), schedule_variations=(0.0,),
    )
    mixed = analyze_decision_reliability(starting_budget=125_000, **common)
    goals = mixed["detail"].set_index("시나리오")["저축목표달성"].to_dict()
    assert goals == {"A": False, "B": True}
    assert mixed["detail"].set_index("시나리오").loc["B", "필수지출유지"].startswith("보호됨")
    all_met = analyze_decision_reliability(starting_budget=1_000_000, **common)
    none_met = analyze_decision_reliability(starting_budget=0, **common)
    assert all_met["detail"]["저축목표달성"].all()
    assert not none_met["detail"]["저축목표달성"].any()


def test_duplicate_review_candidates_are_not_added_twice_in_uncertainty_grid():
    first = _source(_csv_bytes(suffix="\n"), "카카오뱅크", "A")
    second = _source(_csv_bytes(suffix="\n\n"), "토스뱅크", "B")
    combined = combine_transaction_sources([first, second], same_owner_confirmed=True)
    combined["표준거래유형"] = "확인 필요"
    combined["소비포함여부"] = False
    # Keep one non-duplicate confirmed spend so Decision Lab has a baseline.
    extra = _decision_frame().iloc[[0]].copy()
    extra["원본파일ID"] = "EXTRA"
    combined = pd.concat([combined, extra], ignore_index=True).__finalize__(combined)
    result = analyze_decision_reliability(
        combined, 500_000, 30, 0, 0, 0, [{"name": "A"}],
        review_rates=(1.0,), cpi_deltas=(0.0,), optional_variations=(0.0,), schedule_variations=(0.0,),
    )
    assert result["detail"]["미확인포함건수"].iloc[0] == 0


def test_multi_file_candidate_scan_is_bounded_for_large_synthetic_history():
    base = parse_transaction_file(_csv_bytes(), "기타 은행", filename="large.csv")
    sources = []
    for source_index in range(3):
        repeated = pd.concat([base.assign(거래일시=base["거래일시"] + pd.DateOffset(months=i)) for i in range(80)], ignore_index=True)
        repeated["원본행번호"] = range(1, len(repeated) + 1)
        sources.append({"frame": repeated, "sha256": f"{source_index + 1:064x}", "source_id": f"S{source_index}"})
    started = time.perf_counter()
    combined = combine_transaction_sources(sources, same_owner_confirmed=True)
    elapsed = time.perf_counter() - started
    assert len(combined) == 960
    assert elapsed < 5.0
