from pathlib import Path

import pandas as pd
import pytest

from spendwise.analysis import detect_anomalies, detect_recurring, summaries
from spendwise.crypto import decrypt_excel_in_memory
from spendwise.editing import apply_transaction_edits
from spendwise.errors import DecryptionError, UnsupportedFormatError, ValidationError
from spendwise.feedback import build_ai_aggregate, rule_based_feedback
from spendwise.parsers import parse_bank_excel
from spendwise.preprocessing import NORMALIZED_COLUMNS, estimate_header_row, inspect_workbook, normalize_workbook, suggest_column_mapping
from spendwise.localization import add_chart_amount, chart_amount_unit, format_korean_date, format_won
from spendwise.privacy import detect_sensitive, mask_text
from spendwise.sample_data import create_sample_files, encrypt_sample_bytes
from spendwise.simulator import simulate, visit_reduction_savings
from spendwise.planning import compare_purchase_options, compare_scenarios, survival_forecast
from datetime import date, timedelta
from openpyxl import Workbook


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    return create_sample_files(tmp_path_factory.mktemp("samples"))


@pytest.mark.parametrize("bank,index", [("카카오뱅크",0),("토스뱅크",1)])
def test_parsers_normalize_two_banks(samples, bank, index):
    frame=parse_bank_excel(samples[index].read_bytes(),bank)
    assert len(frame)>=120
    assert list(frame.columns)==NORMALIZED_COLUMNS
    assert frame["소비포함여부"].dtype==bool
    assert frame["원본은행"].eq(bank).all() and frame["원본행번호"].min() >= 1


def test_transfer_and_savings_not_consumption(samples):
    frame=parse_bank_excel(samples[0].read_bytes(),"카카오뱅크")
    rows=frame[frame["거래내용"].str.contains("적금")]
    assert not rows["소비포함여부"].any()
    refunds = frame[frame["거래내용"].str.contains("환불")]
    assert not refunds.empty and refunds["표준거래유형"].eq("환불").all() and not refunds["소비포함여부"].any()


def test_analysis_simulation_and_feedback(samples):
    frame=parse_bank_excel(samples[0].read_bytes(),"카카오뱅크")
    assert summaries(frame)["total"]>0
    assert not detect_recurring(frame).empty
    assert isinstance(detect_anomalies(frame),pd.DataFrame)
    result=simulate(frame,1_000_000,0,{"카페":0.2},50_000,300_000)
    assert result["예상월지출"]>=0
    assert "실제 분석 근거" in rule_based_feedback(frame,result)


def test_privacy_masking():
    source = "김철수에게 송금 010-1234-5678 test@example.com 123-456-789"
    masked=mask_text(source)
    assert "010-1234-5678" not in masked and "test@example.com" not in masked and "김철수" not in masked
    assert set(detect_sensitive(source)) == {"전화번호", "이메일", "계좌정보"}


def test_invalid_file_has_safe_error():
    with pytest.raises(DecryptionError):
        decrypt_excel_in_memory(b"not an excel file","")


def test_encrypted_synthetic_file_and_wrong_password(samples):
    encrypted = encrypt_sample_bytes(samples[0].read_bytes(), "synthetic-only-password")
    frame = parse_bank_excel(encrypted, "카카오뱅크", "synthetic-only-password")
    assert len(frame) >= 120
    with pytest.raises(DecryptionError):
        parse_bank_excel(encrypted, "카카오뱅크", "wrong-password")
    with pytest.raises(DecryptionError):
        parse_bank_excel(encrypted, "카카오뱅크", "")


def test_survival_and_multi_scenario_calculations(samples):
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    forecast = survival_forecast(frame, 500_000, date.today() + timedelta(days=14), 100_000, 100_000)
    assert forecast["남은일수"] == 14
    assert forecast["예상부족금액"] == max(-forecast["예상여유금액"], 0)
    options = compare_purchase_options(forecast, 70_000, 30_000)
    assert set(options["선택"]) == {"구매 보류", "지금 구매", "다음 수입 이후 구매", "선택지출 감축 후 구매"}
    original = frame.copy(deep=True)
    compared = compare_scenarios(frame, 1_000_000, 0, [{"name": "기준"}, {"name": "복합", "reductions": {"카페": .2}, "extra_spend": 30_000}])
    assert len(compared) == 2
    pd.testing.assert_frame_equal(frame, original)


def test_feedback_changes_with_goal(samples):
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    saving = rule_based_feedback(frame, goal="저축 우선")
    travel = rule_based_feedback(frame, goal="여행 경비 마련")
    assert saving != travel and "여행 목표자금" in travel


def test_user_edit_changes_all_downstream_results(samples):
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    original_total = summaries(frame)["total"]
    edited = frame.copy()
    target_index = edited.index[edited["소비포함여부"]][0]
    target_amount = float(edited.loc[target_index, "출금액"])
    edited.loc[target_index, "표준거래유형"] = "이체"
    updated = apply_transaction_edits(frame, edited)
    assert updated.loc[target_index, "소비포함여부"] == False
    assert summaries(updated)["total"] == original_total - target_amount
    assert rule_based_feedback(updated) != rule_based_feedback(frame)
    assert frame.loc[target_index, "표준거래유형"] == "소비"


def test_survival_boundaries_and_known_daily_allowance(samples):
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    known = survival_forecast(frame, 180_000, date(2026, 12, 10), 30_000, 30_000, today=date(2026, 11, 28))
    assert known["남은일수"] == 12 and known["가용변동예산"] == 120_000 and known["권장하루한도"] == 10_000
    negative = survival_forecast(frame, 10_000, date(2026, 11, 30), 20_000, 5_000, today=date(2026, 11, 28))
    assert negative["가용변동예산"] == -15_000 and negative["권장하루한도"] == 0 and negative["위험수준"] == "높음"
    same_day = survival_forecast(frame, 100_000, date(2026, 11, 28), 0, 0, today=date(2026, 11, 28))
    assert same_day["남은일수"] == 0 and same_day["권장하루한도"] == 100_000


def test_exact_visit_savings_and_combined_scenario(samples):
    assert visit_reduction_savings(4, 2, 4_000, 4) == 32_000
    assert visit_reduction_savings(2, 4, 4_000, 4) == 0
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    original = frame.copy(deep=True)
    result = compare_scenarios(frame, 1_000_000, 30_000, [{"name": "복합", "reductions": {"카페": .5}, "extra_spend": 40_000, "goal": 300_000}])
    assert result.loc[0, "예상월지출"] >= 40_000 and result.loc[0, "구분"] == "조건부 예측"
    pd.testing.assert_frame_equal(frame, original)


def test_ai_payload_contains_only_aggregates(samples):
    frame = parse_bank_excel(samples[0].read_bytes(), "카카오뱅크")
    payload = build_ai_aggregate(frame, goal="생활비 유지", protected=["교통"])
    serialized = str(payload)
    assert "거래내용" not in serialized and "스타벅스" not in serialized
    assert payload["사용자목표"] == "생활비 유지" and payload["보호카테고리"] == ["교통"]


def test_empty_transaction_sheet_is_rejected(tmp_path):
    path = tmp_path / "empty.xlsx"
    workbook = Workbook(); sheet = workbook.active
    sheet.append(["거래일시", "거래내용", "입금액", "출금액"])
    workbook.save(path)
    with pytest.raises(ValidationError):
        parse_bank_excel(path.read_bytes(), "카카오뱅크")


def test_isolation_forest_reacts_to_synthetic_high_amount_reproducibly():
    dates = pd.date_range("2026-10-01", periods=21, freq="D")
    frame = pd.DataFrame({
        "거래일시": dates,
        "거래내용": ["가상 일반 소비"] * 20 + ["가상 고액 소비"],
        "입금액": [0.0] * 21,
        "출금액": [5_000.0] * 20 + [200_000.0],
        "표준거래유형": ["소비"] * 21,
        "소비카테고리": ["기타"] * 21,
        "소비포함여부": [True] * 21,
    })
    first = detect_anomalies(frame)
    second = detect_anomalies(frame)
    assert "가상 고액 소비" in first["거래내용"].tolist()
    assert first.index.tolist() == second.index.tolist()
    assert all("낭비" not in reason for reason in first["이상근거"])


def test_anomaly_detection_requires_minimum_sample_size():
    tiny = pd.DataFrame({
        "거래일시": pd.date_range("2026-11-01", periods=7, freq="D"),
        "거래내용": ["가상 소비"] * 7,
        "입금액": [0.0] * 7,
        "출금액": [1_000.0] * 7,
        "표준거래유형": ["소비"] * 7,
        "소비카테고리": ["기타"] * 7,
        "소비포함여부": [True] * 7,
    })
    assert detect_anomalies(tiny).empty


def test_manual_column_mapping(tmp_path):
    path = tmp_path / "custom.xlsx"
    workbook = Workbook(); sheet = workbook.active
    sheet.append(["가상 사용자 정의 형식"])
    sheet.append(["날짜와시간", "가맹점표시", "들어온돈", "나간돈"])
    sheet.append(["2026-11-01 12:00", "가상 식당", 0, 12000])
    workbook.save(path)
    mapping = {"거래일시": "날짜와시간", "거래내용": "가맹점표시", "입금액": "들어온돈", "출금액": "나간돈"}
    frame = parse_bank_excel(path.read_bytes(), "카카오뱅크", mapping=mapping)
    assert len(frame) == 1 and frame.iloc[0]["출금액"] == 12000


def test_korean_localization_and_chart_units():
    assert format_won(1_584_500) == "1,584,500원"
    assert format_won(-12_000, include_unit=False) == "-12,000"
    assert format_korean_date("2026-12-12") == "2026년 12월 12일"
    assert chart_amount_unit(999_999) == (1.0, "원")
    assert chart_amount_unit(1_000_000) == (10_000.0, "만원")
    chart, unit = add_chart_amount(pd.DataFrame({"출금액": [1_585_000]}))
    assert unit == "만원" and chart.loc[0, "차트금액"] == 158.5 and chart.loc[0, "정확한금액"] == "1,585,000원"


def test_header_estimation_and_fuzzy_column_detection():
    preview = pd.DataFrame([["거래내역 안내", None, None, None], [None, None, None, None], ["거래 일자", "거래 내용", "입금 금액", "출금 금액"]])
    row, _ = estimate_header_row(preview)
    assert row == 2
    mapping, confidence = suggest_column_mapping(["거래 일자", "거래 내용", "입금 금액", "출금 금액", "거래후잔액"])
    assert mapping["거래일시"] == "거래 일자" and mapping["거래내용"] == "거래 내용"
    assert mapping["잔액"] == "거래후잔액" and confidence["거래일시"] >= 0.6


def test_workbook_inspection_preview_and_full_schema(tmp_path):
    path = tmp_path / "generic.xlsx"
    workbook = Workbook(); cover = workbook.active; cover.title = "안내"
    cover.append(["안내 문서"])
    sheet = workbook.create_sheet("거래내역")
    sheet.append(["가상 은행 거래내역"])
    sheet.append([])
    sheet.append(["거래 일자", "거래 내용", "입금 금액", "출금 금액", "거래후잔액", "비고"])
    sheet.append(["2026-12-12 09:30", "가상 카페", 0, "4,500원", "100,000원", "테스트 메모"])
    workbook.save(path)
    inspection = inspect_workbook(path.read_bytes())
    assert inspection.sheet_name == "거래내역" and inspection.header_row == 2
    frame = normalize_workbook(path.read_bytes(), "기타 은행", sheet_name=inspection.sheet_name, header_row=inspection.header_row, mapping=inspection.suggested_mapping)
    assert list(frame.columns) == NORMALIZED_COLUMNS
    assert frame.iloc[0]["출금액"] == 4500 and frame.iloc[0]["잔액"] == 100000
    assert frame.iloc[0]["원본행번호"] == 4 and frame.iloc[0]["원본은행"] == "기타 은행"


def test_single_signed_amount_column_is_normalized(tmp_path):
    path = tmp_path / "single-amount.xlsx"
    workbook = Workbook(); sheet = workbook.active
    sheet.append(["일시", "적요", "금액"])
    sheet.append(["2026-11-01", "가상 입금", 50_000])
    sheet.append(["2026-11-02", "가상 식당", -12_000])
    workbook.save(path)
    inspection = inspect_workbook(path.read_bytes())
    mapping = inspection.suggested_mapping
    mapping.update({"거래일시": "일시", "거래내용": "적요", "금액": "금액", "입금액": None, "출금액": None})
    frame = normalize_workbook(path.read_bytes(), "기타 은행", sheet_name=inspection.sheet_name, header_row=inspection.header_row, mapping=mapping)
    assert frame["입금액"].tolist() == [50_000, 0]
    assert frame["출금액"].tolist() == [0, 12_000]


def test_missing_required_column_has_actionable_korean_message(tmp_path):
    path = tmp_path / "missing-amount.xlsx"
    workbook = Workbook(); sheet = workbook.active
    sheet.append(["거래일시", "거래내용", "알수없는값"])
    sheet.append(["2026-11-01", "가상 거래", 1000])
    workbook.save(path)
    inspection = inspect_workbook(path.read_bytes())
    with pytest.raises(UnsupportedFormatError, match="아래 열 매핑에서 직접 선택"):
        normalize_workbook(path.read_bytes(), "기타 은행", sheet_name=inspection.sheet_name, header_row=inspection.header_row, mapping=inspection.suggested_mapping)

