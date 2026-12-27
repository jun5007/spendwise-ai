"""Five-member integration on one conservative, normalized transaction source.

Every returned result contains aggregates, not original merchant names or uploaded file bytes.
Source component credit: Lee Seokjun (SpendWise), Son Chaeyoung (M-CHECK),
Kim Minchan (SpendNote), Chae Taehoon (Spending Analysis), Kim Jaehyun (Planner).
"""
from __future__ import annotations

import calendar
from datetime import date
from math import isfinite
from typing import Any

import pandas as pd
from .analysis import spending_only, data_quality_report
from .integrated_planner import build_month_plan, build_local_advice, won_int
from .price_insight import (
    complete_observed_months, annual_rates_for_categories, OFFLINE_SOURCE
)
from .mcheck_decompose import monthly as mcheck_monthly, split as mcheck_split, summarize as mcheck_summary


def _month(value: str) -> tuple[date, date]:
    try:
        year, m = map(int, value.split('-'))
        if value != f'{year:04d}-{m:02d}' or not 2000 <= year <= 2100:
            raise ValueError()
        return date(year, m, 1), date(year, m, calendar.monthrange(year, m)[1])
    except (ValueError, TypeError, AttributeError):
        raise ValueError('연월을 YYYY-MM 형식으로 입력하세요.') from None


def budget_dashboard(frame: pd.DataFrame | None, *, month: str, budget: int, as_of: date) -> dict[str, Any]:
    """Chae Taehoon's budget pace concept with strict month/time scoping.

    Projection is *not* calculated without confirmed period coverage. A partial
    export is never assumed to represent zero-spend dates.
    """
    first, last = _month(month)
    amount = won_int(budget, '월 예산')
    if not isinstance(as_of, date):
        raise ValueError('기준일은 날짜여야 합니다.')
    until = min(as_of, last)
    valid = (frame is not None and not frame.empty)
    if valid:
        spent = spending_only(frame).copy()
        spent['거래일시'] = pd.to_datetime(spent['거래일시'], errors='coerce')
        day_values = spent['거래일시'].dt.date
        spend = spent.loc[(day_values >= first) & (day_values <= until)].copy() if first <= until else spent.iloc[:0].copy()
    else:
        spend = pd.DataFrame(columns=['소비카테고리','출금액'])
    total = int(round(float(pd.to_numeric(spend.get('출금액'),errors='coerce').fillna(0).sum())))
    remaining = amount-total
    days_remaining = max(0,(last-max(as_of,first)).days+(1 if as_of<=last else 0))
    days_elapsed = max(0,(until-first).days+1) if first<=until else 0
    # Do not imply complete collection from first/last transaction dates alone.
    report = (frame.attrs.get('preprocessing_report',{}) if valid else {})
    complete = bool(valid and (
        frame.attrs.get('user_period_confirmed') is True or
        (report.get('조회시작일') is not None and report.get('조회종료일') is not None)
    ))
    # Even confirmed coverage must actually span the elapsed calendar days.
    if complete:
        start = pd.to_datetime(report.get('조회시작일'),errors='coerce')
        end = pd.to_datetime(report.get('조회종료일'),errors='coerce')
        if pd.notna(start) and pd.notna(end):
            complete = bool(start.date()<=first and end.date()>=until)
        else:
            complete = False  # a bare bool without explicit coverage is insufficient
    projected = round(total/days_elapsed*calendar.monthrange(first.year,first.month)[1]) if (complete and days_elapsed) else None
    by_category = spend.groupby('소비카테고리',dropna=False)['출금액'].agg(['sum','count']).sort_values('sum',ascending=False) if len(spend) else pd.DataFrame(columns=['sum','count'])
    categories = [{'카테고리':str(cat),'관측금액':int(round(row['sum'])),'건수':int(row['count'])} for cat,row in by_category.iterrows()]
    return {'month':month,'budget':amount,'observed_spent':total,'remaining':remaining,
            'usage_pct':round(total/amount*100,1) if amount else None,
            'daily_guide':max(0,remaining)//days_remaining if days_remaining else 0,
            'elapsed_calendar_days':days_elapsed,'remaining_days':days_remaining,
            'projected_month_end':projected,'coverage_confirmed':complete,
            'categories':categories}


def mcheck_comparison(frame: pd.DataFrame | None, base: str, compare: str, rates:dict[str,float]|None=None) -> dict[str, Any]:
    """Use M-CHECK's original decomposition on SpendWise-classified payments.

    Select only observed full months; absence of a month is not assumed to be zero.
    """
    if frame is None or frame.empty:
        raise ValueError('물가 비교를 위한 거래내역이 없습니다.')
    if base == compare:
        raise ValueError('서로 다른 두 월을 선택해야 합니다.')
    first = pd.Period(base, freq='M'); last = pd.Period(compare, freq='M')
    months = complete_observed_months(frame)
    if first not in months or last not in months or first>=last:
        raise ValueError('관측 가능한 완전 월 두 개를 과거→최근 순으로 선택하세요.')
    spend = spending_only(frame).copy()
    spend['date']=pd.to_datetime(spend['거래일시'],errors='coerce')
    spend=spend.loc[spend['date'].notna()].copy()
    spend['category']=spend['소비카테고리'].fillna('기타').astype(str)
    spend['amount']=pd.to_numeric(spend['출금액'],errors='coerce')
    spend=spend.loc[spend['amount'].gt(0)]
    if spend.empty:
        raise ValueError('소비 거래가 없습니다.')
    categories=sorted(spend['category'].unique())
    annual,mappings=annual_rates_for_categories(categories,rates)
    gap=last.ordinal-first.ordinal
    ratios={c:(1+annual[c]/100)**(gap/12) for c in categories}
    spend_table,count_table=mcheck_monthly(spend[['date','category','amount']])
    detail=mcheck_split(spend_table,count_table,[first],[last],ratios)
    if detail.empty:
        raise ValueError('두 기간에 비교 가능한 소비가 없습니다.')
    summary=mcheck_summary(detail)
    residual=float(summary['change']-summary['price']-summary['freq']-summary['upgrade'])
    if abs(residual)>1e-6:
        raise ArithmeticError('물가 효과 검산 오류')
    return {'base':base,'compare':compare,'detail':detail,'totals':summary,'gap_months':gap,
            'residual':residual,'source':OFFLINE_SOURCE,'mappings':mappings,
            'note':'결제 빈도와 건당 금액 변화는 구매 수량과 인과 효과가 아닙니다. 전국 CPI는 개인 결제 가격이 아닙니다.'}


def price_adjusted_schedule(plan: dict, percent: float) -> dict[str, Any]:
    """Transparent WHAT-IF, not CPI forecast; avoid editing original plan."""
    if isinstance(percent,bool) or not isinstance(percent,(int,float)) or not isfinite(percent) or not -50<=percent<=100:
        raise ValueError('가상 가격 변화율은 -50%~100% 사이여야 합니다.')
    current = int(plan['future_expected'])
    varied = int(round(current*(1+percent/100)))
    return {'baseline':current,'hypothesis_percent':percent,
            'hypothetical_cost':varied,'difference':varied-current,
            'unfunded_if_unchanged':max(0,varied-int(plan['after_protected'])),
            'note':'사용자가 입력한 가상의 동일비율 가격 변동 가정이며 공식 CPI 예측 또는 개인 가격 예측이 아닙니다.'}


def unified_feedback(dashboard:dict, plan:dict, *, mcheck:dict|None=None, game:dict|None=None) -> list[str]:
    """Rule-based, numeric facts only; no names, raw financial content, API calls."""
    notes=[f"해당 월 관측 소비는 {dashboard['observed_spent']:,}원이며 입력한 월 예산에서 남은 금액은 {dashboard['remaining']:,}원입니다."]
    notes.extend(build_local_advice(plan))
    if mcheck is not None:
        t=mcheck['totals']
        notes.append(f"선택한 두 달의 월평균 지출 차이 {t['change']:,.0f}원은 물가 기준 {t['price']:,.0f}원, 빈도 {t['freq']:,.0f}원, 건당 결제 변화 {t['upgrade']:,.0f}원으로 분해됩니다. 인과 관계는 아닙니다.")
    if game is not None:
        notes.append(f"교육용 게임 잔액은 {int(game['remaining']):,}원이며 실제 은행 잔액과 무관합니다.")
    notes.append('지출 원문·개별 일정명·계좌번호를 AI에 전달하지 않았습니다. 이 설명은 로컬 규칙 생성입니다.')
    return notes


def combined_report(dashboard:dict, plan:dict, *, mcheck:dict|None=None, game:dict|None=None) -> str:
    lines=['# SpendWise AI · 5인 통합 보고서','', '합성 또는 로컬 집계만 포함 · 개인 거래내용/일정명 제외','',
           f"- 월 예산: {dashboard['budget']:,}원",f"- 해당 월 관측 소비: {dashboard['observed_spent']:,}원",
           f"- 예산 잔여액: {dashboard['remaining']:,}원",f"- 일정 예상액: {plan['future_expected']:,}원",
           f"- 일정 배정액: {plan['future_allocated']:,}원",f"- 미배정액: {plan['unfunded_events']:,}원"]
    if mcheck:
        t=mcheck['totals']; lines += [f"- 물가 기준 효과(두 달): {t['price']:,.0f}원",f"- 결제 빈도 효과: {t['freq']:,.0f}원",f"- 건당 결제 변화 효과: {t['upgrade']:,.0f}원"]
    if game:
        lines += [f"- 교육용 게임 잔액: {int(game['remaining']):,}원 (실제 자금 아님)"]
    lines.extend(['','## 근거 기반 안내',''])
    lines.extend('- '+line for line in unified_feedback(dashboard,plan,mcheck=mcheck,game=game))
    return '\n'.join(lines)+'\n'
