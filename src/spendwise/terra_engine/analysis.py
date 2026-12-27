"""금액은 원 단위 정수로 계산하고, 취소는 실제 취소일에 반영합니다."""
from __future__ import annotations
import calendar
import math
import pandas as pd

def month_bounds(month:str):
    first=pd.Timestamp(month+'-01')
    return first, first+pd.offsets.MonthEnd(0)

def ledger(frame:pd.DataFrame)->pd.DataFrame:
    records=[]
    for r in frame.loc[frame.included].itertuples():
        if r.gross:
            records.append(dict(id=r.id,date=r.date,category=r.category,detail=r.detail,
                                gross=int(r.gross),refund=0,net=int(r.gross),fixed=bool(r.fixed)))
        if r.refund and not pd.isna(r.refund_date):
            records.append(dict(id=r.id,date=r.refund_date,category=r.category,detail=r.detail,
                                gross=0,refund=int(r.refund),net=-int(r.refund),fixed=bool(r.fixed)))
    return pd.DataFrame(records,columns=['id','date','category','detail','gross','refund','net','fixed'])

def daily_series(events,start,end):
    idx=pd.date_range(start,end,freq='D')
    if events.empty:
        return pd.DataFrame({'date':idx,'gross':0,'refund':0,'net':0,'cumulative':0})
    out=events.groupby('date')[['gross','refund','net']].sum().reindex(idx,fill_value=0)
    out.index.name='date';out['cumulative']=out.net.cumsum()
    return out.reset_index()

def summarize(frame,month,as_of,coverage_start,coverage_end,budget,upcoming,complete=False):
    start,end=month_bounds(month)
    as_of=min(pd.Timestamp(as_of),end)
    if as_of<start:raise ValueError('분석 기준일은 선택한 월 안에 있어야 합니다.')
    cov_start=pd.Timestamp(coverage_start);cov_end=pd.Timestamp(coverage_end)
    observed_start=max(start,cov_start);observed_end=min(as_of,cov_end)
    all_events=ledger(frame)
    if observed_start<=observed_end and not all_events.empty:
        events=all_events[all_events.date.between(observed_start,observed_end)].copy()
    else:
        events=all_events.iloc[:0].copy()
    observed_days=max(0,(observed_end-observed_start).days+1)
    days_elapsed=(as_of-start).days+1
    remaining=(end-as_of).days
    full=bool(complete and cov_start<=start and cov_end>=as_of)
    gross=int(events.gross.sum());refund=int(events.refund.sum());net=gross-refund
    count=int(events.gross.gt(0).sum())
    average=net/observed_days if observed_days else None
    daily=daily_series(events,observed_start,observed_end) if observed_days else pd.DataFrame(columns=['date','gross','refund','net','cumulative'])
    purchases=events[events.gross.gt(0)]
    grouped=events.groupby('category')[['gross','refund','net']].sum() if not events.empty else pd.DataFrame(columns=['gross','refund','net'])
    grouped['count']=purchases.groupby('category').size() if not purchases.empty else 0
    grouped['count']=grouped['count'].fillna(0).astype(int)
    grouped['share']=grouped.gross/gross*100 if gross else 0
    grouped['average']=grouped.gross/grouped['count'].replace(0,float('nan'))
    grouped=grouped.fillna(0).sort_values('gross',ascending=False).reset_index()
    if 'category' not in grouped:grouped=grouped.rename(columns={'index':'category'})
    fixed_net=int(events.loc[events.fixed,'net'].sum())
    variable_net=net-fixed_net
    projected=None;recommended=None;remaining_budget=None
    if full:
        remaining_budget=int(budget)-net
        recommended=max(0,math.floor((remaining_budget-int(upcoming))/remaining)) if remaining else 0
        projected=net+max(0,variable_net)/days_elapsed*remaining+int(upcoming) if remaining else net
    weekday_average=weekend_average=None
    if observed_days and not daily.empty:
        wd=daily.date.dt.day_of_week<5
        if wd.any():weekday_average=float(daily.loc[wd,'net'].mean())
        if (~wd).any():weekend_average=float(daily.loc[~wd,'net'].mean())
    previous=None
    # 전월의 같은 일수를 비교하며, 확보되지 않은 기간은 비교하지 않습니다.
    prev_start=start-pd.offsets.MonthBegin(1)
    prev_end=min(prev_start+pd.Timedelta(days=as_of.day-1),prev_start+pd.offsets.MonthEnd(0))
    compare_end=min(as_of,start+pd.Timedelta(days=(prev_end-prev_start).days))
    if complete and cov_start<=prev_start and cov_end>=as_of and not all_events.empty:
        old=int(all_events.loc[all_events.date.between(prev_start,prev_end),'net'].sum())
        current=int(all_events.loc[all_events.date.between(start,compare_end),'net'].sum())
        previous={'previous':old,'current':current,'days':(prev_end-prev_start).days+1,
                  'change_pct':(current-old)/old*100 if old>0 else None}
    monthly=all_events.assign(month=all_events.date.dt.strftime('%Y-%m')).groupby('month')[['gross','refund','net']].sum().reset_index() if not all_events.empty else pd.DataFrame(columns=['month','gross','refund','net'])
    return dict(month=month,start=start,end=end,as_of=as_of,observed_start=observed_start,
                observed_end=observed_end,observed_days=observed_days,days_elapsed=days_elapsed,
                remaining_days=remaining,gross=gross,refund=refund,net=net,count=count,
                average=average,average_purchase=gross/count if count else 0,
                categories=grouped,daily=daily,events=events,monthly=monthly,
                weekday_average=weekday_average,weekend_average=weekend_average,
                previous=previous,budget=int(budget),upcoming=int(upcoming),full=full,
                remaining_budget=remaining_budget,recommended=recommended,projected=projected,
                fixed_net=fixed_net,variable_net=variable_net)

def scenarios(summary,profile):
    """사용자의 선택과 고정비 표시를 반영한, 재현 가능한 다음 30일 실험입니다."""
    events=summary['events'];days=summary['observed_days']
    if events.empty or days<7:return []
    variable=events[(~events.fixed)&events.gross.gt(0)]
    protected=set(profile.get('keep',[]))|{'의료·건강','주거·공과금','교육'}
    preferred=set(profile.get('reduce',[]))
    if profile.get('living') in ['자취','기숙사'] and '식비' not in preferred:
        protected.add('식비')
    candidates=[]
    for cat,part in variable.groupby('category'):
        if cat in protected or cat in ['미분류','기타']:continue
        count=len(part);total=int(part.gross.sum());avg=total/count
        if count<2:continue
        # 관찰한 결제 중 일부를 다음 30일에 줄인다는 가정. 확정 절감액이 아닙니다.
        baseline=count/days*30
        cut=max(1,min(4,math.floor(baseline*0.2)))
        if cut>=baseline:continue
        displayed_average=int(round(avg))
        saving=displayed_average*cut
        candidates.append(dict(id=f'plan-{len(candidates)+1}',category=cat,
                               title=f'{cat} 결제, 다음 30일에 {cut}회 줄여보기',
                               saving=saving,count=cut,average=displayed_average,
                               basis=f'평균 결제금액 {displayed_average:,.0f}원 × {cut}회',
                               period='다음 30일',priority=1 if cat in preferred else 0))
    candidates.sort(key=lambda c:(c['priority'],c['saving']),reverse=True)
    return candidates[:3]

def patterns(summary):
    result=[]
    table=summary['categories']
    if not table.empty and summary['gross']:
        top=table.iloc[0]
        result.append(dict(title=f"가장 큰 소비 항목은 {top['category']}",
                           body=f"결제금액의 {top['share']:.1f}% · {int(top['count'])}회 · 1회 평균 {top['average']:,.0f}원",
                           note='환불 차감 전 결제금액으로 소비 빈도와 단가를 비교합니다.'))
        repeated=table.sort_values('count',ascending=False).iloc[0]
        if repeated['count']>=5:
            result.append(dict(title=f"가장 자주 결제한 항목은 {repeated['category']}",
                               body=f"관찰 기간에 {int(repeated['count'])}회 결제했습니다.",
                               note='결제 횟수는 방문 횟수나 특정 가맹점 이용 횟수와 다를 수 있습니다.'))
    wd=summary['weekday_average'];we=summary['weekend_average']
    if wd is not None and we is not None and summary['observed_days']>=14:
        result.append(dict(title='평일과 주말의 소비 속도',
                           body=f'평일 하루 평균 {wd:,.0f}원 / 주말 하루 평균 {we:,.0f}원',
                           note='각각의 날짜 수로 나눴으며, 거래가 없는 날도 포함했습니다.'))
    prev=summary['previous']
    if prev and prev['change_pct'] is not None:
        direction='증가' if prev['change_pct']>=0 else '감소'
        result.append(dict(title=f"지난달 같은 {prev['days']}일 대비 {direction}",
                           body=f"{prev['previous']:,.0f}원 → {prev['current']:,.0f}원 ({prev['change_pct']:+.1f}%)",
                           note='기간 길이를 맞춰 비교한 순지출입니다. 원인을 단정하지 않습니다.'))
    return result

def weekly_export(events):
    """공유용 집계: 개인 식별자는 없지만 익명성을 보장하지 않습니다."""
    if events.empty:return '주차,카테고리,결제건수,순지출_천원단위\n'.encode('utf-8-sig')
    data=events.copy()
    data['주차']=data.date.dt.to_period('W-SUN').dt.start_time.dt.strftime('%Y-%m-%d')
    data['결제건수']=data.gross.gt(0).astype(int)
    g=data.groupby(['주차','category']).agg(결제건수=('결제건수','sum'),net=('net','sum')).reset_index()
    # 드문 카테고리는 묶되 단순 집계만으로 익명성이 확보되었다고 주장하지 않습니다.
    g.loc[g['결제건수']<3,'category']='소수 항목 묶음'
    g=g.groupby(['주차','category'],as_index=False)[['결제건수','net']].sum()
    g['순지출_천원단위']=(g.net/1000).round().astype(int)*1000
    return g.rename(columns={'category':'카테고리'}).drop(columns='net').to_csv(index=False).encode('utf-8-sig')
