"""Seven-menu integrated views built on the existing calculation modules.

This module owns presentation composition only. Financial calculations remain
in the original tested modules so contributor algorithms and conservative data
policies are preserved.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import plotly.express as px

from .analysis import data_quality_report, detect_anomalies, detect_recurring, diagnose, spending_only, summaries
from .feedback import ollama_feedback, rule_based_feedback
from .full_visuals import (
    category_bar, category_donut, daily_line, dashboard_aggregates,
    mcheck_factor_bar, mcheck_relative_bar, mcheck_waterfall, monthly_line,
    original_pace_projection,
)
from .integrated_planner import build_month_plan
from .optional_ai import (
    api_configuration, aggregate_payload, request_external_coach, ExternalAIError,
    DEFAULT_MODEL, game_review_payload, payload_fingerprint, provider_label,
    rule_based_game_review, test_api_connection,
)
from .planner_ui import render_integrated_planner
from .price_insight import (
    OFFLINE_SOURCE, PriceInsightError, annual_rates_for_categories,
    build_price_insight_report, compare_price_effects, complete_observed_months,
    fetch_ecos_series, ratio_from_monthly_index, recommend_decision_adjustment,
)
from .privacy import safe_preview
from .reporting import build_category_csv, build_markdown_report
from .team_integration import budget_dashboard, combined_report, mcheck_comparison, price_adjusted_schedule, unified_feedback
from .terra_adapter import money_status
from .value_lab import analyze_values, transaction_key, upsert_value_record


def _won(value: float | int) -> str:
    return f"{int(round(float(value))):,}원"


def render_openai_connection_settings() -> tuple[dict[str, Any], str]:
    """Render one session-scoped API setup shared by menu 5 and menu 7."""
    import streamlit as st

    if st.session_state.pop("openai_clear_input", False):
        st.session_state["openai_key_input"] = ""
    session_key = st.session_state.get("openai_session_key", "")
    config = api_configuration(session_key)

    st.subheader("OpenAI API 연결 설정")
    status = st.session_state.get("openai_connection_status")
    if status:
        if status == "API 연결 성공":
            st.success(status)
        elif "연결 미검증" in status:
            st.info(status)
        else:
            st.warning(status)
    elif not config["available"]:
        st.warning("API 키 미등록")
    elif config["session_key_present"]:
        st.info("직접 입력한 API 키 사용 중 · 연결 미검증")
    else:
        st.info("환경변수 API 키 사용 중 · 연결 미검증")

    with st.expander("API 키와 모델 설정", expanded=not config["available"]):
        show_key = st.checkbox("API 키 표시", value=False, key="openai_show_key")
        st.text_input(
            "OpenAI API 키",
            type="default" if show_key else "password",
            key="openai_key_input",
            help="적용 후 입력칸은 비워지고 현재 Streamlit 세션의 서버 메모리에만 유지됩니다.",
        )
        b1, b2 = st.columns(2)
        if b1.button("API 키 적용", key="openai_apply_key", type="primary"):
            entered = str(st.session_state.get("openai_key_input", "")).strip()
            if entered:
                st.session_state["openai_session_key"] = entered
                st.session_state["openai_connection_status"] = (
                    "API 키 등록 완료 · 직접 입력한 API 키 사용 중 · 연결 미검증"
                )
                st.session_state["openai_clear_input"] = True
                st.session_state.pop("openai_test_signature", None)
                st.session_state.pop("unified_openai_result", None)
                st.session_state.pop("team_game_ai_result", None)
                st.rerun()
            else:
                st.warning("적용할 API 키를 입력하세요.")
        if b2.button("API 키 연결 해제", key="openai_disconnect_key"):
            st.session_state.pop("openai_session_key", None)
            st.session_state.pop("openai_connection_status", None)
            st.session_state.pop("openai_test_signature", None)
            st.session_state.pop("unified_openai_result", None)
            st.session_state.pop("unified_openai_signature", None)
            st.session_state.pop("team_game_ai_result", None)
            st.session_state.pop("team_game_ai_signature", None)
            st.session_state["openai_clear_input"] = True
            st.rerun()

        current_model = str(st.session_state.get("openai_model") or config["configured_model"] or DEFAULT_MODEL)
        choices = ["gpt-6-luna", "gpt-6.1-terra", "직접 입력"]
        default_choice = current_model if current_model in choices[:-1] else "직접 입력"
        choice = st.selectbox("GPT 모델", choices, index=choices.index(default_choice), key="openai_model_choice")
        if choice == "직접 입력":
            model = st.text_input("사용 가능한 모델 ID", value=current_model, key="openai_custom_model").strip()
        else:
            model = choice
        if model != st.session_state.get("openai_model"):
            st.session_state["openai_model"] = model
            st.session_state.pop("openai_connection_status", None)
            st.session_state.pop("openai_test_signature", None)

        st.caption("기본값 gpt-6-luna는 비용에 민감한 짧은 소비 설명용 선택입니다. 계정에서 사용할 수 있는 모델만 작동합니다.")
        st.warning("연결 테스트도 최소 토큰의 실제 API 요청이므로 소액의 사용량과 비용이 발생할 수 있습니다.")
        config = api_configuration(st.session_state.get("openai_session_key", ""))
        if st.button("API 연결 테스트", key="openai_test_connection",
                     disabled=not(config["available"] and model)):
            try:
                result = test_api_connection(
                    model, api_key=st.session_state.get("openai_session_key", ""))
                st.session_state["openai_connection_status"] = result
                st.session_state["openai_test_signature"] = (config["provider"], model)
            except ExternalAIError as exc:
                st.session_state["openai_connection_status"] = str(exc)
            st.rerun()
        st.link_button("OpenAI API 키 발급 페이지", "https://platform.openai.com/api-keys")
        st.caption("키와 사용량은 OpenAI 계정 소유자가 관리합니다. 입력만으로 연결 성공으로 판정하지 않습니다.")

    return api_configuration(st.session_state.get("openai_session_key", "")), str(
        st.session_state.get("openai_model") or config["configured_model"] or DEFAULT_MODEL
    )


def _available_months(frame: pd.DataFrame | None) -> list[str]:
    if frame is None or frame.empty:
        return [date.today().strftime("%Y-%m")]
    values = pd.to_datetime(frame["거래일시"], errors="coerce").dropna().dt.to_period("M").astype(str)
    return sorted(values.unique().tolist()) or [date.today().strftime("%Y-%m")]


def shared_budget_controls(*, prefix: str) -> tuple[str, int, int, int]:
    """Render widgets backed by the single canonical budget state."""
    import streamlit as st

    months = _available_months(st.session_state.get("transactions"))
    current = st.session_state.get("integrated_month")
    if current not in months:
        st.session_state["integrated_month"] = months[-1]
    cols = st.columns(4)
    month = cols[0].selectbox("관리 대상 월", months, key="integrated_month")
    budget = int(cols[1].number_input("월 소비 예산", min_value=0, max_value=1_000_000_000,
                                      step=10_000, key="integrated_monthly_budget"))
    required = int(cols[2].number_input("예정 필수 지출", min_value=0, max_value=1_000_000_000,
                                        step=10_000, key="integrated_required"))
    reserve = int(cols[3].number_input("보호 예비비", min_value=0, max_value=1_000_000_000,
                                       step=10_000, key="integrated_reserve"))
    st.caption(f"공통 예산 상태 · {month} · {_won(budget)} · 필수 {_won(required)} · 예비비 {_won(reserve)}")
    return month, budget, required, reserve


def render_analysis_budget_page(frame: pd.DataFrame) -> None:
    import streamlit as st

    st.title("SpendWise AI · 소비 분석 및 예산 관리")
    st.caption("실제 관측 소비, 예산, 반복 지출과 소비 가치를 하나의 정규화 데이터에서 계산합니다.")
    month, budget, _required, _reserve = shared_budget_controls(prefix="analysis")
    summary = summaries(frame)
    quality = data_quality_report(frame)
    dashboard = budget_dashboard(frame, month=month, budget=budget, as_of=date.today())
    visual = dashboard_aggregates(frame, month)

    tabs = st.tabs([
        "소비 종합 현황", "카테고리별 소비 분석", "일별·월별 소비 추이",
        "월 예산 및 월말 예상 소비", "반복 지출 및 구독 관리", "소비 가치 연구소",
    ])
    with tabs[0]:
        cols = st.columns(4)
        cols[0].metric("관측 소비", _won(summary["total"]))
        cols[1].metric("소비 거래", f"{summary['count']:,}건")
        cols[2].metric("확인 필요", f"{quality['확인필요거래수']:,}건")
        cols[3].metric("데이터 상태", quality["데이터상태"])
        st.info(quality["안내"])
        with st.expander("계산 범위와 품질 근거"):
            st.write("소비 포함: " + quality["소비포함기준"])
            st.write("환불 처리: " + quality["환불처리기준"])
            st.json(quality["유형별건수"])
        for item in diagnose(frame):
            with st.expander(item["제목"]):
                st.write("분석 근거: " + item["근거"])
        anomalies = detect_anomalies(frame)
        st.markdown("#### 평소와 다른 소비 확인 후보")
        if anomalies.empty:
            st.info("관측 데이터가 충분하지 않거나 표시할 후보가 없습니다.")
        else:
            st.dataframe(safe_preview(anomalies[["거래일시", "거래내용", "출금액", "소비카테고리", "이상근거"]]), hide_index=True, width="stretch")

    with tabs[1]:
        if not visual["category"].empty:
            left, right = st.columns(2)
            left.plotly_chart(category_bar(visual["category"]), width="stretch")
            right.plotly_chart(category_donut(visual["category"]), width="stretch")
            st.dataframe(visual["category"], hide_index=True, width="stretch")
        st.download_button("카테고리 CSV 다운로드", build_category_csv(frame), "spendwise-category-summary.csv", "text/csv")

    with tabs[2]:
        if not visual["daily"].empty:
            st.plotly_chart(daily_line(visual["daily"]), width="stretch")
        if not visual["monthly"].empty:
            st.plotly_chart(monthly_line(visual["monthly"]), width="stretch")
        st.caption("자료가 없는 날짜를 0원 소비로 채우지 않습니다.")

    with tabs[3]:
        cols = st.columns(4)
        cols[0].metric("월 예산", _won(dashboard["budget"]))
        cols[1].metric("관측 소비", _won(dashboard["observed_spent"]))
        cols[2].metric("잔여 예산", _won(dashboard["remaining"]))
        cols[3].metric("일별 참고 한도", _won(dashboard["daily_guide"]))
        if dashboard["projected_month_end"] is None:
            st.warning("조회 기간의 완전성이 확인되지 않아 보수적 월말 예상을 표시하지 않습니다.")
        else:
            st.metric("보수적 월말 예상 소비", _won(dashboard["projected_month_end"]))
        if st.checkbox("원본 단순 달력 외삽도 비교하기 (추정)", key="analysis_show_simple_projection"):
            estimate = original_pace_projection(dashboard["observed_spent"], month=month, as_of=date.today())
            st.metric("단순 달력 외삽", _won(estimate["projected"]))
            st.caption(estimate["formula"] + " · 데이터 완전성을 보장하지 않는 비교용 추정입니다.")

    with tabs[4]:
        recurring = detect_recurring(frame, st.session_state.get("recurring_excluded", set()))
        if recurring.empty:
            st.info("3회 이상 반복 패턴 후보를 찾지 못했습니다.")
        else:
            st.dataframe(safe_preview(recurring), hide_index=True, width="stretch")
            excluded = st.multiselect("반복 후보에서 제외", recurring["거래내용"].tolist(), key="analysis_recurring_exclude")
            if st.button("선택 후보 제외", key="analysis_recurring_apply"):
                st.session_state["recurring_excluded"] = set(st.session_state.get("recurring_excluded", set())) | set(excluded)
                st.rerun()
        st.caption("반복 결제 후보는 구독 확정이 아니며 실제 결제 여부를 사용자가 확인해야 합니다.")

    with tabs[5]:
        spend = spending_only(frame).sort_values("거래일시", ascending=False).head(100)
        if spend.empty:
            st.info("평가할 소비 거래가 없습니다.")
        else:
            labels = [f"{row.거래일시:%Y.%m.%d} · {row.소비카테고리} · {_won(row.출금액)}" for row in spend.itertuples()]
            index = st.selectbox("평가할 소비", range(len(spend)), format_func=lambda i: labels[i], key="value_transaction_index")
            row = spend.iloc[int(index)]
            c1, c2 = st.columns(2)
            satisfaction = c1.slider("소비 만족도", 1, 5, 3, key="value_satisfaction")
            purpose = c2.selectbox("소비 목적", ["필수생활", "편의", "관계", "성장", "즐거움", "기타"], key="value_purpose")
            repurchase = c1.selectbox("다시 선택할 의향", ["예", "아니오", "모르겠음"], key="value_repurchase")
            keep = c2.checkbox("비슷한 소비를 유지하고 싶음", key="value_keep")
            if st.button("가치 평가 기록", key="value_save"):
                st.session_state["value_records"] = upsert_value_record(
                    st.session_state.get("value_records"), transaction_key(row), satisfaction, purpose, repurchase, keep,
                )
                st.success("현재 세션에 기록했습니다.")
            result = analyze_values(frame, st.session_state.get("value_records"))
            records = st.session_state.get("value_records")
            st.metric("가치 평가 기록", f"{len(records) if isinstance(records, pd.DataFrame) else 0:,}건")
            if not result["목적별"].empty:
                st.plotly_chart(px.bar(result["목적별"], x="소비목적", y="평균만족도", range_y=[0, 5]), width="stretch")
        st.download_button("비식별 소비 분석 보고서", build_markdown_report(frame), "spendwise-analysis.md", "text/markdown")


def render_price_change_page(frame: pd.DataFrame) -> None:
    import streamlit as st

    st.title("SpendWise AI · 물가와 소비 변화")
    st.caption("Price Insight의 기간·CPI 해석과 M-CHECK의 물가·횟수·건당 금액 분해를 같은 기간에서 계산합니다.")
    months = complete_observed_months(frame)
    if len(months) < 2:
        st.warning("자료상 월 경계가 온전한 서로 다른 두 달이 필요합니다. 부분 월을 0원으로 보정하지 않습니다.")
        return
    options = [str(value) for value in months]
    c1, c2 = st.columns(2)
    base = c1.selectbox("기준 기간", options[:-1], index=max(0, len(options) - 2), key="unified_price_base")
    compare_options = [item for item in options if item > base]
    compare = c2.selectbox("비교 기간", compare_options, index=len(compare_options) - 1, key="unified_price_compare")
    categories = sorted(spending_only(frame)["소비카테고리"].fillna("기타").astype(str).unique())
    default_rates, mapping = annual_rates_for_categories(categories)
    mode = st.radio("물가 자료", ["CPI 오프라인", "카테고리별 수동 입력", "ECOS 선택 연동"], horizontal=True, key="unified_price_mode")
    rates = dict(default_rates)
    if mode == "카테고리별 수동 입력":
        with st.expander("카테고리별 연간 물가율 가정", expanded=True):
            rates = {cat: float(st.number_input(f"{cat} (%)", -50.0, 100.0, float(default_rates[cat]), .1, key=f"unified_rate_{cat}")) for cat in categories}
    elif mode == "ECOS 선택 연동":
        st.info("인증키는 이 화면의 명시적 조회 버튼을 누를 때만 사용하며 저장하지 않습니다.")
        e1, e2, e3 = st.columns(3)
        ecos_category = e1.selectbox("적용 카테고리", categories, key="unified_ecos_category")
        ecos_item = e2.text_input("ECOS 항목 코드", value="0", key="unified_ecos_item")
        ecos_key = e3.text_input("ECOS 인증키", type="password", key="unified_ecos_key")
        if st.button("ECOS 지수 조회", disabled=not ecos_key.strip(), key="unified_ecos_fetch"):
            try:
                series = fetch_ecos_series(ecos_key, ecos_item, pd.Period(base), pd.Period(compare))
                ratio = ratio_from_monthly_index(series, [base], [compare])
                gap = max(1, pd.Period(compare).ordinal - pd.Period(base).ordinal)
                st.session_state.setdefault("unified_ecos_rates", {})[ecos_category] = (ratio ** (12 / gap) - 1) * 100
            except PriceInsightError as exc:
                st.error(str(exc))
        rates.update(st.session_state.get("unified_ecos_rates", {}))

    try:
        price = compare_price_effects(frame, [base], [compare], rates, source=OFFLINE_SOURCE if mode == "CPI 오프라인" else mode)
        mcheck = mcheck_comparison(frame, base, compare, rates=rates)
    except (PriceInsightError, ValueError) as exc:
        st.warning(str(exc))
        return
    st.session_state["price_insight_result"] = price
    st.session_state["unified_mcheck_result"] = mcheck

    tabs = st.tabs([
        "소비자물가지수 및 물가 현황", "기간별 소비 변화", "물가·횟수·건당 금액 3요인 분해",
        "카테고리별 상세 분석", "물가 변화 시뮬레이션",
    ])
    with tabs[0]:
        st.dataframe(mapping, hide_index=True, width="stretch")
        st.caption("전국 CPI는 개인 결제 가격과 동일하지 않으며 오프라인 값은 분석 기준입니다.")
        st.download_button("Price Insight 보고서", build_price_insight_report(price), "spendwise-price-insight.md", "text/markdown", on_click="ignore")
    with tabs[1]:
        st.plotly_chart(mcheck_relative_bar(mcheck["detail"]), width="stretch")
        totals = price["totals"]
        cols = st.columns(3)
        cols[0].metric("이전 월평균", _won(totals["이전월평균"]))
        cols[1].metric("비교 월평균", _won(totals["비교월평균"]))
        cols[2].metric("증감", _won(totals["월평균증감"]))
    with tabs[2]:
        st.plotly_chart(mcheck_factor_bar(mcheck["detail"]), width="stretch")
        st.plotly_chart(mcheck_waterfall(mcheck["totals"]), width="stretch")
        st.caption(f"분해 검산 오차 {mcheck['residual']:.6f}원 · 인과 관계 판정이 아닙니다.")
    with tabs[3]:
        st.dataframe(mcheck["detail"], hide_index=True, width="stretch")
        from .mcheck_decompose import verdict
        for row in mcheck["detail"].to_dict("records"):
            st.write("• " + verdict(row))
        target = st.selectbox("머니 멀티버스로 보낼 카테고리", list(price["detail"]["소비카테고리"]), key="price_target_category")
        recommendation = recommend_decision_adjustment(price, target)
        st.caption(f"행동 관련 변화에 근거한 실험 시작값 {recommendation['추천감축률']}% · 확정 절감액이 아닙니다.")
        if st.button("이 카테고리로 Decision Lab 열기", key="unified_price_to_lab", type="primary"):
            st.session_state["price_insight_category"] = target
            st.session_state["lab_b_rate"] = recommendation["추천감축률"]
            st.session_state["next_page"] = "4. 머니 멀티버스"
            st.rerun()
    with tabs[4]:
        rate = st.slider("예정 일정 가격 변동 가정 (%)", -20, 40, 3, key="unified_schedule_price_rate")
        month = st.session_state.get("integrated_month", compare)
        try:
            plan = build_month_plan(frame, st.session_state.get("schedule_budget_items", []), month=month,
                                    as_of=date.today(), monthly_budget=int(st.session_state.get("integrated_monthly_budget", 750_000)),
                                    required_spending=int(st.session_state.get("integrated_required", 0)),
                                    reserve=int(st.session_state.get("integrated_reserve", 50_000)))
            stress = price_adjusted_schedule(plan, rate)
            cols = st.columns(3)
            cols[0].metric("현재 일정 예상액", _won(stress["baseline"]))
            cols[1].metric("가정 후 예상액", _won(stress["hypothetical_cost"]))
            cols[2].metric("차이", _won(stress["difference"]))
            st.caption(stress["note"])
        except ValueError as exc:
            st.warning(str(exc))


def render_planner_page(frame: pd.DataFrame | None) -> None:
    import streamlit as st
    st.title("SpendWise AI · 일정 및 예산 플래너")
    st.caption("일정 등록·달력·비용 추정·일별 예산·JSON 저장/복원을 하나의 계획 흐름으로 제공합니다.")
    render_integrated_planner(frame, shared_budget_controls=False)


def render_coaching_report_page(frame: pd.DataFrame) -> None:
    import streamlit as st

    st.title("SpendWise AI · AI 코칭 및 종합 보고서")
    connection_config, common_model = render_openai_connection_settings()
    month, budget, required, reserve = shared_budget_controls(prefix="coach")
    dash = budget_dashboard(frame, month=month, budget=budget, as_of=date.today())
    try:
        plan = build_month_plan(frame, st.session_state.get("schedule_budget_items", []), month=month,
                                as_of=date.today(), monthly_budget=budget,
                                required_spending=required, reserve=reserve)
    except ValueError as exc:
        st.error(str(exc))
        return
    mcheck = st.session_state.get("unified_mcheck_result")
    game_state = st.session_state.get("team_terra_state")
    game = money_status(game_state) if game_state else None
    value_result = analyze_values(frame, st.session_state.get("value_records"))
    decision = st.session_state.get("decision_lab_result")
    tabs = st.tabs(["맞춤형 AI 소비 코치", "종합 소비 분석", "소비 개선 전략", "게임 결과 회고", "종합 보고서"])

    goal = "생활비 유지"
    protected = ["교통"]
    with tabs[0]:
        goal = st.selectbox("현재 우선순위", ["생활비 유지", "저축 우선", "여행 경비 마련", "식비·교통비 유지"], key="unified_coach_goal")
        protected = st.multiselect("줄이지 않을 항목", ["식비", "카페", "교통", "쇼핑", "여가", "주거/통신", "교육", "의료", "기타"], default=["교통"], key="unified_coach_protected")
        mode = st.radio("코칭 방식", ["규칙 기반", "로컬 Ollama", "외부 OpenAI GPT"], key="unified_coach_mode")
        if mode == "규칙 기반":
            output = rule_based_feedback(frame, decision, goal, protected, None)
            st.success("로컬 규칙 기반 · 외부 전송 없음")
            st.write(output)
        elif mode == "로컬 Ollama":
            if st.button("로컬 모델로 생성", key="unified_ollama_request"):
                try:
                    st.session_state["unified_ollama_result"] = ollama_feedback(frame, decision, None, goal, protected)
                except Exception:
                    st.warning("로컬 모델에 연결하지 못해 규칙 기반 결과를 표시합니다.")
                    st.session_state["unified_ollama_result"] = rule_based_feedback(frame, decision, goal, protected, None)
            if st.session_state.get("unified_ollama_result"):
                st.write(st.session_state["unified_ollama_result"])
        else:
            recurring = detect_recurring(frame)
            recurring_summary = {
                "candidate_count": int(len(recurring)),
                "estimated_monthly_total": int(recurring["월간반복지출추정"].sum()) if not recurring.empty else 0,
                "note": "거래 원문 없이 후보 개수와 추정 합계만 제공",
            }
            game_payload = game_review_payload(game_state) if game_state else None
            payload = aggregate_payload(
                dash, plan, mcheck, decision=decision, recurring_summary=recurring_summary,
                game_summary=game_payload, goal=goal, protected=protected,
            )
            value_records = st.session_state.get("value_records")
            payload["value_record_count"] = int(len(value_records) if isinstance(value_records, pd.DataFrame) else 0)
            st.warning("아래 비식별 집계만 전송됩니다. 거래 원문·계좌·이름·일정명은 포함하지 않습니다.")
            st.json(payload)
            config = connection_config
            st.info(provider_label(config))
            if config["session_key_present"]:
                st.caption("현재 Streamlit 세션에서 직접 입력한 키를 우선 사용합니다.")
            elif config["environment_key_present"]:
                st.caption("OPENAI_API_KEY 환경변수를 사용합니다. 키 값은 표시하지 않습니다.")
            else:
                st.caption("API 키가 없어 규칙 기반 기능만 사용합니다.")
            model = common_model
            st.caption(f"현재 모델: {model}")
            consent = st.checkbox("표시된 집계의 전송과 API 사용량 발생 가능성에 동의합니다", key="unified_openai_consent")
            request_signature = payload_fingerprint("combined_report", model, payload)
            if st.button("OpenAI GPT 코칭 생성", disabled=not(config["available"] and model and consent), key="unified_openai_request"):
                if st.session_state.get("unified_openai_signature") == request_signature and st.session_state.get("unified_openai_result"):
                    st.info("같은 입력의 기존 응답을 재사용했습니다. 중복 API 호출을 하지 않았습니다.")
                else:
                    try:
                        st.session_state["unified_openai_result"] = request_external_coach(
                            model, payload, consent=consent, kind="combined_report",
                            api_key=st.session_state.get("openai_session_key", ""))
                        st.session_state["unified_openai_signature"] = request_signature
                    except ExternalAIError as exc:
                        st.error(str(exc))
            if st.session_state.get("unified_openai_result"):
                st.write(st.session_state["unified_openai_result"])

    with tabs[1]:
        for line in unified_feedback(dash, plan, mcheck=mcheck, game=game):
            st.write("• " + line)
        st.caption("실제 소비·미래 일정·가상 시나리오·교육용 게임은 서로 다른 출처로 표시하며 합산하지 않습니다.")
    with tabs[2]:
        st.write("• 반복 지출 후보와 선택 지출을 먼저 검토하고 필수생활 카테고리는 보호합니다.")
        st.write(f"• 예정 일정 비용 {_won(plan['future_expected'])}은 실제 발생 소비가 아닌 계획값입니다.")
        if decision is not None:
            st.write(f"• Decision Lab 시나리오 {len(decision.get('summary', []))}개가 현재 세션에 있습니다.")
        if not value_result["목적별"].empty:
            st.dataframe(value_result["목적별"], hide_index=True, width="stretch")
    with tabs[3]:
        if game is None:
            st.info("5번 소비 선택 게임 결과가 없습니다.")
        else:
            st.metric("교육용 게임 잔액", _won(game["remaining"]))
            st.warning("게임 잔액과 선택 기록은 실제 계좌·월 예산에서 차감되지 않습니다.")
            review = rule_based_game_review(game_review_payload(game_state))
            st.write(review["summary"])
            for line in review["strengths"] + review["improvements"] + review["actions"]:
                st.write("• " + line)
            if st.session_state.get("team_game_ai_result"):
                st.markdown("**5번 메뉴에서 생성한 GPT 게임 회고**")
                st.write(st.session_state["team_game_ai_result"])
    with tabs[4]:
        report = combined_report(dash, plan, mcheck=mcheck, game=game)
        st.download_button("종합 비식별 Markdown 보고서", report, "spendwise-combined-report.md", "text/markdown", key="unified_report_download")
        st.code(report, language="markdown")
