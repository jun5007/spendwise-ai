"""Optional integrated calendar and planned-spending experience.

UI uses the same Streamlit session schedule list that Decision Lab already reads;
this module neither persists real bank records nor invokes third-party AI.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

import pandas as pd

from .integrated_planner import (
    CATEGORIES, PlannerError, build_local_advice, build_month_plan,
    estimate_event_cost, markdown_plan_report,
)
from .schedule_budget import ScheduleBudgetError, add_schedule, remove_schedule, update_schedule
from .schedule_portability import export_schedules, import_schedules
from .terra_engine.event_intent import classify_event, stated_cost


def _months(today: date, count: int = 6) -> list[str]:
    return [f"{(today.year * 12 + today.month - 1 + i) // 12:04d}-{(today.year * 12 + today.month - 1 + i) % 12 + 1:02d}" for i in range(count)]


def _money(amount: int) -> str:
    return f"{amount:,}원"


EVENT_CATEGORY = {
    '회식·뒤풀이':'식비','친구와 식사':'식비','카페 약속':'카페',
    '팀플 회의':'카페','통학 수업':'교통','시험·도서관 공부':'교육',
    '동아리 모임':'여가','영화·공연':'여가','장보기':'쇼핑',
    '선물 준비':'쇼핑','지출 없는 일정':'기타','기타 일정':'기타',
}


def event_suggestion(title: str) -> dict:
    """Local rule/N-gram-based suggestion; does not save text or call a model API."""
    activity=classify_event(title)
    amount,basis=stated_cost(title)
    return {'activity':activity,'category':EVENT_CATEGORY.get(activity,'기타'),
            'explicit':amount,'basis':basis}


def render_integrated_planner(frame: pd.DataFrame | None, *, shared_budget_controls: bool = False) -> None:
    import streamlit as st

    today = date.today()
    st.subheader("일정·예산 계획")
    st.caption("김재현의 일정 플래너 아이디어 + 채태훈의 예산 현황 + 손채영의 물가 해석 + 김민찬의 소비 선택 게임을 SpendWise 공통 소비 데이터와 연결한 시연 기능")
    st.info("이 화면의 일정은 현재 세션에서만 유지됩니다. 계획 금액은 실제 거래로 기록하지 않으며, 가상 게임 결과와 실제 잔액도 별도 관리합니다.")
    if shared_budget_controls:
        month = st.session_state.get("integrated_month", today.strftime("%Y-%m"))
        month_budget = int(st.session_state.get("integrated_monthly_budget", 750_000))
        required = int(st.session_state.get("integrated_required", 0))
        reserve = int(st.session_state.get("integrated_reserve", 50_000))
        balance = int(st.session_state.get("integrated_balance", 750_000)) if st.session_state.get("integrated_use_balance") else None
        st.caption(f"공통 예산 설정 적용 · {month} · 월 예산 {_money(month_budget)} · 필수지출 {_money(required)} · 예비비 {_money(reserve)}")
    else:
        month = st.selectbox("계획할 월", _months(today), key="integrated_month")
        budgets = st.columns(3)
        with budgets[0]:
            month_budget = st.number_input("이번 달 전체 소비 예산(직접 입력)", min_value=0, max_value=1_000_000_000, value=750_000, step=10_000, key="integrated_monthly_budget")
        with budgets[1]:
            required = st.number_input("앞으로 예정된 필수 지출", min_value=0, max_value=1_000_000_000, value=0, step=10_000, key="integrated_required")
        with budgets[2]:
            reserve = st.number_input("남겨둘 예비비", min_value=0, max_value=1_000_000_000, value=50_000, step=10_000, key="integrated_reserve")
        use_balance = st.checkbox("현재 사용 가능한 잔액도 예산 상한에 반영(직접 입력)", key="integrated_use_balance")
        balance = st.number_input("현재 사용 가능한 잔액", min_value=0, max_value=1_000_000_000, value=750_000, step=10_000, key="integrated_balance") if use_balance else None
    year, number = map(int, month.split("-"))
    month_first = date(year, number, 1)
    month_last = date(year, number, calendar.monthrange(year, number)[1])
    if frame is None or frame.empty:
        st.warning("은행 거래내역을 불러오지 않았습니다. 지출 기록에 근거한 추정 대신 예시 단가가 사용될 수 있습니다.")

    st.markdown("#### 일정 등록")
    with st.form("integrated_schedule_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            event_date = st.date_input("일정 날짜", value=max(today, month_first), min_value=month_first, max_value=month_last, key="integrated_event_date")
            event_title = st.text_input("일정명", max_chars=60, placeholder="예: 친구들과 영화 관람", key="integrated_event_title")
        with c2:
            category = st.selectbox("예상 지출 카테고리", CATEGORIES, key="integrated_event_category")
            estimation = st.radio("예상금액 산정", ("기록 기반 추정 / 예시 단가", "내가 직접 금액 입력"), key="integrated_estimation", horizontal=True)
        infer_title = st.checkbox("일정 이름에서 카테고리 제안 사용 (선택)",value=False,key="integrated_infer_title")
        use_named_cost = st.checkbox("일정 이름에 적힌 회비·무료 금액 사용 (선택)",value=False,key="integrated_use_named_cost")
        weekly_repeat = st.checkbox("매주 반복 일정으로 등록",value=False,key="integrated_weekly_repeat")
        manual_amount = st.number_input("직접 입력할 금액 (무료 일정은 0원)", min_value=0, max_value=100_000_000, value=0, step=1_000, key="integrated_manual_amount") if estimation == "내가 직접 금액 입력" else None
        preview_parsed = event_suggestion(event_title) if event_title.strip() and (infer_title or use_named_cost) else None
        preview_cat = preview_parsed['category'] if infer_title and preview_parsed else category
        preview_explicit = manual_amount if manual_amount is not None else (preview_parsed['explicit'] if use_named_cost and preview_parsed else None)
        preview = estimate_event_cost(frame,preview_cat,event_date,as_of=today,explicit=preview_explicit)
        st.info(f"예상 {_money(preview['amount'])} · 범위 참고 {_money(preview['low'])}~{_money(preview['high'])} · {preview['basis']} · 참고 {preview['count']}건")
        submitted = st.form_submit_button("일정 등록하고 예산 다시 계산", type="primary")
    if submitted:
        try:
            if not event_title.strip():
                raise PlannerError("일정 이름을 입력하세요.")
            parsed = event_suggestion(event_title) if infer_title or use_named_cost else None
            selected_cat = parsed['category'] if infer_title and parsed else category
            titled_amount = parsed['explicit'] if use_named_cost and parsed else None
            specific = manual_amount if manual_amount is not None else titled_amount
            detail = estimate_event_cost(frame, selected_cat, event_date, as_of=today, explicit=specific)
            new_list = list(st.session_state.schedule_budget_items)
            when = event_date
            while when <= month_last:
                new_list = add_schedule(
                    new_list, when, event_title, detail['amount'], category=selected_cat,
                    basis=f"{detail['basis']} · 참고 거래 {detail['count']}건",
                )
                if not weekly_repeat:
                    break
                when += timedelta(days=7)
            st.session_state.schedule_budget_items = new_list
        except (PlannerError, ScheduleBudgetError) as exc:
            st.error(str(exc))
        else:
            st.success(f"등록 완료: {_money(detail['amount'])} · {detail['basis']}")
            st.rerun()

    current = st.session_state.get("schedule_budget_items") or []
    if current:
        st.markdown("#### 등록된 일정 수정·삭제")
        choices = {item["id"]: item for item in current}
        chosen = st.selectbox("수정할 일정 선택", list(choices), format_func=lambda key: f"{choices[key]['날짜']} · {choices[key]['일정명']}", key="integrated_edit_select")
        record = choices[chosen]
        c1, c2, c3 = st.columns(3)
        with c1:
            changed_date = st.date_input("변경 날짜", value=date.fromisoformat(record["날짜"]), key=f"integrated_edit_date_{chosen}")
            changed_title = st.text_input("변경 일정명", value=record["일정명"], max_chars=60, key=f"integrated_edit_title_{chosen}")
        with c2:
            changed_cat = st.selectbox("변경 카테고리", CATEGORIES, index=CATEGORIES.index(record.get("소비카테고리", "기타")) if record.get("소비카테고리", "기타") in CATEGORIES else len(CATEGORIES)-1, key=f"integrated_edit_category_{chosen}")
        with c3:
            changed_amount = st.number_input("변경 예상금액", min_value=0, max_value=100_000_000, value=int(record["예상지출"]), step=1_000, key=f"integrated_edit_amount_{chosen}")
        edit_a, edit_b = st.columns(2)
        if edit_a.button("선택 일정 수정 저장", key="integrated_save_edit"):
            try:
                st.session_state.schedule_budget_items = update_schedule(current, chosen, changed_date, changed_title, changed_amount, category=changed_cat, basis="사용자 수정")
            except ScheduleBudgetError as exc:
                st.error(str(exc))
            else:
                st.success("수정했습니다.")
                st.rerun()
        if edit_b.button("선택 일정 삭제", key="integrated_delete_edit"):
            st.session_state.schedule_budget_items = remove_schedule(current, chosen)
            st.rerun()

    st.markdown("#### 일정 계획 파일 저장·불러오기")
    st.caption("일정명·날짜·예상액만 별도 JSON으로 저장합니다. 실제 은행 거래는 포함하지 않으며, 파일은 암호화되지 않습니다.")
    try:
        schedule_export = export_schedules(st.session_state.get("schedule_budget_items", []))
    except ScheduleBudgetError as exc:
        st.warning("일정 내보내기 확인: " + str(exc))
    else:
        st.download_button(
            "현재 일정 목록 JSON 저장", data=schedule_export,
            file_name=f"my-schedule-plan-{month}.json", mime="application/json",
            key="integrated_schedule_export",
        )
    upload = st.file_uploader("이전에 저장한 일정 목록 불러오기 (JSON)", type=["json"],
                              key="integrated_schedule_import")
    replace_ok = st.checkbox("현재 등록된 일정 목록을 교체합니다", value=False,
                             key="integrated_schedule_replace_confirm")
    if st.button("일정 JSON 검증 후 불러오기", key="integrated_schedule_load",
                 disabled=upload is None or not replace_ok):
        try:
            loaded = import_schedules(upload.getvalue())
        except ScheduleBudgetError as exc:
            st.error("일정 파일을 불러오지 못했습니다: " + str(exc))
        else:
            st.session_state.schedule_budget_items = loaded
            st.success(f"일정 {len(loaded)}건을 복원했습니다.")
            st.rerun()

    try:
        plan = build_month_plan(
            frame, st.session_state.get("schedule_budget_items", []),
            month=month, as_of=today, monthly_budget=month_budget,
            available_balance=balance, required_spending=required, reserve=reserve,
        )
    except PlannerError as exc:
        st.error(str(exc))
        return

    st.markdown("#### 월 예산 및 예정 지출")
    cols = st.columns(4)
    cols[0].metric("이번 달 관측 소비", _money(plan["observed_spent"]))
    cols[1].metric("계획에 쓸 수 있는 한도", _money(plan["planning_cap"]))
    cols[2].metric("미래 일정 예상 비용", _money(plan["future_expected"]))
    cols[3].metric("일정 미배정 금액", _money(plan["unfunded_events"]))
    if plan["protected_shortfall"]:
        st.error(f"필수 지출·예비비가 가용 계획 금액을 {_money(plan['protected_shortfall'])} 초과했습니다.")
    if plan["unfunded_events"]:
        st.warning("현재 예산으로 모든 일정을 충당하지 못합니다. 일정 예상액과 실제 배정액을 구분해 확인하세요.")
        st.info(f"대안: 일정 금액을 합계 {_money(plan['unfunded_events'])} 이상 줄이거나, 날짜를 다음 달로 옮기거나, 월 예산·예비비를 직접 다시 설정하세요.")
    st.caption("가용 잔액은 직접 입력한 경우에만 반영합니다. 관측 소비에는 실제 업로드한 거래 중 해당 월·오늘 이전에 기록된 포함 거래만 사용합니다. 수집 완전성은 확인되지 않을 수 있습니다.")

    st.markdown("#### 일별 권장 예산 달력")
    day_lookup = {item["날짜"]: item for item in plan["days"]}
    weekday = ("월", "화", "수", "목", "금", "토", "일")
    headers = st.columns(7)
    for col, wd in zip(headers, weekday):
        col.markdown(f"**{wd}**")
    for week in calendar.Calendar().monthdatescalendar(year, number):
        row = st.columns(7)
        for col, when in zip(row, week):
            if when.month != number:
                col.caption("—")
                continue
            record = day_lookup.get(when.isoformat())
            text = f"{when.day}일"
            if record:
                text += f"\n\n{record['일별총권장한도']:,}원"
                if record["일정건수"]:
                    text += f"\n\n일정 {record['일정건수']}건"
            if col.button(text, key=f"integrated_calendar_{when.isoformat()}", width="stretch"):
                st.session_state["integrated_selected_day"] = when.isoformat()
    chosen_day = st.session_state.get("integrated_selected_day")
    if chosen_day and chosen_day[:7] == month:
        row = day_lookup.get(chosen_day)
        if row:
            st.markdown(f"**{chosen_day} 일별 상세**")
            st.write(f"기본권장한도 {_money(row['기본권장한도'])} + 일정 배정 {_money(row['일정배정예산'])} = {_money(row['일별총권장한도'])}")
            for item in plan["events"]:
                if item["날짜"] == chosen_day:
                    st.write(f"{item['일정명']}: 예상 {_money(item['예상지출'])} / 배정 {_money(item['배정예산'])} · {item.get('산정근거', '사용자 입력')}")
        else:
            st.info("해당 날짜는 아직 계획 범위에 포함되지 않습니다.")
    if plan["events"]:
        st.dataframe(pd.DataFrame([{
            "날짜": item["날짜"], "일정명": item["일정명"], "카테고리": item.get("소비카테고리", "기타"),
            "예상 지출": item["예상지출"], "배정 예산": item["배정예산"], "미배정": item["부족액"],
            "추정 근거": item.get("산정근거", "사용자 입력"),
        } for item in plan["events"]]), hide_index=True, width="stretch")

    st.markdown("#### 계산에 근거한 소비 계획 설명")
    st.caption("아래 안내는 LLM이 아닌 로컬 규칙 기반 설명입니다. 금액 계산은 Python이 수행하며, 실제 생성형 AI 코칭은 별도 메뉴의 선택 기능입니다.")
    for advice in build_local_advice(plan, frame):
        st.write("• " + advice)
    st.download_button("비식별 일정 예산 요약 다운로드", data=markdown_plan_report(plan), file_name=f"spendwise-plan-{month}.md", mime="text/markdown", key="integrated_report")

    st.markdown("#### 연결된 팀 기능으로 이동")
    st.caption("물가 분석 → 미래 선택 비교 → AI 코칭 → 소비 선택 게임을 같은 소비 데이터에서 이어서 볼 수 있습니다. 각 기능의 결과가 자동으로 실제 거래로 반영되지는 않습니다.")
    actions = st.columns(4)
    if actions[0].button("물가 분석 보기", key="integrated_to_price"):
        st.session_state["next_page"] = "3. 물가와 소비 변화"
        st.rerun()
    if actions[1].button("예정 비용으로 Decision Lab 열기", key="integrated_to_lab"):
        if plan["future_expected"] > 100_000_000:
            st.error("Decision Lab의 추가 비용 한도인 1억원을 초과했습니다. 항목별로 조정하세요.")
        else:
            st.session_state["lab_c_extra"] = plan["future_expected"]
            st.session_state["next_page"] = "4. 머니 멀티버스"
            st.rerun()
    if actions[2].button("AI 소비 코치 보기", key="integrated_to_coach"):
        if frame is None or frame.empty:
            st.warning("AI 소비 코치는 분석할 거래내역이 필요합니다. 먼저 가상 데이터를 불러오세요.")
        else:
            st.session_state["next_page"] = "7. AI 코칭 및 종합 보고서"
            st.rerun()
    if actions[3].button("선택 게임 보기", key="integrated_to_game"):
        st.session_state["next_page"] = "5. 소비 선택 게임"
        st.rerun()
