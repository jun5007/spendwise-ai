"""One coherent five-contributor Streamlit flow, using SpendWise session data.

Every calculation is local; no external API calls are performed here.
"""
from __future__ import annotations

from datetime import date
import pandas as pd

from .analysis import data_quality_report, detect_recurring
from .integrated_planner import build_month_plan, PlannerError
from .planner_ui import render_integrated_planner
from .price_insight import complete_observed_months
from .planner_ui import _months
from .team_integration import (
    budget_dashboard, mcheck_comparison, price_adjusted_schedule,
    unified_feedback, combined_report,
)
from .terra_adapter import make_terra_game, load_game, save_game, money_status, GameError
from .terra_engine.game import pending_events, option_reason, choose, finish_day, emergency_day, goals_status, category_results
from .full_visuals import (
    dashboard_aggregates, original_pace_projection, category_bar, category_donut,
    daily_line, monthly_line, mcheck_relative_bar, mcheck_factor_bar, mcheck_waterfall,
)
from .mcheck_decompose import verdict as mcheck_verdict
from .optional_ai import (
    api_configuration, aggregate_payload, request_external_coach, ExternalAIError,
    DEFAULT_MODEL, game_review_payload, rule_based_game_review, payload_fingerprint,
    provider_label,
)


def _won(value:float|int)->str:
    return f'{value:,.0f}원'


def _next(st, target:str)->None:
    st.session_state['next_page']=target
    st.rerun()


def _game_tab(st, frame:pd.DataFrame|None)->dict|None:
    """Kim Minchan's replay engine and original local Canvas town component."""
    st.subheader('한 달 살림 선택 시뮬레이션')
    st.caption('소비노트 원본 게임의 규칙·선택·월간 진행·저장/재생 검증 엔진을 공통 소비 데이터에 연결했습니다. 게임 돈은 실제 잔액이 아닙니다.')
    state=st.session_state.get('team_terra_state')
    if state is None:
        a,b=st.columns(2)
        budget_default=int(st.session_state.get('integrated_monthly_budget',750000))
        budget=a.number_input('가상 게임 시작 예산',min_value=1000,max_value=1000000000,value=max(1000,budget_default),step=10000,key='team_game_budget')
        seed=b.number_input('같은 상황 재현용 시드',min_value=0,max_value=2147483647,value=42,step=1,key='team_game_seed')
        if st.button('내 소비 패턴으로 한 달 살림 시작',key='team_start_game',type='primary'):
            try:
                st.session_state['team_terra_state']=make_terra_game(frame,int(budget),int(seed))
                from .terra_town_state import new_screen
                st.session_state['team_town_screen']=new_screen()
            except (GameError,ValueError,KeyError,TypeError) as exc:
                st.error(str(exc))
            else:
                st.rerun()
        upload=st.file_uploader('이전에 저장한 한 달 살림 게임 복원 (JSON)',type=['json'],key='team_import_game')
        if upload is not None and st.button('검증 후 게임 이어하기',key='team_load_game'):
            try:
                content=upload.getvalue()
                if len(content)>1_500_000:
                    raise GameError('게임 저장 파일은 1.5MB 이하만 허용합니다.')
                st.session_state['team_terra_state']=load_game(content)
                from .terra_town_state import new_screen
                st.session_state['team_town_screen']=new_screen()
            except (GameError,ValueError,UnicodeError) as exc:
                st.error('저장된 행동 재검증에 실패했습니다: '+str(exc))
            else:
                st.rerun()
        if frame is None or frame.empty:
            st.info('게임을 시작하려면 1번 메뉴에서 가상 데이터를 먼저 선택하세요. 이전에 저장한 게임은 데이터 없이도 복원할 수 있습니다.')
        return None
    status=money_status(state)
    cols=st.columns(4)
    cols[0].metric('게임 날짜',f"{state['config']['month']} · {state['day']}일")
    cols[1].metric('가상 남은 예산',_won(status['remaining']))
    cols[2].metric('필수 지출 보호액',_won(status['required']))
    cols[3].metric('하루 선택 가이드',_won(status['daily']))
    try:
        from .terra_town_component import town
        from .terra_town_state import new_screen, dispatch, playback_view
        if 'team_town_screen' not in st.session_state:
            st.session_state['team_town_screen']=new_screen()

        def on_town_action():
            current=st.session_state.get('team_terra_state')
            if not current:
                return
            action=st.session_state.get('team_town_live',{}).get('action')
            accepted,updated=dispatch(current,st.session_state['team_town_screen'],action)
            if accepted and updated is not current:
                if updated is None:
                    st.session_state.pop('team_terra_state',None)
                    st.session_state.pop('team_town_screen',None)
                else:
                    st.session_state['team_terra_state']=updated

        town(data=playback_view(state,st.session_state['team_town_screen']),
             key='team_town_live',on_action_change=on_town_action)
        st.caption('원본 Canvas 도트 마을 · 방향키/숫자키/Enter 키 및 화면 버튼으로 조작 · 외부 이미지·폰트·네트워크 요청 없음')
    except Exception as exc:
        st.warning('도트 마을 화면을 표시하지 못해 아래 텍스트 조작을 유지합니다: '+str(exc))
    if state['status']=='playing':
        pending=pending_events(state)
        if pending:
            event=pending[0]
            st.markdown(f"#### {event['title']}")
            st.write(event.get('body',''))
            st.caption(f"이벤트 기준 비용: {_won(event['baseline'])} · 가상 시나리오")
            viable=any(not option_reason(state,event,item) for item in event['options'])
            for option in event['options']:
                reason=option_reason(state,event,option)
                label=f"{option['label']} · {_won(option['cost'])}"
                if st.button(label,key=f"team_choice_{event['id']}_{option['id']}",disabled=bool(reason),width='stretch'):
                    try:
                        choose(state,event['id'],option['id'])
                    except GameError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
                if reason:
                    st.caption(reason)
            if not viable and st.button('현재 예산으로 선택 불가 · 게임 결과 보기',key='team_emergency_game'):
                try:
                    emergency_day(state)
                except GameError as exc:
                    st.warning(str(exc))
                else:
                    st.rerun()
        else:
            st.success('오늘의 소비 선택을 모두 완료했습니다.')
            if st.button('다음 선택이 있는 날짜로 이동',key='team_advance_day',type='primary'):
                try:
                    # Respect each day's protected costs rather than skipping bookkeeping.
                    for _ in range(32):
                        if state['status']!='playing' or pending_events(state):
                            break
                        finish_day(state,state['day'])
                except GameError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
    else:
        st.success('게임 진행 종료: '+str(state['status']))
        st.write('게임 목표 검증 결과 (금융 예측 아님)')
        st.dataframe(pd.DataFrame(goals_status(state)),hide_index=True,width='stretch')
        st.dataframe(pd.DataFrame(category_results(state)),hide_index=True,width='stretch')
    st.caption('진행 상태는 원거래가 아니라 가상 선택 기록으로 저장합니다. 저장 파일은 암호화되지 않으므로 개인적으로 보관하세요.')
    try:
        content=save_game(state)
        st.download_button('현재 게임 저장하기 · JSON',content,file_name='spendnote_team_game.json',mime='application/json',key='team_save_game')
    except (GameError,ValueError,TypeError) as exc:
        st.warning('게임 저장 상태를 확인하세요: '+str(exc))
    if st.button('새 게임으로 초기화',key='team_reset_game'):
        st.session_state.pop('team_terra_state',None)
        st.session_state.pop('team_town_screen',None)
        st.session_state.pop('team_game_ai_result',None)
        st.session_state.pop('team_game_ai_signature',None)
        st.rerun()
    return status


def render_choice_game(frame:pd.DataFrame|None)->None:
    """Standalone menu entry for the original SpendNote choice game."""
    import streamlit as st
    st.title('SpendWise AI · 소비 선택 게임')
    st.info('실제 금융 예측이 아닌 교육용 한 달 살림 게임입니다. 게임 예산과 실제 거래·계좌 잔액은 서로 섞지 않습니다.')
    session_key=st.session_state.get('openai_session_key','')
    config=api_configuration(session_key)
    st.info(provider_label(config))
    if not config['available']:
        st.warning('API 키가 없습니다. 규칙 기반 회고는 계속 사용할 수 있습니다.')
        if st.button('7번 API 연결 설정으로 이동',key='team_game_to_ai_settings'):
            _next(st,'7. AI 코칭 및 종합 보고서')
    _game_tab(st,frame)
    state=st.session_state.get('team_terra_state')
    if state is None:
        return
    st.divider()
    st.subheader('게임 결과 회고')
    st.caption('실제 거래가 아니라 5번 메뉴의 교육용 선택·가상 예산만 회고합니다. 금액 계산은 Python 게임 엔진 결과를 그대로 사용합니다.')
    payload=game_review_payload(state)
    review=rule_based_game_review(payload)
    st.success('규칙 기반 회고 · API 키 없이 사용 가능')
    st.write(review['summary'])
    a,b=st.columns(2)
    with a:
        st.markdown('**잘한 소비 선택**')
        for line in review['strengths']:
            st.write('• '+line)
    with b:
        st.markdown('**개선할 소비 선택과 다음 행동**')
        for line in review['improvements']+review['actions']:
            st.write('• '+line)

    with st.expander('GPT에 전송할 게임 집계 확인'):
        st.json(payload)
        st.caption('장면 문구·선택지 원문·거래 원문·가맹점·계좌·일정명은 포함하지 않습니다.')
    model=str(st.session_state.get('openai_model') or config['configured_model'] or DEFAULT_MODEL)
    st.caption(f'7번 메뉴와 공유하는 모델: {model}')
    consent=st.checkbox('표시된 교육용 게임 집계를 외부 AI로 전송하고 사용량 발생 가능성에 동의합니다',
                        key='team_game_ai_consent')
    signature=payload_fingerprint('game_review',model,payload)
    if st.button('GPT 게임 회고 생성',key='team_game_ai_request',type='primary',
                 disabled=not(config['available'] and model and consent)):
        if st.session_state.get('team_game_ai_signature')==signature and st.session_state.get('team_game_ai_result'):
            st.info('같은 게임 상태의 기존 응답을 재사용했습니다. 중복 호출하지 않았습니다.')
        else:
            try:
                st.session_state['team_game_ai_result']=request_external_coach(
                    model,payload,consent=consent,kind='game_review',api_key=session_key)
                st.session_state['team_game_ai_signature']=signature
            except ExternalAIError as exc:
                st.error(str(exc))
    if st.session_state.get('team_game_ai_result') and st.session_state.get('team_game_ai_signature')==signature:
        st.markdown('**GPT 게임 회고**')
        st.write(st.session_state['team_game_ai_result'])


def render_team_hub(frame:pd.DataFrame|None)->None:
    import streamlit as st

    st.title('SpendWise AI · 나의 통합 소비관리')
    st.caption('하나의 소비 데이터로 진단 → 예산 설정 → 물가 분석 → 일정 계획 → 선택 연습 → 결과 보고서')
    st.info('이 화면은 다섯 개의 독립 앱을 실행하지 않습니다. 한 데이터 처리 결과를 모든 기능에서 공유합니다. 실제 지출·미래 계획·게임 지출은 서로 분리되며 외부 AI를 자동 호출하지 않습니다.')
    report=data_quality_report(frame)
    a,b,c=st.columns(3)
    a.metric('분석에 포함된 소비',f"{report['소비거래수']:,}건")
    b.metric('관측 소비금액',_won(report['관측소비액']))
    c.metric('데이터 상태',report['데이터상태'])
    if frame is None or frame.empty:
        st.warning('1. 데이터 불러오기 및 설정에서 가상 데이터를 시작하세요. 게임 저장 파일 복원은 별도 가능합니다.')
        if st.button('가상 데이터 불러오기 화면으로 이동',key='team_go_data'):
            _next(st,'1. 데이터 불러오기 및 설정')

    as_of=date.today()
    st.markdown('### 공통 월 예산 설정')
    st.caption('여기에 입력한 값이 소비 예산 화면과 일정 플래너 양쪽에 동일하게 사용됩니다.')
    month=st.selectbox('관리할 월',_months(as_of),key='integrated_month')
    settings=st.columns(3)
    budget=int(settings[0].number_input('월 소비 예산',min_value=0,max_value=1_000_000_000,value=750_000,step=10_000,key='integrated_monthly_budget'))
    required=int(settings[1].number_input('예정 필수 지출',min_value=0,max_value=1_000_000_000,value=0,step=10_000,key='integrated_required'))
    reserve=int(settings[2].number_input('보호할 예비비',min_value=0,max_value=1_000_000_000,value=50_000,step=10_000,key='integrated_reserve'))
    st.checkbox('현재 사용할 수 있는 잔액으로 계획 한도 제한 (직접 입력)',key='integrated_use_balance')
    balance=int(st.number_input('사용 가능한 잔액',min_value=0,max_value=1_000_000_000,value=750_000,step=10_000,key='integrated_balance')) if st.session_state.get('integrated_use_balance') else None
    try:
        dash=budget_dashboard(frame,month=month,budget=budget,as_of=as_of)
        plan=build_month_plan(frame,st.session_state.get('schedule_budget_items',[]),month=month,as_of=as_of,
            monthly_budget=budget,available_balance=balance,required_spending=required,reserve=reserve)
    except (ValueError,KeyError,TypeError) as exc:
        st.error('예산 계획 입력 오류: '+str(exc))
        return

    tabs=st.tabs(['1 · 소비 현황','2 · 물가와 변화','3 · 일정·예산 계획','4 · 코칭·보고서'])
    with tabs[0]:
        st.subheader('월 예산 한눈에')
        a,b,c,d=st.columns(4)
        a.metric('월 예산',_won(dash['budget']))
        b.metric('현재까지 관측 소비',_won(dash['observed_spent']))
        c.metric('예산 잔여액',_won(dash['remaining']))
        d.metric('일별 참고 한도',_won(dash['daily_guide']))
        st.progress(min(1.,max(0.,dash['observed_spent']/dash['budget'])) if dash['budget'] else 0.)
        st.caption('월간 이미 발생한 소비만 반영합니다. 현금·다른 계좌·파일 밖 기록은 포함되지 않습니다.')
        if dash['projected_month_end'] is not None:
            st.metric('월말 단순 외삽(조건부)',_won(dash['projected_month_end']))
        else:
            st.info('조회 기간의 완전성이 확인되지 않아 월말 예측을 표시하지 않습니다. 확인되지 않은 날을 0원으로 가정하지 않습니다.')
            if st.checkbox('원본 소비내역분석의 단순 달력 외삽도 비교하기 (추정)',key='team_show_original_projection'):
                estimate=original_pace_projection(dash['observed_spent'],month=month,as_of=as_of)
                st.metric('원본 방식 월말 추정',_won(estimate['projected']))
                st.warning('자료가 월 전체를 포함하는지 확인되지 않은 상태의 단순 추정입니다. 확정 지출이나 예측 보장이 아닙니다. 계산식: '+estimate['formula'])
        if dash['categories']:
            st.dataframe(pd.DataFrame(dash['categories']),hide_index=True,width='stretch')
        visual=dashboard_aggregates(frame,month)
        if not visual['category'].empty:
            left,right=st.columns(2)
            left.plotly_chart(category_bar(visual['category']),width='stretch',key='team_category_bar')
            right.plotly_chart(category_donut(visual['category']),width='stretch',key='team_category_donut')
            st.plotly_chart(daily_line(visual['daily']),width='stretch',key='team_daily_line')
            if len(visual['monthly'])>1:
                st.plotly_chart(monthly_line(visual['monthly']),width='stretch',key='team_monthly_line')
        recurring=detect_recurring(frame) if frame is not None and not frame.empty else pd.DataFrame()
        st.markdown('#### 반복 지출 전망 (관측 소비와 별도)')
        if recurring.empty:
            st.info('주기와 금액이 비슷한 반복 결제 후보가 아직 없습니다.')
        else:
            st.metric('반복 결제 후보 월간 추정 합계',_won(recurring['월간반복지출추정'].sum()))
            st.caption(f"후보 {len(recurring)}건 · 거래명은 이 통합 요약에서 표시하지 않습니다. 이미 발생한 소비에 다시 더하지 않습니다.")
        st.markdown('#### 예정 지출을 함께 본 예산')
        p1,p2,p3=st.columns(3)
        p1.metric('일정 예상액',_won(plan['future_expected']))
        p2.metric('일정 배정액',_won(plan['future_allocated']))
        p3.metric('미배정 일정',_won(plan['unfunded_events']))
        if st.button('반복 결제 후보 상세보기',key='team_to_recurring'):
            _next(st,'8. 반복 지출 관리')
    with tabs[1]:
        st.subheader('물가 기준·결제 횟수·건당 금액 변화')
        st.caption('M-CHECK MIT 분해 로직을 SpendWise 분류 거래에 연결. 누락된 자료가 있는 월은 원칙적으로 비교하지 않습니다.')
        months=complete_observed_months(frame)
        mcheck=None
        if len(months)<2:
            st.warning('완전 관측 경계의 서로 다른 두 달이 필요합니다. 충분한 기간의 거래내역을 불러오세요.')
        else:
            option_list=[str(m) for m in months]
            cpi_mode=st.radio('물가 기준 선택',['오프라인 공개 기준','카테고리별 수동 입력','ECOS API (별도 화면)'],horizontal=True,key='team_cpi_mode')
            manual_rates=None
            if cpi_mode=='카테고리별 수동 입력':
                cats=sorted(set(frame.get('소비카테고리',pd.Series(dtype=str)).dropna().astype(str))) if frame is not None else []
                manual_rates={cat:float(st.number_input(f'{cat} 연간 물가 가정(%)',min_value=-50.0,max_value=100.0,value=0.0,step=.1,key=f'team_rate_{cat}')) for cat in cats}
                st.caption('사용자가 입력한 가정값이며 공식 CPI가 아닙니다.')
            elif cpi_mode=='ECOS API (별도 화면)':
                st.info('API 키를 저장하지 않는 기존 Price Insight 화면에서만 실제 호출할 수 있습니다. 이 통합 화면에서는 외부 호출을 자동 실행하지 않습니다.')
                if st.button('Price Insight의 ECOS 설정으로 이동',key='team_to_price'):
                    _next(st,'3. 물가와 소비 변화')
            m1,m2=st.columns(2)
            baseline=m1.selectbox('이전 기준 월',option_list,index=0,key='team_mcheck_base')
            compare=m2.selectbox('비교 월',option_list,index=len(option_list)-1,key='team_mcheck_compare')
            if baseline>=compare:
                st.warning('과거 월을 먼저, 더 최근 월을 두 번째로 선택하세요.')
            else:
                try:
                    mcheck=mcheck_comparison(frame,baseline,compare,rates=manual_rates)
                except (ValueError,ArithmeticError,KeyError) as exc:
                    st.warning(str(exc))
                if mcheck:
                    totals=mcheck['totals']
                    a,b,c,d=st.columns(4)
                    a.metric('월평균 소비 변화',_won(totals['change']))
                    b.metric('물가 기준 효과',_won(totals['price']))
                    c.metric('결제 빈도 효과',_won(totals['freq']))
                    d.metric('건당 변화 효과',_won(totals['upgrade']))
                    detail=mcheck['detail'].rename(columns={
                        'category':'소비카테고리','base':'이전 월평균','compare':'비교 월평균',
                        'price':'물가기준','freq':'결제빈도','upgrade':'건당변화',
                        'change':'총증감'})
                    st.dataframe(detail[['소비카테고리','이전 월평균','비교 월평균','총증감','물가기준','결제빈도','건당변화']],hide_index=True,width='stretch')
                    st.plotly_chart(mcheck_relative_bar(mcheck['detail']),width='stretch',key='team_mcheck_relative')
                    st.plotly_chart(mcheck_factor_bar(mcheck['detail']),width='stretch',key='team_mcheck_factors')
                    st.plotly_chart(mcheck_waterfall(totals),width='stretch',key='team_mcheck_waterfall')
                    st.markdown('#### 카테고리별 해석')
                    for row in mcheck['detail'].head(8).to_dict('records'):
                        st.markdown(mcheck_verdict(row))
                    st.caption(mcheck['source'])
                    st.caption(mcheck['note'])
                    st.caption('검산 오차: '+_won(mcheck['residual']))
        st.markdown('#### 물가 변화가 미래 일정 계획에 준다고 가정하면?')
        rate=st.slider('가상 일정 가격 변동률 (%)',min_value=-20,max_value=40,value=3,step=1,key='team_price_scenario')
        stress=price_adjusted_schedule(plan,rate)
        r1,r2,r3=st.columns(3)
        r1.metric('현재 일정 예상액',_won(stress['baseline']))
        r2.metric('가정한 변경 후 예상액',_won(stress['hypothetical_cost']))
        r3.metric('미확보 가능액',_won(stress['unfunded_if_unchanged']))
        st.caption(stress['note'])
    with tabs[2]:
        render_integrated_planner(frame,shared_budget_controls=True)
    with tabs[3]:
        st.subheader('나의 소비 결과·설명')
        st.caption('금액 계산은 Python이 수행합니다. 규칙 기반 결과가 기본이며 로컬 Qwen 또는 명시적으로 동의한 외부 AI를 선택할 수 있습니다.')
        game_status=money_status(st.session_state['team_terra_state']) if st.session_state.get('team_terra_state') else None
        for line in unified_feedback(dash,plan,mcheck=mcheck,game=game_status):
            st.write('• '+line)
        st.download_button('5인 통합 비식별 결과 보고서 다운로드',
            data=combined_report(dash,plan,mcheck=mcheck,game=game_status),
            file_name='spendwise-five-team-summary.md',mime='text/markdown',key='team_summary_download')
        c1,c2,c3=st.columns(3)
        if c1.button('Decision Lab 비교로 이동',key='team_to_lab'):
            _next(st,'4. 머니 멀티버스')
        if c2.button('선택적 로컬 AI 코치로 이동',key='team_to_coach'):
            _next(st,'7. AI 코칭 및 종합 보고서')
        if c3.button('소비 선택 게임으로 이동',key='team_to_game'):
            _next(st,'5. 소비 선택 게임')
        with st.expander('외부 AI 설명 · 선택 사항 · 기본 비활성'):
            st.warning('API 키는 Windows 사용자 환경변수 OPENAI_API_KEY에서만 읽습니다. 거래 원문·계좌·이름·일정명은 보내지 않고 아래 집계만 전송합니다.')
            payload=aggregate_payload(dash,plan,mcheck)
            st.json(payload)
            external_config=api_configuration()
            if external_config['key_present']:
                st.success('OPENAI_API_KEY 환경변수가 감지되었습니다. 키 값은 표시하지 않습니다.')
            else:
                st.info('OPENAI_API_KEY 환경변수가 없습니다. 규칙 기반 보고서는 계속 사용할 수 있습니다.')
            external_model=st.text_input('OpenAI 모델 이름 (프로젝트에서 사용 가능한 모델)',value=external_config['configured_model'],key='team_external_ai_model')
            external_consent=st.checkbox('표시된 비식별 집계를 OpenAI API로 전송하고 발생 가능한 요금에 동의합니다',key='team_external_ai_consent')
            if st.button('외부 AI 설명 요청',disabled=not(external_config['key_present'] and external_model and external_consent),key='team_external_ai_request'):
                try:
                    st.session_state['team_external_ai_result']=request_external_coach(external_model,payload,consent=external_consent)
                except ExternalAIError as exc:
                    st.error(str(exc))
            if st.session_state.get('team_external_ai_result'):
                st.write(st.session_state['team_external_ai_result'])
        st.caption('원본 금융 거래명·계좌·일정명·API 키를 이 보고서와 코치 입력에 포함하지 않습니다.')

