"""Five-team merged flow: no original bank names or hidden API use."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from spendwise.integrated_planner import build_month_plan
from spendwise.team_integration import (
    budget_dashboard, mcheck_comparison, price_adjusted_schedule,
    unified_feedback, combined_report,
)
from spendwise.terra_adapter import to_terra_aggregatable, make_terra_game, save_game, load_game, money_status
from spendwise.terra_engine.game import pending_events, choose, finish_day, option_reason, GameError


@pytest.fixture(scope='module')
def loaded():
    from spendwise.parsers import parse_bank_excel
    p=Path(__file__).parents[1]/'data/samples/sample_kakao_bank.xlsx'
    value=parse_bank_excel(p.read_bytes(),'카카오뱅크')
    value['거래내용']='비공개 상호명 000'
    return value


def test_dashboard_restricts_month_and_future(loaded):
    before=loaded.copy(deep=True)
    result=budget_dashboard(loaded,month='2026-10',budget=700000,as_of=date(2026,10,20))
    assert result['observed_spent']>0
    actual=loaded[(loaded['거래일시'].dt.date<=date(2026,10,20)) &
        (loaded['거래일시'].dt.date>=date(2026,10,1)) & loaded['소비포함여부']]
    assert result['observed_spent']==int(actual['출금액'].sum())
    pd.testing.assert_frame_equal(loaded,before)


def test_dashboard_future_month_has_no_observation(loaded):
    res=budget_dashboard(loaded,month='2027-02',budget=600000,as_of=date(2026,12,2))
    assert res['observed_spent']==0
    assert res['remaining']==600000
    assert res['projected_month_end'] is None


def test_dashboard_unknown_coverage_does_not_predict(loaded):
    res=budget_dashboard(loaded,month='2026-10',budget=400000,as_of=date(2026,10,20))
    assert res['projected_month_end'] is None


def test_dashboard_spending_exclusions():
    frame=pd.DataFrame({'거래일시':pd.to_datetime(['2026-12-01','2026-12-01','2026-12-05']),
      '출금액':[10000,900000,50000],'소비포함여부':[True,False,True],
      '소비카테고리':['식비']*3,'거래내용':['은행 민감 제목']*3})
    res=budget_dashboard(frame,month='2026-12',budget=70000,as_of=date(2026,12,2))
    assert res['observed_spent']==10000
    assert res['remaining']==60000


def test_mcheck_actual_source_equation(loaded):
    out=mcheck_comparison(loaded,'2026-07','2026-09')
    assert len(out['detail'])>0
    assert abs(out['residual'])<1e-6
    assert set(['price','freq','upgrade']).issubset(out['detail'].columns)
    assert out['source']


def test_mcheck_rejects_invalid_or_partial(loaded):
    with pytest.raises(ValueError):
        mcheck_comparison(loaded,'2026-09','2026-07')
    with pytest.raises(ValueError):
        mcheck_comparison(loaded,'2026-09','2026-09')
    with pytest.raises(ValueError):
        mcheck_comparison(loaded,'2026-08','2026-10')


@pytest.mark.parametrize('pct',[0,5,-20,40])
def test_schedule_price_is_what_if_only(loaded,pct):
    plan=build_month_plan(loaded,[],month='2026-12',as_of=date(2026,12,2),monthly_budget=700000)
    orig=dict(plan)
    out=price_adjusted_schedule(plan,pct)
    assert out['baseline']==0 and out['difference']==0
    assert plan==orig


def test_schedule_price_shortfall_and_bound():
    plan={'future_expected':100000,'after_protected':85000}
    out=price_adjusted_schedule(plan,20)
    assert out['hypothetical_cost']==120000 and out['unfunded_if_unchanged']==35000
    with pytest.raises(ValueError):price_adjusted_schedule(plan,float('nan'))
    with pytest.raises(ValueError):price_adjusted_schedule(plan,True)


def test_terra_adapter_aggregated_no_transaction_names(loaded):
    result=to_terra_aggregatable(loaded)
    assert set(['date','category','gross','fixed','included']).issubset(result.columns)
    assert '거래내용' not in result.columns
    assert '비공개 상호명' not in str(result)
    assert len(result)==int(loaded['소비포함여부'].sum())
    assert result['fixed'].eq(False).all()


def test_terra_game_starts_and_replays(loaded):
    game=make_terra_game(loaded,750000,seed=42)
    assert game['version']==5 and game['status']=='playing'
    assert game['profile']['patterns']
    assert '비공개 상호명' not in str(game)
    for _ in range(31):
        if game['status']!='playing':break
        for item in list(pending_events(game)):
            option=next((o for o in item['options'] if not option_reason(game,item,o)),None)
            if option is None:
                break
            choose(game,item['id'],option['id'])
        if pending_events(game):break
        finish_day(game,game['day'])
    data=save_game(game)
    assert b'\xeb\xb9\x84\xea\xb3\xb5\xea\xb0\x9c' not in data
    restored=load_game(data)
    assert restored['actions']==game['actions']
    assert restored['ledger']==game['ledger']
    assert money_status(restored)==money_status(game)


def test_terra_save_detects_tampering(loaded):
    game=make_terra_game(loaded,750000)
    save=save_game(game)
    with pytest.raises(GameError):
        load_game(save.replace(b'"seed":42',b'"seed":-1'))


def test_unified_coach_and_report_private_safe(loaded):
    dash=budget_dashboard(loaded,month='2026-12',budget=700000,as_of=date(2026,12,2))
    plan=build_month_plan(loaded,[{'날짜':'2026-12-12','일정명':'사적인 동아리 이름 ABC','예상지출':20000}],
        month='2026-12',as_of=date(2026,12,2),monthly_budget=700000)
    match=mcheck_comparison(loaded,'2026-07','2026-09')
    notes=unified_feedback(dash,plan,mcheck=match,game={'remaining':450000})
    report=combined_report(dash,plan,mcheck=match,game={'remaining':450000})
    assert len(notes)>=4 and '450,000원' in report
    assert '비공개 상호명' not in report and '동아리 이름 ABC' not in report
    assert '일정명' in report


def test_mcheck_monthly_spend_equals_component_total(loaded):
    m=mcheck_comparison(loaded,'2026-07','2026-09')
    t=m['totals']
    assert abs(t['change']-(t['price']+t['freq']+t['upgrade']))<1e-6


def test_title_based_schedule_intent_local_only():
    from spendwise.planner_ui import event_suggestion
    out=event_suggestion('학과 회식 회비 2만원')
    assert out['category']=='식비' and out['explicit']==20000
    out=event_suggestion('영화 관람 무료')
    assert out['explicit']==0


def test_game_adapter_excludes_future_rows():
    from spendwise.terra_adapter import to_terra_aggregatable
    frame=pd.DataFrame({'거래일시':pd.to_datetime(['2026-12-01','2026-12-11']),
        '출금액':[10000,500000],'소비포함여부':[True,True],
        '소비카테고리':['식비','식비']})
    mapped=to_terra_aggregatable(frame,as_of=date(2026,12,2))
    assert len(mapped)==1 and int(mapped['gross'].sum())==10000
