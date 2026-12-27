from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd
import plotly.express as px
import streamlit as st

from spendwise.analysis import data_quality_report, detect_anomalies, detect_recurring, diagnose, summaries
from spendwise.editing import apply_transaction_edits
from spendwise.errors import SpendWiseError
from spendwise.feedback import ollama_feedback, rule_based_feedback
from spendwise.localization import add_chart_amount, format_korean_date, format_won
from spendwise.multiverse import project_multiverse
from spendwise.multi_bank import combine_transaction_sources, file_fingerprint, source_spending_summary
from spendwise.parsers import SUPPORTED_BANKS, parse_bank_excel, parse_transaction_file
from spendwise.planning import compare_purchase_options, compare_scenarios, recommend_adjustments, survival_forecast
from spendwise.preprocessing import NORMALIZED_COLUMNS, OPTIONAL_FIELDS, REQUIRED_FIELDS, inspect_transaction_file, inspect_workbook, normalize_workbook
from spendwise.privacy import safe_preview
from spendwise.sample_data import create_sample_files
from spendwise.simulator import visit_reduction_savings
from spendwise.value_lab import analyze_values, transaction_key, upsert_value_record
from spendwise.choice_game import EVENTS, apply_choice, game_events, game_result, start_game, start_game_with_mode
from spendwise.choice_game_analysis import analyze_game_choices
from spendwise.decision_lab import compare_decisions
from spendwise.decision_reliability import analyze_decision_reliability, build_reliability_report
from spendwise.choice_game_feedback import summarize_game_choices
from spendwise.personalized_challenge import (
    build_personalized_plan,
    personalized_challenge_result,
    start_personalized_challenge,
)
from spendwise.price_insight import (
    OFFLINE_SOURCE,
    PriceInsightError,
    annual_rates_for_categories,
    build_price_insight_report,
    compare_price_effects,
    complete_observed_months,
    fetch_ecos_series,
    observation_month_evidence,
    recommend_decision_adjustment,
    ratio_from_monthly_index,
    suggested_periods,
)
from spendwise.reporting import build_category_csv, build_decision_lab_report, build_markdown_report
from spendwise.schedule_budget import ScheduleBudgetError, add_schedule, public_schedule_table, remove_schedule, schedule_total
from spendwise.ui import BASE_CSS, FLOW_STEPS, HOME_FEATURES, NAV_GROUPS
from spendwise.planner_ui import render_integrated_planner
from spendwise.team_hub import render_team_hub, render_choice_game
from spendwise.integrated_planner import build_local_advice, build_month_plan
from spendwise.optional_ai import api_configuration, coaching_payload, request_external_coach, ExternalAIError
from spendwise.unified_pages import (
    render_analysis_budget_page, render_price_change_page,
    render_planner_page, render_coaching_report_page,
)


PAGES = [
    "1. 데이터 불러오기 및 설정",
    "2. 소비 분석 및 예산 관리",
    "3. 물가와 소비 변화",
    "4. 머니 멀티버스",
    "5. 소비 선택 게임",
    "6. 일정 및 예산 플래너",
    "7. AI 코칭 및 종합 보고서",
]
INTERNAL_PREPROCESS = "__internal_preprocess__"
CATEGORIES = ["식비", "카페", "교통", "쇼핑", "여가", "주거/통신", "교육", "의료", "금융수수료", "기타"]
TYPES = ["소비", "저축", "투자원금", "본인계좌이체", "간편결제충전", "타인송금", "현금인출", "이체", "입금", "환불", "확인 필요"]

st.set_page_config(page_title="SpendWise AI", page_icon="💳", layout="wide")
st.markdown(BASE_CSS, unsafe_allow_html=True)

for key, default in {
    "transactions": None,
    "simulation": None,
    "survival": None,
    "source_label": None,
    "source_kind": None,
    "pending_inspection": None,
    "pending_frame": None,
    "pending_files": [],
    "value_records": None,
    "game_state": None,
    "recurring_excluded": set(),
    "multiverse_summary": None,
    "decision_lab_result": None,
    "price_insight_result": None,
    "price_insight_category": None,
    "price_insight_rate": 30,
    "price_ecos_rates": {},
    "schedule_budget_items": [],
    "lab_c_extra": 0,
    "lab_b_rate": 30,
    "decision_reliability_result": None,
    "decision_reliability_signature": None,
    "classification_review_summary": None,
    "mv_coffee": 40,
    "integrated_month": date.today().strftime("%Y-%m"),
    "integrated_monthly_budget": 750_000,
    "integrated_required": 0,
    "integrated_reserve": 50_000,
    "integrated_use_balance": False,
    "integrated_balance": 750_000,
    "unified_mcheck_result": None,
    "team_game_ai_result": None,
    "team_game_ai_signature": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default
if st.session_state.get("next_page"):
    st.session_state["nav_page"] = st.session_state.pop("next_page")


def reset_session() -> None:
    for session_key in list(st.session_state.keys()):
        del st.session_state[session_key]
    st.session_state["reset_notice"] = True


def reset_scenario_inputs() -> None:
    keys = ("scenario_name", "purchase_price", "discretionary_cut", "visits_before", "visits_after", "average_price", "scenario_weeks", "coffee_rate", "food_rate", "dinner_extra", "transport_extra")
    for scenario_key in keys:
        st.session_state.pop(scenario_key, None)
    st.session_state["simulation"] = None


def invalidate_analysis_state() -> None:
    for state_key in (
        "simulation", "survival", "multiverse_summary", "decision_lab_result",
        "decision_reliability_result", "decision_reliability_signature", "price_insight_result", "game_state", "classification_review_summary", "team_terra_state",
        "unified_mcheck_result", "unified_openai_result", "unified_openai_signature", "unified_ollama_result",
        "team_game_ai_result", "team_game_ai_signature",
    ):
        st.session_state[state_key] = None


def clear_planner_on_new_source() -> None:
    """Never mix planned events or budget inputs from two uploaded datasets."""
    st.session_state["schedule_budget_items"] = []
    st.session_state["lab_c_extra"] = 0
    st.session_state.pop("team_terra_state", None)
    st.session_state.pop("team_town_screen", None)
    st.session_state.pop("team_external_ai_result", None)
    st.session_state.pop("team_game_ai_result", None)
    st.session_state.pop("team_game_ai_signature", None)
    for state_key in list(st.session_state.keys()):
        if str(state_key).startswith("integrated_event_") or str(state_key).startswith("integrated_edit_"):
            st.session_state.pop(state_key, None)


def clear_upload_secrets() -> None:
    for state_key in list(st.session_state.keys()):
        if state_key == "upload_password" or str(state_key).startswith("upload_password_"):
            st.session_state.pop(state_key, None)


def render_multi_bank_quality(frame: pd.DataFrame) -> None:
    multi_report = frame.attrs.get("multi_bank_report", {})
    if multi_report:
        with st.expander("다중 은행 통합 품질", expanded=True):
            m1, m2, m3 = st.columns(3)
            m1.metric("통합 파일", f"{multi_report['파일수']:,}개")
            m2.metric("은행", f"{multi_report['은행수']:,}곳")
            duplicate_candidates = multi_report.get("중복후보")
            m3.metric("중복 검토 후보", f"{len(duplicate_candidates):,}쌍" if isinstance(duplicate_candidates, pd.DataFrame) else "0쌍")
            st.dataframe(source_spending_summary(frame), hide_index=True, width="stretch")
            if isinstance(duplicate_candidates, pd.DataFrame) and not duplicate_candidates.empty:
                st.warning("후보 거래는 자동 삭제하지 않았습니다. 같은 날짜·금액의 정상 거래를 보존하며 파일 ID·원본 행 번호와 근거만 표시합니다.")
                st.dataframe(duplicate_candidates, hide_index=True, width="stretch")
            overlaps = multi_report.get("기간겹침")
            if isinstance(overlaps, pd.DataFrame) and not overlaps.empty:
                st.caption("파일별 조회 기간이 겹칩니다. 겹침 자체는 중복 거래의 증거가 아닙니다.")
                st.dataframe(overlaps, hide_index=True, width="stretch")


def source_summary(frame: pd.DataFrame | None) -> None:
    if frame is None or frame.empty:
        st.info("현재 세션에 분석할 거래내역이 없습니다. 1단계에서 가상 데이터 또는 실제 파일을 불러오세요.")
        return
    start, end = frame["거래일시"].min(), frame["거래일시"].max()
    kind = st.session_state.get("source_kind") or "세션 데이터"
    a, b, c, d = st.columns(4)
    display_kind = "다중 파일" if kind == "다중 파일 업로드" else kind
    a.metric("데이터 종류", display_kind)
    banks = sorted({str(value).strip() for value in frame["원본은행"].dropna().unique() if str(value).strip()})
    bank_label = f"{len(banks)}개 은행 통합" if len(banks) > 1 else (banks[0] if banks else "미확인")
    b.metric("은행", bank_label)
    c.metric("거래 건수", f"{len(frame):,}건")
    d.metric("\ubd84\uc11d \ubc94\uc704", f"{(end.date() - start.date()).days + 1:,}\uc77c")
    st.caption(f"\uc804\uccb4 \ubd84\uc11d \uae30\uac04: {start:%Y.%m.%d} ~ {end:%Y.%m.%d}")


def load_synthetic_demo(bank: str) -> pd.DataFrame:
    """Read the preserved sample and generate it only when actually missing."""
    filename = "sample_kakao_bank.xlsx" if bank == "카카오뱅크" else "sample_toss_bank.xlsx"
    selected = ROOT / "data" / "samples" / filename
    if not selected.exists():
        create_sample_files(selected.parent)
    loaded = parse_bank_excel(selected.read_bytes(), bank)
    loaded.attrs["user_period_confirmed"] = True
    return loaded


def money_chart(data: pd.DataFrame, x: str, title: str):
    chart_data, unit = add_chart_amount(data, "출금액")
    chart = px.bar(chart_data, x=x, y="차트금액", title=title, custom_data=["정확한금액"])
    chart.update_yaxes(title=f"지출 금액({unit})")
    chart.update_xaxes(title=x)
    chart.update_traces(hovertemplate=f"%{{x}}<br>지출: %{{customdata[0]}}<extra></extra>")
    return chart


def line_money_chart(data: pd.DataFrame, x: str, title: str):
    chart_data, unit = add_chart_amount(data, "출금액")
    chart = px.line(chart_data, x=x, y="차트금액", markers=True, title=title, custom_data=["정확한금액"])
    chart.update_yaxes(title=f"지출 금액({unit})")
    chart.update_xaxes(title=x)
    chart.update_traces(hovertemplate=f"%{{x}}<br>지출: %{{customdata[0]}}<extra></extra>")
    return chart


with st.sidebar:
    st.markdown("### SpendWise AI")
    st.caption(f"기능 메뉴 · {len(PAGES)}개")
    page = st.session_state.get("nav_page", PAGES[0])
    if page not in PAGES and page != INTERNAL_PREPROCESS:
        page = PAGES[0]
    st.session_state["nav_page"] = page

    st.markdown(
        '<div class="sw-nav-intro"><strong>추천 흐름 · 5단계</strong><br>'
        '불러오기 → 분석 → 물가 → 비교·계획 → 코칭</div>',
        unsafe_allow_html=True,
    )

    with st.container(key="nav_menu"):
        for group_name, indexes in NAV_GROUPS:
            st.markdown(f'<div class="sw-nav-group">{group_name}</div>', unsafe_allow_html=True)
            for index in indexes:
                name = PAGES[index]
                selected = name == page
                if st.button(
                    name,
                    key=f"nav_btn_{index}",
                    type="primary" if selected else "secondary",
                    width="stretch",
                ):
                    if not selected:
                        st.session_state["nav_page"] = name
                        st.rerun()

    current_step = (PAGES.index(page) + 1) if page in PAGES else 1
    st.progress(current_step / len(PAGES), text=f"기능 위치 {current_step}/{len(PAGES)}")
    st.divider()
    st.markdown("#### 개인정보 보호")
    st.caption("파일과 비밀번호는 현재 세션 메모리에서만 처리하며 복호화 파일을 저장하지 않습니다.")
    st.button("현재 분석 데이터 삭제", width="stretch", on_click=reset_session)
    if st.session_state.get("reset_notice"):
        st.success("현재 세션의 업로드, 거래, 목표, 예측과 시나리오를 삭제했습니다.")

if page == PAGES[0]:
    st.title("SpendWise AI")
    st.caption("은행 거래내역을 안전하게 분석하고, 다음 소비 선택을 직접 비교하는 로컬 금융 의사결정 서비스")
    st.markdown(
        '<div class="sw-hero">'
        '<div class="sw-hero-kicker">LOCAL-FIRST PERSONAL FINANCE</div>'
        '<h2>내 소비를 이해하고, 다음 선택을 비교하세요</h2>'
        '<p>은행 Excel을 로컬에서 전처리하고 소비 진단, 생활비 기준선, 미래 시뮬레이션과 맞춤 챌린지를 한 흐름에서 확인합니다.</p>'
        '<div class="sw-hero-pills"><span class="sw-hero-pill">PC 안에서 로컬 처리</span>'
        '<span class="sw-hero-pill">분류 근거와 한계 공개</span>'
        '<span class="sw-hero-pill">가상 데이터 즉시 체험</span></div></div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f'<div class="sw-page-bar"><span class="sw-page-brand">SpendWise AI</span>'
        f'<span class="sw-page-location">현재 기능 · {page if page in PAGES else "전처리 결과 확인"}</span></div>',
        unsafe_allow_html=True,
    )
frame = st.session_state.get("transactions")

# Invalidate derived results when the one shared budget state changes. The
# next render recomputes from canonical transactions instead of reusing stale
# Decision Lab or AI results.
budget_signature = (
    st.session_state.get("integrated_month"),
    int(st.session_state.get("integrated_monthly_budget", 750_000)),
    int(st.session_state.get("integrated_required", 0)),
    int(st.session_state.get("integrated_reserve", 50_000)),
)
previous_budget_signature = st.session_state.get("_shared_budget_signature")
if previous_budget_signature is not None and previous_budget_signature != budget_signature:
    for derived_key in (
        "decision_lab_result", "decision_reliability_result", "decision_reliability_signature",
        "unified_openai_result", "unified_openai_signature", "unified_ollama_result",
    ):
        st.session_state[derived_key] = None
st.session_state["_shared_budget_signature"] = budget_signature

if page == PAGES[0]:
    data_tabs = st.tabs(["데이터 불러오기", "전처리 및 열 확인", "소비 카테고리 수정", "데이터 품질 확인"])
    with data_tabs[1]:
        st.write("업로드 후 은행별 열 연결과 정규화 결과를 확인합니다.")
        if st.button("전처리 및 열 확인 열기", key="open_internal_preprocess"):
            st.session_state["next_page"] = INTERNAL_PREPROCESS
            st.rerun()
    with data_tabs[2]:
        st.write("전처리 화면에서 소비 포함 여부·거래 유형·소비 카테고리를 수정할 수 있습니다.")
        if frame is not None and st.button("카테고리 수정 열기", key="open_category_review"):
            st.session_state["next_page"] = INTERNAL_PREPROCESS
            st.rerun()
    with data_tabs[3]:
        if frame is None:
            st.info("데이터를 불러오면 원본 건수, 유효 건수, 제외 사유와 분석 범위를 표시합니다.")
        else:
            data_quality = data_quality_report(frame)
            q1, q2, q3 = st.columns(3)
            q1.metric("전체 거래", f"{data_quality['전체거래수']:,}건")
            q2.metric("소비 거래", f"{data_quality['소비거래수']:,}건")
            q3.metric("확인 필요", f"{data_quality['확인필요거래수']:,}건")
            st.info(data_quality["안내"])
    st.markdown(
        '<div class="sw-section-head"><h3>어떻게 시작할까요?</h3>'
        '<p>처음이라면 가상 데이터, 본인 거래가 있다면 안전한 전처리부터 시작하세요.</p></div>',
        unsafe_allow_html=True,
    )
    demo, upload = st.columns(2, gap="large")
    with demo:
        with st.container(border=True, key="home_demo_card"):
            st.markdown(
                '<div class="sw-start-head"><span class="sw-start-index">01</span><div>'
                '<h3 class="sw-start-title">가상 데이터로 체험하기</h3>'
                '<p class="sw-start-subtitle">개인정보 없이 주요 분석과 시뮬레이션을 바로 둘러봅니다.</p></div></div>'
                '<div class="sw-checks"><span>프로젝트 합성 거래만 사용</span><span>설치 후 한 번의 클릭으로 시작</span>'
                '<span>전체 기능과 맞춤 챌린지 체험</span></div>',
                unsafe_allow_html=True,
            )
            demo_bank = st.selectbox("체험할 가상 은행", ["카카오뱅크", "토스뱅크"], key="demo_bank")
            if st.button("가상 데이터로 시작", type="primary", width="stretch"):
                demo_frame = load_synthetic_demo(demo_bank)
                invalidate_analysis_state()
                st.session_state.transactions = demo_frame
                clear_planner_on_new_source()
                st.session_state.source_label = f"가상 {demo_bank} 데이터"
                st.session_state.source_kind = "가상 데이터"
                st.session_state.simulation = None
                st.session_state.survival = None
                st.session_state.next_page = INTERNAL_PREPROCESS
                st.rerun()
    with upload:
        with st.container(border=True, key="home_upload_card"):
            st.markdown(
                '<div class="sw-start-head"><span class="sw-start-index">02</span><div>'
                '<h3 class="sw-start-title">내 거래내역 분석하기</h3>'
                '<p class="sw-start-subtitle">본인 소유 파일을 각각 점검하고 승인한 뒤 통합합니다.</p></div></div>'
                '<div class="sw-checks"><span>CSV·XLS·XLSX 내용 기반 판별</span><span>여러 은행 파일 동시 선택</span>'
                '<span>암호화 XLSX는 메모리에서만 복호화</span><span>파일별 열·기간·합계 확인 후 통합</span></div>',
                unsafe_allow_html=True,
            )
            uploads = st.file_uploader(
                "은행에서 내려받은 Excel·CSV 파일",
                type=["xlsx", "xls", "csv"],
                accept_multiple_files=True,
                key="upload_file",
            )
            bank_options = ["자동 추정", "카카오뱅크", "토스뱅크", "KB국민은행", "하나은행", "신한은행", "우리은행", "NH농협은행", "IBK기업은행", "기타 은행"]
            upload_configs = []
            for index, uploaded in enumerate(uploads or []):
                short_id = file_fingerprint(uploaded.getvalue())[:10]
                label = "원본 은행" if len(uploads) == 1 else f"{index + 1}번 파일 은행"
                password_label = "파일 비밀번호" if len(uploads) == 1 else f"{index + 1}번 파일 비밀번호"
                chosen_bank = st.selectbox(label, bank_options, key=f"upload_bank_{short_id}")
                password = st.text_input(password_label, type="password", key=f"upload_password_{short_id}", help="암호화 XLSX가 아니면 비워 두세요.")
                st.caption(f"{index + 1}. {uploaded.name} · {uploaded.size:,}바이트 · 비밀번호는 저장하지 않음")
                upload_configs.append((uploaded, chosen_bank, password, short_id))
            same_owner = st.checkbox(
                "선택한 모든 파일은 동일한 사용자의 거래내역입니다.",
                value=len(uploads or []) <= 1,
                disabled=len(uploads or []) <= 1,
                key="same_owner_upload",
            )
            if st.button("전처리 확인 시작", disabled=not uploads or (len(uploads) > 1 and not same_owner), width="stretch"):
                entries, seen_hashes = [], set()
                for uploaded, chosen_bank, password, short_id in upload_configs:
                    data = uploaded.getvalue()
                    digest = file_fingerprint(data)
                    if digest in seen_hashes:
                        entries.append({"source_id": short_id, "filename": uploaded.name, "sha256": digest, "error": "동일한 파일이 두 번 선택되었습니다."})
                        continue
                    seen_hashes.add(digest)
                    try:
                        inspected = inspect_transaction_file(data, uploaded.name, password)
                        bank = inspected.detected_bank if chosen_bank == "자동 추정" else chosen_bank
                        entries.append({
                            "source_id": short_id, "filename": uploaded.name, "sha256": digest,
                            "data": data, "password": password, "bank": bank,
                            "inspection": inspected.to_dict(), "frame": None, "error": None,
                        })
                    except SpendWiseError as exc:
                        entries.append({"source_id": short_id, "filename": uploaded.name, "sha256": digest, "error": str(exc)})
                        st.error(f"{uploaded.name}: {exc}")
                st.session_state.pending_files = entries
                st.session_state.same_owner_confirmed = same_owner
                successful = [entry for entry in entries if not entry.get("error")]
                if len(entries) == 1 and successful:
                    entry = successful[0]
                    st.session_state.pending_bytes = entry["data"]
                    st.session_state.pending_password = entry["password"]
                    st.session_state.pending_bank = entry["bank"]
                    st.session_state.pending_filename = entry["filename"]
                    st.session_state.pending_inspection = entry["inspection"]
                    st.session_state.pending_frame = None
                if successful:
                    st.session_state.next_page = INTERNAL_PREPROCESS
                    st.rerun()
                else:
                    st.error("정상적으로 읽은 파일이 없습니다. 파일별 오류를 확인해 주세요.")

    st.markdown(
        '<div class="sw-section-head"><h3>이 서비스에서 할 수 있는 일</h3>'
        '<p>전처리부터 분석, 미래 비교와 결과 다운로드까지 같은 계산 기준을 사용합니다.</p></div>',
        unsafe_allow_html=True,
    )
    feature_html = "".join(
        f'<div class="sw-feature"><strong>{title}</strong><span>{body}</span></div>'
        for title, body in HOME_FEATURES
    )
    st.markdown(f'<div class="sw-feature-grid">{feature_html}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="sw-section-head"><h3>추천 사용 흐름 · 5단계</h3>'
        '<p>단일 서비스의 거래 분석 → 월 예산 → 물가 변화 → 일정 계획 → 행동 피드백 흐름입니다.</p></div>',
        unsafe_allow_html=True,
    )
    flow_html = "".join(
        f'<div class="sw-flow-card"><span class="sw-flow-number">STEP {step}</span>'
        f'<strong>{title}</strong><span>{body}</span></div>'
        for step, title, body in FLOW_STEPS
    )
    st.markdown(f'<div class="sw-flow">{flow_html}</div>', unsafe_allow_html=True)

    st.markdown("### 하나로 연결된 소비관리 · 통합 사용자 흐름")
    st.caption("이석준: 공통 분석 · 손채영: 물가 영향 · 김민찬: 선택 게임 · 채태훈: 예산 현황 · 김재현: 일정 플래너")
    st.write("한 번 불러온 소비 데이터로 미래 일정의 비용을 추정하고 월 예산을 배분한 뒤, 물가 변화와 소비 선택을 연결해서 살펴보세요.")
    if st.button("나의 소비관리 시작하기", key="home_open_integrated_planner"):
        st.session_state.next_page = PAGES[1]
        st.rerun()

    with st.expander("현재 세션과 개인정보 보호", expanded=frame is not None):
        source_summary(frame)
        st.info("마스킹은 노출을 줄이지만 완전한 익명화를 의미하지 않습니다. 실제 자료를 발표 화면이나 Notebook 출력에 남기지 마세요.")
    with st.expander("교수님 발표용 · 오픈소스 기술 흐름"):
        st.markdown("`msoffcrypto-tool` 메모리 복호화 → `openpyxl/pandas` 공통 전처리 → `NumPy/scikit-learn` 분석 → Python 조건부 시뮬레이션 → `Plotly/Streamlit` 시각화 → 선택적 `Ollama + Qwen3-4B` 설명")
        st.write("금융 수치는 Python이 계산하며 LLM은 검증된 집계만 설명합니다. 테스트는 pytest와 실제 Microsoft Edge 기반 Playwright로 수행합니다.")

elif page == INTERNAL_PREPROCESS:
    st.subheader("전처리 결과와 열 연결 확인")
    pending_files = st.session_state.get("pending_files") or []
    if len(pending_files) > 1:
        st.markdown("#### 다중 은행 파일별 검증")
        st.info("각 파일을 별도로 정규화한 뒤 정상 파일만 선택해 통합합니다. 같은 날짜·금액만으로 거래를 자동 삭제하지 않습니다.")
        normalized_count = sum(isinstance(item.get("frame"), pd.DataFrame) for item in pending_files)
        st.caption(f"진행 순서: ① 파일 등록 → ② 파일별 정규화 {normalized_count}/{len(pending_files)}개 완료 → ③ 통합 대상 선택")
        if normalized_count < len(pending_files):
            st.info("각 파일을 펼쳐 열 연결을 확인하고 이 파일 정규화 버튼을 눌러 주세요. 정규화된 파일만 통합 대상으로 표시됩니다.")
        for file_index, entry in enumerate(list(pending_files)):
            source_id = entry["source_id"]
            title = f"{file_index + 1}. {entry['filename']}"
            with st.expander(title, expanded=file_index == 0):
                if entry.get("error"):
                    st.error(entry["error"])
                    if st.button("이 파일 제거", key=f"remove_failed_{source_id}"):
                        st.session_state.pending_files = [item for item in pending_files if item["source_id"] != source_id]
                        st.rerun()
                    continue
                info = entry["inspection"]
                f1, f2, f3, f4 = st.columns(4)
                f1.metric("내용 형식", info["source_format"])
                f2.metric("은행 후보", info["detected_bank"])
                f3.metric("사용 은행", entry["bank"])
                f4.metric("제목 행 후보", f"{info['header_row'] + 1}행")
                st.caption(f"지원 상태: {info['support_status']} · 기간 근거: {info['period_basis']}")
                for warning in info.get("warnings") or []:
                    st.warning(warning)
                manual_header = st.number_input(
                    "제목 행 번호",
                    min_value=1,
                    max_value=max(info["header_row"] + 20, 40),
                    value=info["header_row"] + 1,
                    step=1,
                    key=f"multi_header_{source_id}",
                ) - 1
                options = ["(선택 안 함)", *info["columns"]]
                selected_mapping = {}
                mapping_columns = st.columns(2)
                for mapping_index, field in enumerate([*REQUIRED_FIELDS, "금액", *OPTIONAL_FIELDS]):
                    suggestion = info["suggested_mapping"].get(field)
                    default_index = options.index(suggestion) if suggestion in options else 0
                    choice = mapping_columns[mapping_index % 2].selectbox(
                        f"{field} 열",
                        options,
                        index=default_index,
                        key=f"multi_map_{source_id}_{field}",
                        help=(info.get("mapping_reasons") or {}).get(field),
                    )
                    selected_mapping[field] = None if choice == "(선택 안 함)" else choice
                c_normalize, c_remove = st.columns([3, 1])
                if c_normalize.button("이 파일 정규화", key=f"normalize_{source_id}", width="stretch"):
                    try:
                        normalized = parse_transaction_file(
                            entry["data"], entry["bank"], filename=entry["filename"], password=entry["password"],
                            mapping=selected_mapping, sheet_name=info["sheet_name"], header_row=manual_header,
                        )
                        updated = dict(entry)
                        updated["frame"] = normalized
                        updated["error"] = None
                        st.session_state.pending_files = [updated if item["source_id"] == source_id else item for item in pending_files]
                        st.rerun()
                    except SpendWiseError as exc:
                        st.error(str(exc))
                if c_remove.button("제거", key=f"remove_{source_id}", width="stretch"):
                    st.session_state.pending_files = [item for item in pending_files if item["source_id"] != source_id]
                    st.rerun()
                if isinstance(entry.get("frame"), pd.DataFrame):
                    report = entry["frame"].attrs.get("preprocessing_report", {})
                    st.success(f"{len(entry['frame']):,}건 정규화 · 입금 {format_won(report.get('입금합계', 0))} · 출금 {format_won(report.get('출금합계', 0))}")
                    st.dataframe(safe_preview(entry["frame"].head(5)), hide_index=True, width="stretch")

        normalized_entries = [entry for entry in st.session_state.pending_files if isinstance(entry.get("frame"), pd.DataFrame)]
        if normalized_entries:
            st.markdown("#### 통합 대상 선택")
            selected_entries = []
            for entry in normalized_entries:
                if st.checkbox(f"{entry['bank']} · {entry['source_id']} 포함", value=True, key=f"include_{entry['source_id']}"):
                    selected_entries.append(entry)
            period_confirmed = st.checkbox(
                "선택 파일의 조회 기간을 확인했으며 해당 기간 누락 가능성을 이해했습니다.",
                key="multi_period_confirmed",
            )
            if st.button("선택한 정상 파일 통합 분석", type="primary", disabled=not selected_entries, width="stretch"):
                try:
                    combined = combine_transaction_sources(selected_entries, same_owner_confirmed=bool(st.session_state.get("same_owner_confirmed")))
                    combined.attrs["user_period_confirmed"] = period_confirmed
                    st.session_state.transactions = combined
                    clear_planner_on_new_source()
                    st.session_state.source_label = f"다중 은행 {len(selected_entries)}개 파일 통합"
                    st.session_state.source_kind = "다중 파일 업로드"
                    invalidate_analysis_state()
                    st.session_state.transactions = combined
                    st.session_state.pending_files = []
                    clear_upload_secrets()
                    st.session_state.next_page = PAGES[1]
                    st.rerun()
                except SpendWiseError as exc:
                    st.error(str(exc))
    inspection = st.session_state.get("pending_inspection") if len(pending_files) == 1 else None
    if inspection:
        st.markdown("#### 전처리 마법사 · 2~5단계")
        st.success(f"1단계 완료 · {st.session_state.get('pending_filename', '업로드 파일')}을 메모리에서 읽었습니다.")
        i1, i2, i3 = st.columns(3)
        i1.metric("자동 선택 시트", inspection["sheet_name"])
        i2.metric("제목 행", f"{inspection['header_row'] + 1}행")
        i3.metric("발견한 열", f"{len(inspection['columns'])}개")
        st.caption(f"내용 형식 {inspection.get('source_format', 'XLSX')} · 은행 후보 {inspection.get('detected_bank', '미확인')} · {inspection.get('support_status', '실제 검증 필요')}")
        with st.expander("2단계 · 원본 미리보기와 자동 감지 근거", expanded=True):
            st.dataframe(pd.DataFrame(inspection["preview_rows"]), hide_index=True, width="stretch")
            detected = [f"{field} → {column} ({inspection['confidence'].get(field, 0):.0%})" for field, column in inspection["suggested_mapping"].items() if column]
            st.caption("자동 연결: " + (" · ".join(detected) if detected else "자동 연결된 열 없음"))
        st.markdown("#### 3단계 · 열 이름 연결 수정")
        st.caption("필수 열은 거래일시·거래내용과 입금/출금 열입니다. 입출금이 한 열이면 ‘단일 금액’을 연결하세요.")
        selected_header_row = st.number_input(
            "제목 행 번호",
            min_value=1,
            max_value=max(inspection["header_row"] + 20, 40),
            value=inspection["header_row"] + 1,
            step=1,
            key="wizard_header_row",
        ) - 1
        options = ["(선택 안 함)", *inspection["columns"]]
        mapping = {}
        fields = [*REQUIRED_FIELDS, "금액", *OPTIONAL_FIELDS]
        cols = st.columns(2)
        for index, field in enumerate(fields):
            suggestion = inspection["suggested_mapping"].get(field)
            default_index = options.index(suggestion) if suggestion in options else 0
            selected = cols[index % 2].selectbox(f"{field} 열{' · 필수' if field in REQUIRED_FIELDS else ' · 선택'}", options, index=default_index, key=f"wizard_{field}")
            mapping[field] = None if selected == "(선택 안 함)" else selected
        if st.button("4단계 · 정규화 미리보기 만들기", type="primary", width="stretch"):
            try:
                normalized = normalize_workbook(
                    st.session_state.pending_bytes,
                    st.session_state.pending_bank,
                    st.session_state.pending_password,
                    sheet_name=inspection["sheet_name"],
                    header_row=selected_header_row,
                    mapping=mapping,
                    filename=st.session_state.get("pending_filename", ""),
                )
                st.session_state.pending_frame = normalized
                st.rerun()
            except SpendWiseError as exc:
                st.error(str(exc))
                st.info("위 열 연결을 수정한 뒤 다시 미리보기를 만들어 주세요. 원본 파일은 변경되지 않습니다.")
        pending = st.session_state.get("pending_frame")
        if pending is not None:
            st.markdown("#### 4단계 · 정규화 미리보기")
            st.success(f"공통 12개 열로 {len(pending):,}건을 변환했습니다. 아래 10건을 확인한 뒤 분석을 시작하세요.")
            report = pending.attrs.get("preprocessing_report", {})
            if report:
                r1, r2, r3, r4 = st.columns(4)
                r1.metric("원본 데이터 행", f"{report['원본행수']:,}건")
                r2.metric("분석 가능 행", f"{report['분석행수']:,}건")
                r3.metric("제외된 행", f"{report['제외행수']:,}건")
                r4.metric("중복 후보", f"{report['중복후보행']:,}건")
                st.caption(f"정규화 후 입금 합계 {format_won(report['입금합계'])} · 출금 합계 {format_won(report['출금합계'])} · 날짜 오류 {report['날짜오류행']}건 · 금액 없음 {report['금액없음행']}건")
            st.dataframe(safe_preview(pending.head(10)), hide_index=True, width="stretch")
            single_period_confirmed = st.checkbox(
                "이 파일의 조회 기간을 확인했으며 누락 가능성을 이해했습니다.",
                key="single_period_confirmed",
            )
            if st.button("5단계 · 이 결과로 분석 시작", type="primary", width="stretch"):
                approved = pending.copy()
                approved.attrs["user_period_confirmed"] = single_period_confirmed
                st.session_state.transactions = approved
                clear_planner_on_new_source()
                st.session_state.source_label = f"사용자가 업로드한 {st.session_state.pending_bank} 파일"
                st.session_state.source_kind = "실제 업로드"
                invalidate_analysis_state()
                st.session_state.transactions = approved
                for key in ("pending_bytes", "pending_password", "pending_inspection", "pending_frame", "upload_password"):
                    st.session_state.pop(key, None)
                st.session_state.pending_files = []
                clear_upload_secrets()
                st.session_state.next_page = PAGES[1]
                st.rerun()
    elif frame is None and not pending_files:
        st.warning("먼저 1단계에서 가상 데이터를 선택하거나 실제 파일을 자동 감지해 주세요.")
    if frame is not None and not pending_files:
        source_summary(frame)
        quality = frame.attrs.get("preprocessing_report", {})
        with st.expander("개인정보를 제외한 전처리 점검 요약", expanded=True):
            if quality:
                q1, q2, q3, q4 = st.columns(4)
                q1.metric("원본 데이터 행", f"{quality['원본행수']:,}건")
                q2.metric("유효 거래", f"{quality['분석행수']:,}건")
                q3.metric("누락·제외", f"{quality['제외행수']:,}건")
                q4.metric("중복 후보", f"{quality['중복후보행']:,}건")
                count_ok = quality["원본행수"] == quality["분석행수"] + quality["제외행수"]
                st.write(f"행 수 정합성: {'확인됨' if count_ok else '재확인 필요'}")
                st.write(f"정규화 입금 합계 {format_won(quality['입금합계'])} · 출금 합계 {format_won(quality['출금합계'])}")
                st.caption(f"날짜 오류 {quality['날짜오류행']}건 · 금액 없음 {quality['금액없음행']}건. 파일명·거래내용·계좌·비밀번호는 이 요약에 포함하지 않습니다.")
            else:
                st.warning("이 세션에는 전처리 점검 메타데이터가 없습니다. 분석 전 원본 건수와 합계를 직접 확인하세요.")
        st.markdown("#### 정규화된 공통 스키마")
        st.caption("원본 텍스트는 마스킹해서 보여 줍니다. 표준 거래 유형과 카테고리만 수정되며 원본 거래내역은 바뀌지 않습니다.")
        display_columns = ["거래일시", "거래내용", "입금액", "출금액", "잔액", "표준거래유형", "소비카테고리", "소비포함여부", "원본은행", "원본행번호"]
        edited = st.data_editor(
            safe_preview(frame[display_columns]),
            hide_index=True,
            width="stretch",
            disabled=["거래일시", "거래내용", "입금액", "출금액", "잔액", "원본은행", "원본행번호"],
            column_config={
                "거래일시": st.column_config.DatetimeColumn("거래일시", format="YYYY년 MM월 DD일 HH:mm"),
                "입금액": st.column_config.NumberColumn("입금액(원)", format="localized"),
                "출금액": st.column_config.NumberColumn("출금액(원)", format="localized"),
                "잔액": st.column_config.NumberColumn("잔액(원)", format="localized"),
                "소비포함여부": st.column_config.CheckboxColumn("소비 포함"),
                "소비카테고리": st.column_config.SelectboxColumn("소비 카테고리", options=CATEGORIES),
                "표준거래유형": st.column_config.SelectboxColumn("표준 거래 유형", options=TYPES),
            },
        )
        updated_frame = apply_transaction_edits(frame, edited)
        edit_report = updated_frame.attrs.get("classification_review", {})
        if edit_report.get("수정거래수", 0):
            invalidate_analysis_state()
            st.session_state.classification_review_summary = edit_report
        st.session_state.transactions = updated_frame
        review_summary = st.session_state.get("classification_review_summary")
        if review_summary:
            st.markdown("#### 소비 분류 검토 센터")
            e1, e2, e3, e4 = st.columns(4)
            e1.metric("수정 거래", f"{review_summary['수정거래수']:,}건")
            e2.metric("수정 전 소비", format_won(review_summary["수정전소비금액"]))
            e3.metric("수정 후 소비", format_won(review_summary["수정후소비금액"]), delta=format_won(review_summary["소비금액변화"]))
            e4.metric("확인 필요", f"{review_summary['확인필요거래수']:,}건")
            st.caption("분류 수정 시 Price Insight·Decision Lab·챌린지의 이전 결과를 무효화하고 현재 분류로 다시 계산합니다.")
        st.success("전처리 확인이 끝났다면 ‘2. 소비 분석 및 예산 관리’로 이동하세요.")

elif frame is None and page not in (PAGES[4], PAGES[5]):
    st.warning("1단계에서 가상 데이터 체험 또는 실제 파일 업로드를 먼저 진행해 주세요.")

elif page == PAGES[1]:
    render_multi_bank_quality(frame)
    render_analysis_budget_page(frame)

elif page == PAGES[2]:
    render_price_change_page(frame)

elif page == "__legacy_diagnosis__":
    st.subheader("소비 습관과 변화 근거")
    source_summary(frame)
    render_multi_bank_quality(frame)
    summary = summaries(frame)
    quality = data_quality_report(frame)
    c1, c2, c3 = st.columns(3)
    c1.metric("관측 소비", format_won(summary["total"]))
    c2.metric("소비 거래", f"{summary['count']:,}건")
    c3.metric("확인 필요", f"{quality['확인필요거래수']:,}건")
    st.markdown("#### 데이터 품질과 계산 범위")
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("분석 대상 거래", f"{quality['전체거래수']:,}건")
    q2.metric("분석 기간", f"{quality['분석기간일']:,}일")
    q3.metric("기타 소비 비중", f"{quality['기타소비비중']:.1%}")
    status_text = quality["데이터상태"]
    status_display = "분석 가능" if status_text == "기본 분석 가능" else status_text
    q4.metric("데이터 상태", status_display)
    st.markdown(f'<div class="sw-quality">{quality["안내"]}</div>', unsafe_allow_html=True)
    with st.expander("계산에 포함·제외되는 거래 기준"):
        st.write(f"**소비 포함:** {quality['소비포함기준']}")
        st.write(f"**환불 처리:** {quality['환불처리기준']}")
        st.write("저축·투자원금·본인계좌이체·간편결제충전·타인송금·현금인출과 확인 필요 거래는 소비 합계에서 제외합니다.")
        st.json(quality["유형별건수"])
    if not summary["category"].empty:
        left, right = st.columns(2)
        left.caption("카테고리별 지출")
        left.plotly_chart(money_chart(summary["category"], "소비카테고리", "카테고리별 지출"), width="stretch")
        period_view = right.radio(
            "\uae30\uac04 \ubcf4\uae30",
            ["\uc8fc\ubcc4", "\uc77c\ubcc4", "\uc6d4\ubcc4"],
            horizontal=True,
            key="diagnosis_period",
        )

        spend_period = frame.loc[
            frame["\uc18c\ube44\ud3ec\ud568\uc5ec\ubd80"].astype(bool)
            & (frame["\ucd9c\uae08\uc561"] > 0),
            ["\uac70\ub798\uc77c\uc2dc", "\ucd9c\uae08\uc561"],
        ].copy()

        period_freq = {
            "\uc77c\ubcc4": "D",
            "\uc8fc\ubcc4": "W-SUN",
            "\uc6d4\ubcc4": "M",
        }[period_view]

        spend_period["\uae30\uac04"] = (
            spend_period["\uac70\ub798\uc77c\uc2dc"]
            .dt.to_period(period_freq)
            .dt.start_time
        )

        chart_source = (
            spend_period.groupby(
                "\uae30\uac04", as_index=False
            )["\ucd9c\uae08\uc561"]
            .sum()
            .sort_values("\uae30\uac04")
        )

        period_chart = line_money_chart(
            chart_source,
            "\uae30\uac04",
            f"{period_view} \uc9c0\ucd9c \ubcc0\ud654",
        )

        period_chart.update_xaxes(
            type="date",
            tickformat=(
                "%Y.%m"
                if period_view == "\uc6d4\ubcc4"
                else "%Y.%m.%d"
            ),
            tickangle=-30
            if period_view == "\uc77c\ubcc4"
            else 0,
            nticks=8,
        )

        right.caption(f"{period_view} 지출 변화")
        right.plotly_chart(
            period_chart, width="stretch"
        )
        st.caption("그래프가 100만 원 이상이면 만원 단위로 표시하며, 마우스를 올리면 정확한 원 금액을 확인할 수 있습니다.")
    st.markdown("#### 진단 근거")
    with st.expander(
        "\uAE30\uD0C0 \uCE74\uD14C\uACE0\uB9AC \uC9C0\uCD9C \uC810\uAC80",
        expanded=False,
    ):
        audit_spend = frame.loc[
            frame["\uC18C\uBE44\uD3EC\uD568\uC5EC\uBD80"].astype(bool)
            & (frame["\uCD9C\uAE08\uC561"] > 0)
        ]

        other_spend = audit_spend.loc[
            audit_spend["\uC18C\uBE44\uCE74\uD14C\uACE0\uB9AC"].eq("\uAE30\uD0C0")
        ]

        total_amount = float(audit_spend["\uCD9C\uAE08\uC561"].sum())
        other_amount = float(other_spend["\uCD9C\uAE08\uC561"].sum())

        a1, a2, a3 = st.columns(3)

        a1.metric(
            "\uAE30\uD0C0 \uAC70\uB798 \uAC74\uC218",
            f"{len(other_spend):,}\uAC74",
        )
        a2.metric(
            "\uAE30\uD0C0 \uC9C0\uCD9C \uD569\uACC4",
            format_won(other_amount),
        )
        a3.metric(
            "\uC804\uCCB4 \uC18C\uBE44 \uC911 \uAE30\uD0C0 \uBE44\uC911",
            f"{other_amount / total_amount * 100:.1f}%"
            if total_amount else "0.0%",
        )

        st.caption(
            "\uD604\uC7AC \uBD84\uB958 \uADDC\uCE59\uC5D0 \uB530\uB978 "
            "\uC7A0\uC815 \uACB0\uACFC\uC785\uB2C8\uB2E4."
        )

        if not other_spend.empty and st.checkbox(
            "\uB85C\uCEEC \uD654\uBA74\uC5D0\uC11C "
            "\uC0C1\uC138 \uAC70\uB798\uBA85 \uD655\uC778",
            value=False,
            key="diagnosis_show_private_other",
        ):
            grouped = (
                other_spend.groupby(
                    "\uAC70\uB798\uB0B4\uC6A9",
                    dropna=False,
                )["\uCD9C\uAE08\uC561"]
                .agg(["count", "sum"])
                .sort_values("sum", ascending=False)
                .head(15)
                .reset_index()
                .rename(columns={
                    "\uAC70\uB798\uB0B4\uC6A9": "\uAC70\uB798\uBA85",
                    "count": "\uAC74\uC218",
                    "sum": "\uD569\uACC4(\uC6D0)",
                })
            )

            st.warning(
                "\uAC1C\uC778 \uAC70\uB798\uBA85\uACFC "
                "\uAE08\uC561\uC774 \uD45C\uC2DC\uB429\uB2C8\uB2E4. "
                "\uD654\uBA74 \uACF5\uC720\uC5D0 \uC8FC\uC758\uD558\uC138\uC694."
            )

            st.dataframe(
                grouped,
                hide_index=True,
                width="stretch",
            )

    for item in diagnose(frame):
        with st.expander(item["제목"]):
            st.write(f"분석 근거: {item['근거']}")
    st.markdown("#### 평소와 다른 소비 후보")
    anomalies = detect_anomalies(frame)
    if anomalies.empty:
        st.write("표시할 후보가 없거나 관측 데이터가 충분하지 않습니다.")
    else:
        st.dataframe(safe_preview(anomalies[["거래일시", "거래내용", "출금액", "소비카테고리", "이상근거"]]), hide_index=True, width="stretch")
        st.caption("이 결과는 낭비나 부정 거래 판정이 아니라 사용자가 확인할 후보입니다.")
    st.markdown("#### 개인정보 없는 분석 보고서")
    st.caption("계좌번호·이름·원본 거래명·메모·원본 행을 제외한 집계만 내려받습니다.")
    report_col1, report_col2 = st.columns(2)
    report_col1.download_button(
        "Markdown 보고서 다운로드",
        data=build_markdown_report(frame, st.session_state.get("game_state")),
        file_name="spendwise-analysis.md",
        mime="text/markdown",
        width="stretch",
    )
    report_col2.download_button(
        "카테고리 CSV 다운로드",
        data=build_category_csv(frame),
        file_name="spendwise-category-summary.csv",
        mime="text/csv",
        width="stretch",
    )

    st.markdown("### SpendWise Price Insight · 소비 변화 설명")
    st.caption("과거 변화는 물가 기준·결제 빈도·건당 지출 변화로 나눠 보고, 미래 선택은 Decision Lab에서 별도로 실험합니다.")
    observation = observation_month_evidence(frame)
    complete_months = observation["months"]
    default_base, default_compare, period_note = suggested_periods(frame)
    if len(complete_months) < 2:
        st.info("자료상 월 경계가 온전한 달이 2개 이상 있어야 월평균을 비교할 수 있습니다. 부분 월을 임의로 완성하거나 과거 기록을 생성하지 않습니다.")
    else:
        if observation["confirmed"]:
            st.success(f"관측기간 확인됨 · 근거: {observation['basis']}")
        else:
            st.warning(observation["warning"])
        month_options = [str(month) for month in complete_months]
        p1, p2 = st.columns(2)
        base_months = p1.multiselect(
            "이전 기간 · 자료상 비교 월",
            month_options,
            default=[str(month) for month in default_base],
            key="price_base_months",
        )
        compare_months = p2.multiselect(
            "비교 기간 · 자료상 비교 월",
            month_options,
            default=[str(month) for month in default_compare],
            key="price_compare_months",
        )
        st.caption(period_note + " " + observation["warning"])
        price_mode = st.radio(
            "물가 자료 모드",
            ["기본 오프라인", "사용자 입력", "ECOS 온라인(명시적 선택)"],
            horizontal=True,
            key="price_cpi_mode",
        )
        spend_categories = sorted(frame.loc[frame["소비포함여부"].astype(bool) & (frame["출금액"] > 0), "소비카테고리"].fillna("기타").replace("", "기타").astype(str).unique())
        _, default_mapping = annual_rates_for_categories(spend_categories)
        mapping_view = st.data_editor(
            default_mapping,
            hide_index=True,
            width="stretch",
            disabled=["소비카테고리", "CPI항목", "매핑상태", "매핑근거", "연간물가율"]
            if price_mode != "사용자 입력"
            else ["소비카테고리", "CPI항목", "매핑상태", "매핑근거"],
            column_config={"연간물가율": st.column_config.NumberColumn("연간 물가율(%)", min_value=-99.9, max_value=1000.0, step=0.1)},
            key="price_mapping_editor",
        )
        if price_mode == "기본 오프라인":
            st.caption("국가데이터처 2026년 10월 전년동월비를 사용합니다. 서로 다른 기간으로 환산하면 연복리 근사이며, 대체·모호 매핑을 표에서 확인하세요.")
        elif price_mode == "사용자 입력":
            st.warning("직접 입력한 값은 공식 통계가 아닐 수 있습니다. 출처와 적용 기간을 보고서와 함께 기록하세요.")
        else:
            st.info("ECOS 연결은 사용자가 버튼을 누를 때만 실행합니다. 키는 세션 입력에만 사용하며 저장·로그·보고서에 넣지 않습니다.")
            e1, e2, e3 = st.columns(3)
            ecos_category = e1.selectbox("ECOS 적용 카테고리", spend_categories, key="price_ecos_category")
            ecos_item = e2.text_input("ECOS 항목 코드", value="0", key="price_ecos_item")
            ecos_key = e3.text_input("ECOS 인증키", type="password", key="price_ecos_key")
            if st.button("선택 기간 ECOS 지수 조회", key="price_ecos_fetch", disabled=not (base_months and compare_months and ecos_key.strip())):
                try:
                    selected = [pd.Period(month, freq="M") for month in base_months + compare_months]
                    series = fetch_ecos_series(ecos_key, ecos_item, min(selected), max(selected))
                    ratio = ratio_from_monthly_index(series, base_months, compare_months)
                    gap = max((sum(m.year * 12 + m.month for m in map(lambda x: pd.Period(x, freq="M"), compare_months)) / len(compare_months)) - (sum(m.year * 12 + m.month for m in map(lambda x: pd.Period(x, freq="M"), base_months)) / len(base_months)), 1e-9)
                    annual = (ratio ** (12 / gap) - 1) * 100
                    st.session_state.price_ecos_rates = {**st.session_state.price_ecos_rates, ecos_category: annual}
                    st.success(f"{ecos_category}에 조회 지수 기준 연환산 {annual:+.2f}%를 적용했습니다.")
                except PriceInsightError as exc:
                    st.error(str(exc))

        try:
            edited_rates = {str(row["소비카테고리"]): float(row["연간물가율"]) for row in mapping_view.to_dict("records")}
            edited_rates.update(st.session_state.price_ecos_rates if price_mode.startswith("ECOS") else {})
            source = OFFLINE_SOURCE if price_mode == "기본 오프라인" else ("사용자 입력 물가율" if price_mode == "사용자 입력" else "한국은행 ECOS 월별 지수와 오프라인 대체값")
            price_result = compare_price_effects(frame, base_months, compare_months, edited_rates, source=source)
            st.session_state.price_insight_result = price_result
            total = price_result["totals"]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("이전 월평균", format_won(total["이전월평균"]))
            m2.metric("비교 월평균", format_won(total["비교월평균"]), delta=format_won(total["월평균증감"]))
            m3.metric("물가 기준 효과", format_won(total["물가기준효과"]))
            m4.metric("행동 관련 효과", format_won(total["결제빈도효과"] + total["건당지출변화효과"]), help="결제 빈도와 건당 지출 변화의 합이며 책임이나 인과를 뜻하지 않습니다.")
            effect_chart = price_result["detail"].melt(
                id_vars="소비카테고리",
                value_vars=["물가기준효과", "결제빈도효과", "건당지출변화효과"],
                var_name="효과",
                value_name="월평균금액",
            )
            fig = px.bar(effect_chart, y="소비카테고리", x="월평균금액", color="효과", orientation="h", barmode="relative", title="카테고리별 월평균 증감 분해")
            fig.update_xaxes(title="증가(+) · 감소(-) 금액(원)", tickformat=",")
            fig.update_yaxes(title="카테고리")
            st.plotly_chart(fig, width="stretch")
            display_detail = price_result["detail"].copy()
            st.dataframe(display_detail, hide_index=True, width="stretch")
            with st.expander("산식·카테고리 매핑·해석 한계", expanded=True):
                st.write("물가 기준 = 이전 월평균 지출 × (물가 배율 - 1)")
                st.write("빈도 = (비교 월평균 횟수 - 이전 월평균 횟수) × 이전 건당 금액 × 물가 배율")
                st.write("건당 변화 = 비교 월평균 횟수 × (비교 건당 금액 - 이전 건당 금액 × 물가 배율)")
                st.write(f"검산 오차: {total['분해오차']:.6f}원")
                st.dataframe(price_result["mapping"], hide_index=True, width="stretch")
                for assumption in price_result["assumptions"]:
                    st.write(f"- {assumption}")
            d1, d2 = st.columns(2)
            d1.download_button(
                "Price Insight Markdown 보고서",
                data=build_price_insight_report(price_result),
                file_name="spendwise-price-insight.md",
                mime="text/markdown",
                width="stretch",
            )
            target_category = d2.selectbox("Decision Lab으로 보낼 카테고리", list(price_result["detail"]["소비카테고리"]), key="price_target_category")
            recommendation = recommend_decision_adjustment(price_result, target_category)
            d2.caption(
                f"실험 시작값: {recommendation['추천감축률']}% · 행동 관련 변화 "
                f"{format_won(recommendation['행동관련증가'])}. {recommendation['한계']}"
            )
            if d2.button("이 카테고리로 Decision Lab 열기", type="primary", width="stretch"):
                st.session_state.price_insight_category = target_category
                st.session_state.lab_b_rate = recommendation["추천감축률"]
                st.session_state.next_page = PAGES[3]
                st.rerun()
        except PriceInsightError as exc:
            st.warning(str(exc))

    if st.button("이 분석으로 Decision Lab 열기", type="primary", width="stretch"):
        st.session_state.next_page = PAGES[3]
        st.rerun()

elif page == "__removed_survival__":
    st.subheader("다음 수입일까지 생활비 생존 예측")
    st.info("사용 가능한 생활비에서 앞으로 낼 고정지출과 지켜둘 비상금을 뺀 뒤, 남은 기간의 최근 소비 속도와 비교합니다.")
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("사용 가능한 생활비", 0, 100_000_000, 500_000, 10_000, key="available_budget", help="현재부터 다음 수입일까지 실제로 사용할 수 있는 금액")
    income_date = c2.date_input("다음 수입 예정일", date.today() + timedelta(days=14), min_value=date.today(), key="income_date", format="YYYY.MM.DD")
    fixed = c3.number_input("앞으로 남은 고정지출", 0, 100_000_000, 100_000, 10_000, key="fixed_expenses", help="월세·통신비처럼 기간 안에 반드시 나갈 예정인 금액")
    c4, c5 = st.columns(2)
    emergency = c4.number_input("최소 유지 비상금", 0, 100_000_000, 100_000, 10_000, key="emergency_fund", help="생활비로 사용하지 않고 남겨 둘 안전 금액")
    adjustment = c5.slider("소비 속도 조절", 0, 70, 0, 5, key="adjustment_rate") / 100
    previous = st.session_state.get("survival")
    result = survival_forecast(frame, budget, income_date, fixed, emergency, adjustment)
    delta = result["권장하루한도"] - previous["권장하루한도"] if previous else None
    st.session_state.survival = result
    a, b, c, d = st.columns(4)
    a.metric("남은 기간", f"{result['남은일수']}일")
    b.metric("권장 하루 한도", format_won(result["권장하루한도"]), delta=format_won(delta) if delta else None)
    c.metric("예상 여유/부족", format_won(result["예상여유금액"]))
    d.metric("부족 위험", result["위험수준"])
    usable = result["가용변동예산"]
    st.markdown(f"**실제로 조절 가능한 생활비:** {format_won(usable)} = {format_won(budget)} - 고정지출 {format_won(fixed)} - 비상금 {format_won(emergency)}")
    st.caption(f"{result['구분']} · 관측 {result['관측일수']}일 · 위험은 예상 여유금액이 음수면 ‘높음’, 비상금의 20% 또는 이틀 소비보다 적으면 ‘주의’입니다.")
    with st.expander("계산 근거와 한계"):
        st.write(result["계산식"])
        st.write("최근 28일 소비 속도가 다음 수입일까지 유지된다는 가정이며 확정 금액이 아닙니다.")

elif page == PAGES[3]:
    st.subheader("SpendWise Decision Lab · 소비 선택 실험실")
    st.info("같은 관측 기준선에서 A/B/C 선택을 비교하는 교육용 조건부 실험입니다. 실제 미래나 절약 효과를 보장하지 않습니다.")
    tab_lab, tab_worlds, tab_single, tab_detail = st.tabs(["A/B/C 실험", "기존 세계", "구매 비교", "세부 계획"])
    base = st.session_state.survival or survival_forecast(frame, 500_000, date.today() + timedelta(days=30), 100_000, 100_000)
    with tab_lab:
        st.markdown("#### 동일 기준선에서 선택 조건 비교")
        st.caption("A는 관측 패턴 유지, B와 C는 사용자가 정한 카테고리 감축률과 생활 만족 가정을 적용합니다.")
        dl1, dl2, dl3 = st.columns(3)
        lab_budget = dl1.number_input("공통 월 소비 예산", 0, 1_000_000_000, 750_000, 10_000, key="integrated_monthly_budget")
        lab_days = dl2.number_input("실험 기간(일)", 1, 90, 30, 1, key="lab_days")
        lab_goal = dl3.number_input("저축 목표", 0, 100_000_000, 200_000, 10_000, key="lab_goal")
        dl4, dl5 = st.columns(2)
        lab_fixed = dl4.number_input("예정 필수지출", 0, 1_000_000_000, 0, 10_000, key="integrated_required")
        lab_emergency = dl5.number_input("보호할 예비비", 0, 1_000_000_000, 50_000, 10_000, key="integrated_reserve")

        available_categories = sorted(frame.loc[frame["소비포함여부"], "소비카테고리"].fillna("기타").replace("", "기타").astype(str).unique())
        linked_category = st.session_state.get("price_insight_category")
        default_b = linked_category if linked_category in available_categories else ("카페" if "카페" in available_categories else available_categories[0])
        default_c = [item for item in ("카페", "쇼핑") if item in available_categories] or available_categories[:2]
        b1, b2, b3 = st.columns(3)
        b_category = b1.selectbox("B · 조정 카테고리", available_categories, index=available_categories.index(default_b), key="lab_b_category")
        b_rate = b2.slider("B · 감축 가정", min_value=0, max_value=80, step=5, key="lab_b_rate") / 100
        b_satisfaction = b3.slider("B · 생활 만족 가정", -10, 10, -2, 1, key="lab_b_satisfaction", help="예측값이 아니라 사용자가 정하는 교육용 비교 조건입니다.")
        c1, c2, c3 = st.columns(3)
        c_categories = c1.multiselect("C · 함께 조정할 카테고리", available_categories, default=default_c, key="lab_c_categories")
        c_rate = c2.slider("C · 공통 감축 가정", 0, 80, 40, 5, key="lab_c_rate") / 100
        c_satisfaction = c3.slider("C · 생활 만족 가정", -10, 10, -4, 1, key="lab_c_satisfaction", help="실제 심리 점수나 예측값이 아닙니다.")
        with st.expander("일정 예산 미니 캘린더 · 선택", expanded=False):
            st.caption("등록한 일정은 계획 금액이며 거래내역이나 게임 원장에 결제로 추가하지 않습니다. Decision Lab에 반영할 때만 추가 비용으로 한 번 계산합니다.")
            sc1, sc2, sc3 = st.columns([1, 1.5, 1])
            schedule_date = sc1.date_input("날짜", value=date.today() + timedelta(days=7), key="schedule_date")
            schedule_title = sc2.text_input("일정명", max_chars=60, key="schedule_title")
            schedule_amount = sc3.number_input("예상 지출", 0, 100_000_000, 0, 5_000, key="schedule_amount")
            if st.button("일정 추가", key="schedule_add", disabled=not schedule_title.strip()):
                try:
                    st.session_state.schedule_budget_items = add_schedule(st.session_state.schedule_budget_items, schedule_date, schedule_title, schedule_amount)
                    st.rerun()
                except ScheduleBudgetError as exc:
                    st.error(str(exc))
            if st.session_state.schedule_budget_items:
                st.dataframe(pd.DataFrame(public_schedule_table(st.session_state.schedule_budget_items)), hide_index=True, width="stretch")
                for item in st.session_state.schedule_budget_items:
                    left, right = st.columns([4, 1])
                    left.caption(f"{item['날짜']} · {item['일정명']} · {format_won(item['예상지출'])}")
                    if right.button("삭제", key=f"schedule_remove_{item['id']}"):
                        st.session_state.schedule_budget_items = remove_schedule(st.session_state.schedule_budget_items, item["id"])
                        st.rerun()
                planned_total = schedule_total(st.session_state.schedule_budget_items)
                st.metric("등록 일정 예상 합계", format_won(planned_total))
                if st.button("일정 합계를 C 추가 비용에 반영", key="schedule_apply"):
                    st.session_state.lab_c_extra = planned_total
                    st.rerun()
            else:
                st.info("등록된 일정이 없습니다. 일정 예산은 선택 기능입니다.")
        c_extra = st.number_input(
            "C · 예정된 추가 일정 비용",
            min_value=0,
            max_value=10_000_000,
            step=10_000,
            key="lab_c_extra",
        )
        lab_scenarios = [
            {"name": "A · 현재 패턴 유지"},
            {"name": f"B · {b_category} 조정", "reductions": {b_category: b_rate}, "satisfaction_delta": b_satisfaction},
            {"name": "C · 복합 선택", "reductions": {category: c_rate for category in c_categories}, "extra_spend": c_extra, "satisfaction_delta": c_satisfaction},
        ]
        decision_result = compare_decisions(frame, lab_budget, lab_days, lab_fixed, lab_emergency, lab_goal, lab_scenarios)
        st.session_state.decision_lab_result = decision_result
        decision_summary = decision_result["summary"]
        baseline_row = decision_summary.iloc[0]
        best_row = decision_summary.sort_values("가상예산잔액", ascending=False).iloc[0]
        dm1, dm2, dm3, dm4 = st.columns(4)
        dm1.metric("동일 관측 기준선", format_won(decision_result["evidence"]["관측소비기준선"]))
        dm2.metric("비교한 선택", f"{len(decision_summary)}개")
        dm3.metric("가장 높은 가상 잔액", format_won(best_row["가상예산잔액"]))
        dm4.metric("데이터 판정", decision_result["evidence"]["데이터판정"])
        if decision_result["evidence"]["데이터판정"] != "기본 비교 가능":
            st.warning(f"자료가 적어 결과를 제한적으로 해석해야 합니다. {decision_result['evidence']['판정기준']}")
        lab_chart_data = decision_summary.melt(
            id_vars="시나리오",
            value_vars=["예상시뮬레이션지출", "가상예산잔액"],
            var_name="항목",
            value_name="금액",
        )
        lab_chart = px.bar(lab_chart_data, x="시나리오", y="금액", color="항목", barmode="group", title="A/B/C 지출과 잔액 비교")
        lab_chart.update_yaxes(title="금액(원)", tickformat=",")
        lab_chart.update_xaxes(title="선택")
        st.plotly_chart(lab_chart, width="stretch")
        st.dataframe(decision_summary, hide_index=True, width="stretch")
        if any(decision_summary["필수지출유지"] != "유지 가정"):
            st.warning("필수 후보 카테고리의 감축 요청은 절감액 계산에서 제외했습니다. 금액 감소만으로 더 좋은 선택이라고 판단하지 않습니다.")
        st.caption(f"A 대비 최고 잔액 선택의 차이: {format_won(best_row['가상예산잔액'] - baseline_row['가상예산잔액'])} · 만족 변화는 사용자가 입력한 가정입니다.")
        with st.expander("계산 근거·데이터 품질·한계", expanded=True):
            evidence = decision_result["evidence"]
            st.write(f"관측 기간 {evidence['관측시작일']} ~ {evidence['관측종료일']} · {evidence['관측일수']}일 · 전체 {evidence['전체거래수']}건 중 소비 포함 {evidence['소비포함거래수']}건")
            st.write(f"분석 제외 {evidence['분석제외거래수']}건 · 확인 필요 {evidence['확인필요거래수']}건 · 판정 기준: {evidence['판정기준']}")
            st.dataframe(decision_result["category_basis"], hide_index=True, width="stretch")
            for assumption in decision_result["assumptions"]:
                st.write(f"- {assumption}")
        report_col, challenge_col = st.columns(2)
        report_col.download_button(
            "소비 실험 Markdown 보고서",
            data=build_decision_lab_report(decision_result),
            file_name="spendwise-decision-lab.md",
            mime="text/markdown",
            width="stretch",
        )
        if challenge_col.button("이 기준으로 개인 맞춤 챌린지", width="stretch"):
            st.session_state.game_mode_choice = "personalized"
            st.session_state.game_state = None
            st.session_state.next_page = PAGES[4]
            st.rerun()

        with st.expander("고급 가정 범위 · 기본값을 먼저 사용해도 됩니다", expanded=False):
            review_levels = st.multiselect(
                "확인 필요 거래를 소비로 포함하는 비율(%)", [0, 50, 100], default=[0, 50, 100],
                key="reliability_review_levels",
            )
            ra1, ra2, ra3 = st.columns(3)
            cpi_range = ra1.slider("CPI 가정 변화(±%)", 0, 10, 2, 1, key="reliability_cpi_range")
            optional_range = ra2.slider("비필수 소비 변동(±%)", 0, 30, 10, 5, key="reliability_optional_range")
            schedule_range = ra3.slider("일정 비용 변동(±%)", 0, 50, 20, 5, key="reliability_schedule_range")
            st.caption("범위의 양 끝과 현재값을 계산합니다. 데이터에 없는 확률·수입·거래를 생성하지 않습니다.")
        review_rates = tuple(level / 100 for level in sorted(review_levels)) or (0.0,)
        def symmetric_grid(percent: int) -> tuple[float, ...]:
            value = percent / 100
            return (-value, 0.0, value) if value else (0.0,)
        cpi_grid = symmetric_grid(cpi_range)
        optional_grid = symmetric_grid(optional_range)
        schedule_grid = symmetric_grid(schedule_range)
        combination_count = len(review_rates) * len(cpi_grid) * len(optional_grid) * len(schedule_grid)
        reliability_signature = (
            float(lab_budget), int(lab_days), float(lab_fixed), float(lab_emergency), float(lab_goal),
            tuple((item["name"], tuple(sorted(item.get("reductions", {}).items())), float(item.get("extra_spend", 0))) for item in lab_scenarios),
            len(frame), float(frame["출금액"].sum()), int(frame["표준거래유형"].eq("확인 필요").sum()),
            review_rates, cpi_grid, optional_grid, schedule_grid,
        )
        st.markdown("#### Decision Reliability Map · 가정이 바뀌어도 결론이 유지되는가")
        st.caption("확인 필요 거래, CPI·비필수 소비·일정 비용 가정을 결정론적 격자로 바꿔 결과 범위와 순위 변경을 확인합니다. 확률이나 신뢰구간은 아닙니다.")
        if st.button(f"{combination_count}개 가정 조합 검증", key="decision_reliability_run", type="secondary"):
            with st.spinner("같은 원본을 변경하지 않고 가정 민감도를 계산합니다…"):
                st.session_state.decision_reliability_result = analyze_decision_reliability(
                    frame, lab_budget, lab_days, lab_fixed, lab_emergency, lab_goal, lab_scenarios,
                    review_rates=review_rates, cpi_deltas=cpi_grid,
                    optional_variations=optional_grid, schedule_variations=schedule_grid,
                )
                st.session_state.decision_reliability_signature = reliability_signature
        reliability_result = st.session_state.get("decision_reliability_result")
        if reliability_result is not None and st.session_state.get("decision_reliability_signature") == reliability_signature:
            if reliability_result["rank_reversal"]:
                st.warning("가정 범위에 따라 최고 가상 잔액 시나리오가 바뀝니다. 단일 추천보다 범위와 조건을 함께 확인하세요.")
            else:
                st.success("검증한 가정 범위에서는 최고 가상 잔액 시나리오의 순위가 유지됐습니다. 범위 밖까지 보장하는 결과는 아닙니다.")
            st.dataframe(reliability_result["ranges"], hide_index=True, width="stretch")
            sensitivity_chart = px.bar(
                reliability_result["sensitivity"], y="가정", x="평균잔액영향범위", orientation="h",
                title="가정별 평균 가상 잔액 영향 범위",
            )
            sensitivity_chart.update_xaxes(title="영향 범위(원)", tickformat=",")
            sensitivity_chart.update_yaxes(title="가정")
            st.plotly_chart(sensitivity_chart, width="stretch")
            rm1, rm2 = st.columns(2)
            rm1.dataframe(reliability_result["sensitivity"], hide_index=True, width="stretch")
            rm2.dataframe(reliability_result["thresholds"], hide_index=True, width="stretch")
            with st.expander("Evidence Passport · 입력 근거와 한계", expanded=True):
                for key, value in reliability_result["passport"].items():
                    st.write(f"- {key}: {value}")
            st.download_button(
                "Decision Evidence Passport 다운로드",
                data=build_reliability_report(reliability_result),
                file_name="spendwise-decision-evidence-passport.md",
                mime="text/markdown",
                width="stretch",
            )
        elif reliability_result is not None:
            st.info("Decision Lab 조건이 바뀌었습니다. 현재 조건으로 Reliability Map을 다시 계산하세요.")
    with tab_worlds:
        st.markdown("#### 기존 머니 멀티버스")
        m1, m2, m3, m4 = st.columns(4)
        start_balance = m1.number_input("현재 생활비", 0, 100_000_000, 500_000, 10_000, key="mv_balance")
        horizon = m2.number_input("다음 수입일까지", 1, 90, 30, 1, key="mv_days")
        mv_fixed = m3.number_input("예정 필수지출", 0, 100_000_000, 100_000, 10_000, key="mv_fixed")
        mv_emergency = m4.number_input("보호할 비상금", 0, 100_000_000, 100_000, 10_000, key="mv_emergency")
        st.caption(f"입력 확인: 생활비 {format_won(start_balance)} · 필수지출 {format_won(mv_fixed)} · 비상금 {format_won(mv_emergency)}")
        coffee_cut = st.slider("세계 B 카페 지출 감소", 0, 80, step=5, key="mv_coffee") / 100
        shopping_cut = st.slider("세계 C 쇼핑 지출 감소", 0, 80, 30, 5, key="mv_shopping") / 100
        shock = st.number_input("세계 D 갑작스러운 추가 지출", 0, 10_000_000, 150_000, 10_000, key="mv_shock")
        worlds = [
            {"name": "세계 A · 현재 습관"},
            {"name": "세계 B · 카페 조절", "reductions": {"카페": coffee_cut}},
            {"name": "세계 C · 카페+쇼핑 조절", "reductions": {"카페": coffee_cut, "쇼핑": shopping_cut}},
            {"name": "세계 D · 갑작스러운 지출", "extra_spend": shock},
        ]
        timeline, world_summary = project_multiverse(frame, start_balance, horizon, mv_fixed, mv_emergency, worlds)
        st.session_state.multiverse_summary = world_summary.to_dict("records")
        chart = px.line(timeline, x="날짜", y="예상잔액", color="시나리오", title="날짜별 예상 생활비 변화", custom_data=["구분"])
        chart.update_yaxes(title="예상 잔액(원)", tickformat=",")
        chart.update_xaxes(title="날짜", tickformat="%-m월 %-d일", nticks=8)
        chart.update_traces(hovertemplate="%{x|%Y년 %m월 %d일}<br>%{y:,.0f}원<br>%{customdata[0]}<extra>%{fullData.name}</extra>")
        st.plotly_chart(chart, width="stretch")
        st.dataframe(world_summary, hide_index=True, width="stretch")
        best = world_summary.sort_values("다음수입일예상잔액", ascending=False).iloc[0]
        a, b, c = st.columns(3)
        a.metric("가장 높은 예상 잔액", format_won(best["다음수입일예상잔액"]))
        b.metric("해당 미래", best["시나리오"])
        c.metric("순효과", format_won(best["순효과"]))
        with st.expander("계산 근거"):
            st.write("최근 최대 28일 일평균 소비에 카테고리별 감축률을 적용하고, 고정지출과 추가 지출은 한 번만 차감했습니다.")
            st.write("관측 이력이 짧을수록 미래 범위의 불확실성이 크며 확률이나 정확도를 주장하지 않습니다.")
    with tab_single:
        price = st.number_input("구매하려는 물건 가격", 0, 10_000_000, 70_000, 10_000, key="purchase_price")
        cut = st.number_input("대신 줄일 선택지출", 0, 10_000_000, 30_000, 10_000, key="discretionary_cut")
        options = compare_purchase_options(base, price, cut)
        st.dataframe(options, hide_index=True, width="stretch")
        v1, v2, v3, v4 = st.columns(4)
        visits_before = v1.number_input("현재 주간 방문", 0, 30, 4, 1, key="visits_before")
        visits_after = v2.number_input("변경 후 주간 방문", 0, 30, 2, 1, key="visits_after")
        average_price = v3.number_input("1회 평균금액", 0, 100_000, 4_000, 500, key="average_price")
        weeks = v4.number_input("기간(주)", 1, 52, 4, 1, key="scenario_weeks")
        st.metric("방문 횟수 변경 예상 절감액", format_won(visit_reduction_savings(visits_before, visits_after, average_price, weeks)))
    with tab_detail:
        scenario_name = st.text_input("시나리오 이름", "나의 조정 계획", key="scenario_name")
        coffee = st.slider("카페 감축률", 0, 100, 20, 5, key="coffee_rate") / 100
        food = st.slider("식비 감축률", 0, 100, 20, 5, key="food_rate") / 100
        x1, x2 = st.columns(2)
        dinner = x1.number_input("추가 회식비", 0, 10_000_000, 30_000, 10_000, key="dinner_extra")
        transport = x2.number_input("추가 교통비", 0, 10_000_000, 10_000, 5_000, key="transport_extra")
        comparison = compare_scenarios(frame, 1_000_000, 0, [{"name": "현재 소비 유지"}, {"name": scenario_name, "reductions": {"카페": coffee, "식비": food}, "extra_spend": dinner + transport}])
        st.session_state.simulation = comparison.iloc[1].to_dict()
        changed = comparison.iloc[1]
        s1, s2, s3 = st.columns(3)
        s1.metric("지출 감소 총액", format_won(changed["총절감액"]))
        s2.metric("새로 추가한 지출", format_won(changed["추가지출"]))
        s3.metric("최종 순절감액", format_won(changed["순절감액"]))
        st.dataframe(comparison, hide_index=True, width="stretch")
    st.button("시나리오 입력 초기화", on_click=reset_scenario_inputs)

elif page == PAGES[4]:
    render_choice_game(frame)

elif page == PAGES[5]:
    render_planner_page(frame)

elif page == PAGES[6]:
    render_coaching_report_page(frame)

elif page == "__legacy_value_lab__":
    st.subheader("소비 가치 연구소")
    st.info("만족도와 목적은 거래내역으로 추측하지 않습니다. 사용자가 직접 평가한 기록만 현재 세션에서 분석합니다.")
    spend = frame[(frame["소비포함여부"]) & (frame["출금액"] > 0)].tail(40).copy()
    spend["거래키"] = spend.apply(transaction_key, axis=1)
    labels = {row["거래키"]: f"{row['거래일시']:%m월 %d일} · {row['소비카테고리']} · {format_won(row['출금액'])}" for _, row in spend.iterrows()}
    selected_key = st.selectbox("평가할 소비", list(labels), format_func=lambda key: labels[key])
    q1, q2, q3 = st.columns(3)
    satisfaction = q1.slider("소비 만족도", 1, 5, 3)
    purpose = q2.selectbox("소비 목적", ["필수생활", "경험", "취미", "편의", "선물", "기타"])
    repurchase = q3.radio("다시 소비할 의향", ["있음", "없음", "미정"], horizontal=True)
    keep = st.checkbox("이 소비는 유지하고 싶습니다")
    memo = st.text_input("개인 메모(선택, AI에 전달하지 않음)", max_chars=200)
    if st.button("가치 평가 기록", type="primary"):
        st.session_state.value_records = upsert_value_record(st.session_state.value_records, selected_key, satisfaction, purpose, repurchase, keep, memo)
        st.success("현재 세션에 기록했습니다.")
    value_result = analyze_values(frame, st.session_state.value_records)
    v1, v2 = st.columns(2)
    v1.metric("평가한 소비", f"{value_result['응답수']}건")
    v2.metric("해석 상태", "자료 더 필요" if value_result["판단보류"] else "개인 패턴 참고 가능")
    if value_result["판단보류"]:
        st.warning("평가가 5건 미만이므로 일반화하지 않습니다. 개별 기록만 확인하세요.")
    if not value_result["목적별"].empty:
        st.plotly_chart(px.bar(value_result["목적별"], x="소비목적", y="평균만족도", title="소비 목적별 평균 만족도", range_y=[0, 5]), width="stretch")
        st.dataframe(value_result["목적별"], hide_index=True, width="stretch")
        with st.expander("만족도가 높은 소비와 조정 검토 후보"):
            st.write("적은 금액/높은 만족을 자동으로 가치 있다고 확정하지 않으며 필수생활은 낮은 만족이어도 감축 후보에서 제외합니다.")
            st.dataframe(safe_preview(value_result["높은만족"][["거래일시", "거래내용", "출금액", "만족도", "소비목적", "유지희망"]]), hide_index=True)

elif page == "__legacy_ai_coach__":
    st.subheader("목표 기반 AI 소비 코치")
    goal = st.selectbox("현재 우선순위", ["생활비 유지", "저축 우선", "여행 경비 마련", "식비·교통비 유지"])
    protected = st.multiselect("줄이지 않고 유지할 항목", CATEGORIES[:-1], default=["교통"])
    mode = st.radio("피드백 방식", ["규칙 기반 (기본)", "로컬 Qwen3-4B · Ollama (선택)", "외부 OpenAI GPT (선택)"])
    scenario_context = st.session_state.simulation or ({"머니멀티버스": st.session_state.multiverse_summary} if st.session_state.multiverse_summary else None)
    output = ""
    if mode.startswith("규칙"):
        output = rule_based_feedback(frame, scenario_context, goal, protected, st.session_state.survival)
        st.success("규칙 기반 코치 · 금융 원문을 외부로 전송하지 않습니다.")
    elif mode.startswith("로컬") and st.button("로컬 모델로 생성"):
        try:
            output = ollama_feedback(frame, scenario_context, st.session_state.survival, goal, protected)
            st.success("로컬 Ollama · 거래 원문이 아닌 집계 통계만 전달했습니다.")
        except Exception:
            st.error("로컬 Ollama에 연결하지 못해 규칙 기반 결과로 안전하게 대체했습니다.")
            output = rule_based_feedback(frame, scenario_context, goal, protected, st.session_state.survival)
    elif mode.startswith("외부"):
        st.warning("API 키는 Windows 사용자 환경변수 OPENAI_API_KEY에서만 읽으며 화면·파일·로그·보고서에 저장하지 않습니다. 아래 집계만 OpenAI로 전송됩니다.")
        external_payload = coaching_payload(frame, goal, protected)
        with st.expander("OpenAI로 전송할 비식별 집계 확인", expanded=True):
            st.json(external_payload)
        external_config = api_configuration()
        if external_config["key_present"]:
            st.success("OPENAI_API_KEY 환경변수가 감지되었습니다. 키 값은 표시하지 않습니다.")
        else:
            st.info("OPENAI_API_KEY 환경변수가 없습니다. 규칙 기반 코칭은 계속 사용할 수 있습니다.")
        external_model = st.text_input(
            "OpenAI 모델 이름",
            value=external_config["configured_model"],
            placeholder="OpenAI Platform 프로젝트에서 사용 가능한 모델명을 입력",
            key="team_external_ai_model",
        )
        external_consent = st.checkbox("표시된 집계를 OpenAI API로 전송하고 API 사용량·요금 발생 가능성에 동의합니다", key="team_external_ai_consent")
        if st.button("OpenAI GPT로 소비 코칭 생성", disabled=not (external_config["key_present"] and external_model and external_consent), key="coach_external_ai_request"):
            try:
                st.session_state["team_external_ai_result"] = request_external_coach(
                    external_model, external_payload, consent=external_consent,
                )
            except ExternalAIError as exc:
                st.error(str(exc))
        output = st.session_state.get("team_external_ai_result", "")
        if output:
            st.success("외부 OpenAI GPT 응답 · 비식별 집계만 전송")
    if output:
        parts = [part.strip() for part in output.split("\n\n") if part.strip()]
        st.markdown("#### 한눈에 보는 추천")
        st.info(parts[0])
        labels = ["발견한 패턴", "분석 근거", "목표와 상황", "추천 행동", "예상 효과", "가정과 한계"]
        for index, part in enumerate(parts):
            with st.expander(labels[index] if index < len(labels) else f"상세 {index + 1}", expanded=index in (1, 3)):
                st.write(part)

    if st.session_state.get("schedule_budget_items"):
        st.markdown("#### 일정 플래너에서 연결된 예산 설명")
        st.caption("아래 금액은 현재 세션의 일정과 사용자가 입력한 예산에 근거한 로컬 규칙 설명이며, 위 로컬 Qwen 응답에 자동 입력되지는 않습니다.")
        try:
            plan = build_month_plan(
                frame, st.session_state.schedule_budget_items,
                month=st.session_state.get("integrated_month") or date.today().strftime("%Y-%m"),
                as_of=date.today(),
                monthly_budget=st.session_state.get("integrated_monthly_budget", 750_000),
                available_balance=(st.session_state.get("integrated_balance", 750_000) if st.session_state.get("integrated_use_balance") else None),
                required_spending=st.session_state.get("integrated_required", 0),
                reserve=st.session_state.get("integrated_reserve", 50_000),
            )
            for note in build_local_advice(plan, frame):
                st.write("• " + note)
        except ValueError:
            st.warning("일정 예산 입력을 확인해 주세요.")

    if st.button("추천 조건을 머니 멀티버스에서 확인"):
        st.session_state.next_page = PAGES[3]
        st.session_state.mv_coffee = 20
        st.rerun()

elif page == "__legacy_recurring__":
    st.subheader("반복 지출 관리")
    recurring = detect_recurring(frame, st.session_state.recurring_excluded)
    if recurring.empty:
        st.write("월간 반복 결제 후보를 찾지 못했습니다.")
    else:
        st.dataframe(safe_preview(recurring), hide_index=True, width="stretch")
        exclude = st.multiselect("반복 후보에서 제외", recurring["거래내용"].tolist())
        if st.button("선택 후보 제외"):
            st.session_state.recurring_excluded = set(st.session_state.recurring_excluded) | set(exclude)
            st.rerun()
    st.caption("다음 결제일은 3회 이상 패턴에서만 계산한 추정값입니다. 실제 구독 여부는 사용자가 확인해야 합니다.")

elif page == "__removed_30_day_challenge__":
    st.subheader("30일 생활비 챌린지")
    st.info("실제 금융 예측이 아닌 교육용 선택 게임입니다. 만족도 변화는 게임 규칙이며 실제 심리 상태를 뜻하지 않습니다.")
    st.caption("연결 흐름: 소비 분석의 카테고리 집계 → Decision Lab 선택 비교 → 개인 맞춤 게임 결과")
    if st.session_state.game_state is None:
        st.markdown("#### \ucc4c\ub9b0\uc9c0 \ubaa8\ub4dc \uc120\ud0dd")

        if st.session_state.get("game_mode_choice") not in ("quick", "full", "personalized"):
            st.session_state.game_mode_choice = "quick"

        mode_col1, mode_col2, mode_col3 = st.columns(3)

        with mode_col1:
            with st.container(border=True):
                st.markdown("**\ube60\ub978 \uccb4\ud5d8 \u00b7 5\uac1c \uc774\ubca4\ud2b8**")
                st.caption("\ubc1c\ud45c\uc640 \uae30\ub2a5 \ud655\uc778\uc5d0 \uc801\ud569")

                if st.button(
                    "\uc120\ud0dd\ub428"
                    if st.session_state.game_mode_choice == "quick"
                    else "\uc774 \ubaa8\ub4dc \uc120\ud0dd",
                    key="game_mode_quick_btn",
                    type="primary"
                    if st.session_state.game_mode_choice == "quick"
                    else "secondary",
                    width="stretch",
                ):
                    st.session_state.game_mode_choice = "quick"
                    st.rerun()

        with mode_col2:
            with st.container(border=True):
                st.markdown("**\uc804\uccb4 \ucc4c\ub9b0\uc9c0 \u00b7 24\uac1c \uc774\ubca4\ud2b8**")
                st.caption(
                    "\ub2e4\uc591\ud55c \uc0c1\ud669\uc5d0\uc11c "
                    "\uc120\ud0dd \uacbd\ud5a5\uc744 \uc0b4\ud3b4\ubcf4\ub294 "
                    "\uad50\uc721\uc6a9 \ubaa8\ub4dc"
                )

                if st.button(
                    "\uc120\ud0dd\ub428"
                    if st.session_state.game_mode_choice == "full"
                    else "\uc774 \ubaa8\ub4dc \uc120\ud0dd",
                    key="game_mode_full_btn",
                    type="primary"
                    if st.session_state.game_mode_choice == "full"
                    else "secondary",
                    width="stretch",
                ):
                    st.session_state.game_mode_choice = "full"
                    st.rerun()

        with mode_col3:
            with st.container(border=True):
                st.markdown("**개인 맞춤 · 최대 5개 이벤트**")
                st.caption("거래명 없이 카테고리 집계와 중앙값만 반영")
                if st.button(
                    "선택됨" if st.session_state.game_mode_choice == "personalized" else "이 모드 선택",
                    key="game_mode_personalized_btn",
                    type="primary" if st.session_state.game_mode_choice == "personalized" else "secondary",
                    width="stretch",
                ):
                    st.session_state.game_mode_choice = "personalized"
                    st.rerun()

        st.caption(
            "\ud604\uc7ac \uc120\ud0dd: "
            + (
                {"quick": "빠른 체험 (5개)", "full": "전체 챌린지 (24개)", "personalized": "개인 맞춤 (최대 5개)"}[st.session_state.game_mode_choice]
            )
        )
        personalized_plan = None
        if st.session_state.game_mode_choice == "personalized":
            if frame is None:
                st.warning("개인 맞춤 모드는 거래 집계가 필요합니다. 개인정보 없는 가상 데이터로 바로 체험할 수 있습니다.")
                if st.button("가상 데이터로 맞춤 체험 준비", width="stretch"):
                    st.session_state.transactions = load_synthetic_demo("카카오뱅크")
                    st.session_state.source_label = "가상 카카오뱅크 데이터"
                    st.session_state.source_kind = "가상 데이터"
                    st.rerun()
            else:
                personalized_plan = build_personalized_plan(frame)
                plan_quality = personalized_plan["품질"]
                p1, p2, p3 = st.columns(3)
                p1.metric("관측 기간", f"{plan_quality['분석기간일']}일")
                p2.metric("월간 관측 기준", format_won(personalized_plan["월간관측기준"]))
                p3.metric("개인화 상태", plan_quality["데이터상태"])
                st.warning(personalized_plan["주의"])
                if personalized_plan["카테고리기준"]:
                    category_baseline = pd.DataFrame(personalized_plan["카테고리기준"])[
                        ["카테고리", "월간환산기준", "거래중앙값", "거래수", "소비비중", "필수후보"]
                    ]
                    st.dataframe(category_baseline, hide_index=True, width="stretch")
        g1, g2, g3 = st.columns(3)
        game_budget = g1.number_input("가상 시작 생활비", 0, 10_000_000, 500_000, 10_000)
        game_essential = g2.number_input("예정 필수지출", 0, 10_000_000, 120_000, 10_000)
        game_goal = g3.number_input("저축 목표", 0, 10_000_000, 100_000, 10_000)
        can_start = st.session_state.game_mode_choice != "personalized" or bool(personalized_plan and personalized_plan.get("이벤트"))
        if st.button("챌린지 시작", type="primary", disabled=not can_start):
            if st.session_state.game_mode_choice == "personalized":
                st.session_state.game_state = start_personalized_challenge(personalized_plan, game_budget, game_essential, game_goal)
            else:
                st.session_state.game_state = start_game_with_mode(game_budget, 30, game_essential, game_goal, mode=st.session_state.game_mode_choice)
            st.rerun()
    else:
        state = st.session_state.game_state
        a, b, c = st.columns(3)
        a.metric("가상 잔액", format_won(state["잔액"]))
        b.metric("게임 만족도", f"{state['생활만족도']}점")
        c.metric("진행", f"{state['이벤트번호']}/{len(game_events(state))}")
        if st.button("챌린지 중단 · 모드 다시 선택", key="game_restart_top", width="stretch"):
            st.session_state.game_state = None
            st.rerun()
        receipt = state.get("최근결과")
        if receipt:
            st.markdown(
                '<div class="sw-receipt"><span class="sw-receipt-kicker">CHOICE RECEIPT · 소비 결정 결과</span>'
                f'<strong>{receipt["이벤트"]} · {receipt["선택"]}</strong>'
                f'<div class="sw-receipt-grid"><span>지출 <b>{format_won(receipt["지출금액"])}</b></span>'
                f'<span>만족도 <b>{receipt["만족도변화"]:+d}점</b></span>'
                f'<span>가상 잔액 <b>{format_won(receipt["결과잔액"])}</b></span>'
                f'<span>선택 유형 <b>{receipt["선택유형"]}</b></span></div>'
                f'<p>가장 비용이 큰 대안보다 {format_won(receipt["가장비싼선택대비"])} 낮은 선택입니다. {receipt["주의"]}</p></div>',
                unsafe_allow_html=True,
            )
            with st.expander("방금 선택하지 않은 대안 비교"):
                st.dataframe(pd.DataFrame(receipt["대안"]), hide_index=True, width="stretch")
        if not state["완료"]:
            event = game_events(state)[state["이벤트번호"]]
            st.markdown(f"#### 이벤트 · {event['title']}")
            if event.get("essential"):
                st.warning("필수생활 이벤트입니다. 비용을 피하는 선택에 단순 보상을 주지 않습니다.")
            options = list(event["choices"].items())
            details = event.get("details", [])
            event_index = int(state["\uC774\uBCA4\uD2B8\uBC88\uD638"])

            for row_start in range(0, len(options), 2):
                columns = st.columns(2)

                for offset, column in enumerate(columns):
                    position = row_start + offset

                    if position >= len(options):
                        continue

                    label, (money_change, satisfaction_change) = options[position]

                    with column:
                        with st.container(border=True):
                            st.markdown(f"**{position + 1}. {label}**")

                            if position < len(details):
                                st.caption(details[position])

                            st.write(
                                f"\uC608\uC0C1 \uC794\uC561 \uBCC0\uD654: {format_won(money_change)}"
                            )

                            st.write(
                                f"\uB9CC\uC871\uB3C4 \uBCC0\uD654: {satisfaction_change:+d}\uC810"
                            )

                            if st.button(
                                "\uC120\uD0DD\uD558\uAE30",
                                key=f"game_card_{event_index}_{position}",
                                width="stretch",
                            ):
                                st.session_state.game_state = apply_choice(
                                    state, label
                                )
                                st.rerun()

        else:
            result = game_result(state)
            st.success("챌린지를 완료했습니다.")
            st.markdown("#### \uBAA9\uD45C \uB2EC\uC131 \uACB0\uACFC")

            goal_items = [
                ("\uC608\uC0B0 \uC548\uC815", "\uC608\uC0B0\uC548\uC815"),
                ("\uC800\uCD95 \uBAA9\uD45C", "\uC800\uCD95\uBAA9\uD45C\uB2EC\uC131"),
                ("\uB9CC\uC871\uB3C4 \uBAA9\uD45C", "\uB9CC\uC871\uB3C4\uBAA9\uD45C\uB2EC\uC131"),
            ]

            for column, (label, key) in zip(st.columns(3), goal_items):
                with column:
                    st.metric(
                        label,
                        "\uB2EC\uC131" if result[key] else "\uBBF8\uB2EC\uC131",
                    )

            st.caption(result["\uAC8C\uC784\uADDC\uCE59"])

            if state.get("_game_mode") == "personalized":
                personalized_result = personalized_challenge_result(state)
                st.markdown("#### 관측 기준선과 게임 결과 비교")
                pr1, pr2, pr3 = st.columns(3)
                pr1.metric("이벤트 관측 기준", format_won(personalized_result["이벤트관측기준"]))
                pr2.metric("게임 선택 지출", format_won(personalized_result["게임선택지출"]))
                pr3.metric("시뮬레이션 차이", format_won(personalized_result["시뮬레이션차이"]))
                st.info(personalized_result["피드백"])
                st.caption(personalized_result["주의"])
                st.dataframe(pd.DataFrame(personalized_result["카테고리결과"]), hide_index=True, width="stretch")
                if frame is not None:
                    st.download_button(
                        "챌린지 결과 포함 Markdown 보고서",
                        data=build_markdown_report(frame, state),
                        file_name="spendwise-challenge-report.md",
                        mime="text/markdown",
                        width="stretch",
                    )

            analysis = analyze_game_choices(state)

            st.markdown(
                "#### \uB098\uC758 \uAC8C\uC784 \uC18D \uC18C\uBE44 \uC131\uD5A5"
            )
            st.caption(analysis["\uC8FC\uC758"])

            st.metric(
                "\uAC8C\uC784 \uC120\uD0DD \uC9C0\uCD9C \uD569\uACC4",
                format_won(analysis["\uC120\uD0DD\uC9C0\uCD9C\uD569\uACC4"]),
            )

            for name, indicator in analysis["\uC9C0\uD45C"].items():
                score = indicator["\uC810\uC218"]
                count = indicator["\uD3C9\uAC00\uC774\uBCA4\uD2B8\uC218"]

                if score is None:
                    st.write(
                        f"**{name}** - "
                        "\uD3C9\uAC00 \uB300\uC0C1 "
                        "\uC774\uBCA4\uD2B8 \uC5C6\uC74C"
                    )
                else:
                    st.write(
                        f"**{name}** | {score:.1f}/100 "
                        f"({count}\uAC1C \uC774\uBCA4\uD2B8)"
                    )
                    st.progress(
                        max(0, min(100, int(round(score))))
                    )

                st.caption(indicator["\uC124\uBA85"])

        if state["\uC644\uB8CC"]:
            feedback = summarize_game_choices(state)

            st.markdown("#### \uB098\uC758 \uC120\uD0DD \uB3CC\uC544\uBCF4\uAE30")

            summary_columns = st.columns(2)
            summary_items = [
                (
                    "\uC0C1\uB300\uC801\uC73C\uB85C \uB192\uC740 \uD3C9\uAC00 \uC9C0\uD45C",
                    feedback["\uB300\uD45C\uC9C0\uD45C"],
                ),
                (
                    "\uC810\uAC80\uD574 \uBCFC \uC9C0\uD45C",
                    feedback["\uBCF4\uC644\uC9C0\uD45C"],
                ),
            ]

            for column, (heading, indicator) in zip(
                summary_columns, summary_items
            ):
                with column:
                    with st.container(border=True):
                        st.caption(heading)

                        if indicator is None:
                            st.write("\uD3C9\uAC00 \uAC00\uB2A5\uD55C \uC9C0\uD45C \uC5C6\uC74C")
                        else:
                            name = indicator["\uC774\uB984"]
                            score = indicator["\uC810\uC218"]
                            count = indicator["\uD3C9\uAC00\uC774\uBCA4\uD2B8\uC218"]

                            st.markdown(f"**{name}**")
                            st.metric(
                                "\uAC8C\uC784 \uD3C9\uAC00 \uC810\uC218",
                                f"{score:.1f}/100",
                            )
                            st.caption(
                                f"{count}\uAC1C \uC774\uBCA4\uD2B8 \uAE30\uC900"
                            )

            alternatives = feedback["\uB300\uC548\uBE44\uAD50"]

            if alternatives:
                st.markdown("##### \uB2E4\uB978 \uC120\uD0DD\uACFC \uBE44\uAD50")

                for number, item in enumerate(alternatives, 1):
                    title = item["\uC774\uBCA4\uD2B8"]
                    chosen = item["\uB098\uC758\uC120\uD0DD"]
                    other = item["\uBE44\uAD50\uB300\uC548"]

                    current_money = item["\uD604\uC7AC\uC794\uC561\uBCC0\uD654"]
                    other_money = item["\uB300\uC548\uC794\uC561\uBCC0\uD654"]
                    current_mood = item["\uD604\uC7AC\uB9CC\uC871\uB3C4\uBCC0\uD654"]
                    other_mood = item["\uB300\uC548\uB9CC\uC871\uB3C4\uBCC0\uD654"]

                    with st.container(border=True):
                        st.markdown(f"**{number}. {title}**")
                        st.write(
                            f"\uB098\uC758 \uC120\uD0DD: {chosen}"
                        )
                        st.caption(
                            f"\uC794\uC561 {format_won(current_money)}"
                            f" | \uB9CC\uC871\uB3C4 {current_mood:+d}\uC810"
                        )

                        st.write(
                            f"\uBE44\uAD50\uD560 \uB300\uC548: {other}"
                        )
                        st.caption(
                            f"\uC794\uC561 {format_won(other_money)}"
                            f" | \uB9CC\uC871\uB3C4 {other_mood:+d}\uC810"
                        )
            else:
                st.info(
                    "\uD604\uC7AC \uD3C9\uAC00 \uAE30\uC900\uC5D0\uC11C "
                    "\uCD94\uAC00 \uBE44\uAD50 \uB300\uC548\uC774 \uC5C6\uC2B5\uB2C8\uB2E4."
                )

            st.caption(feedback["\uC8FC\uC758"])

        history = state.get("\uAE30\uB85D", [])

        if history:
            st.markdown("#### \uB098\uC758 \uC120\uD0DD \uAE30\uB85D")

            with st.expander(
                "\uC120\uD0DD \uB0B4\uC5ED \uBCF4\uAE30",
                expanded=True,
            ):
                for number, record in enumerate(history, 1):
                    event_name = record.get("\uC774\uBCA4\uD2B8", "")
                    selection = record.get("\uC120\uD0DD", "")
                    balance_change = record.get(
                        "\uC794\uC561\uBCC0\uD654", 0
                    )
                    mood_change = record.get(
                        "\uB9CC\uC871\uB3C4\uBCC0\uD654", 0
                    )

                    st.markdown(
                        f"**{number}. {event_name}**"
                    )
                    st.write(selection)
                    st.caption(
                        f"\uC794\uC561 \uBCC0\uD654: "
                        f"{balance_change:+,.0f}\uC6D0 | "
                        f"\uB9CC\uC871\uB3C4 \uBCC0\uD654: "
                        f"{mood_change:+d}\uC810"
                    )
        if st.button("게임 다시 시작"):
            st.session_state.game_state = None
            st.rerun()


elif page == "__legacy_team_hub__":
    render_team_hub(frame)
