"""Privacy-preserving adapter to Kim Minchan's original replayable game engine.

The imported source game is isolated under terra_engine; no original bank rows,
merchant names, memo or password is transferred into its profile or save data.
"""
from __future__ import annotations
from datetime import date
import pandas as pd
from .analysis import spending_only
from .terra_engine.game import new_game, load_game, save_game, money_status, GameError
from .terra_engine.game_setup import automatic_profile, automatic_setup

MAP={
 '식비':'식비','카페':'카페·간식','교통':'교통','쇼핑':'쇼핑',
 '여가':'문화·여가','주거/통신':'통신·구독','교육':'교육',
 '의료':'의료·건강','금융수수료':'기타','기타':'기타'
}

def to_terra_aggregatable(frame:pd.DataFrame|None, *, as_of:date|None=None) -> pd.DataFrame:
    cols=['id','date','category','detail','gross','refund','refund_date','kind','included','fixed','duplicate_candidate','review']
    if frame is None or frame.empty:
        return pd.DataFrame(columns=cols)
    spend=spending_only(frame).copy()
    spend['date']=pd.to_datetime(spend['거래일시'],errors='coerce').dt.normalize()
    spend['gross']=pd.to_numeric(spend['출금액'],errors='coerce')
    now=as_of or date.today()
    spend=spend.loc[spend['date'].notna() & spend['gross'].gt(0) & spend['gross'].le(1_000_000_000) & spend['date'].dt.date.le(now)].copy()
    if spend.empty:
        return pd.DataFrame(columns=cols)
    out=pd.DataFrame(index=range(len(spend)))
    out['id']=range(1,len(spend)+1)
    out['date']=spend['date'].to_numpy()
    out['category']=spend['소비카테고리'].map(MAP).fillna('기타').to_numpy()
    out['detail']=out['category']
    out['gross']=spend['gross'].round().astype('int64').to_numpy()
    out['refund']=0
    out['refund_date']=pd.NaT
    out['kind']='소비'
    out['included']=True
    out['fixed']=False  # unknown; never claim a payment is fixed
    out['duplicate_candidate']=False
    out['review']=False
    return out[cols]

def make_terra_game(frame:pd.DataFrame|None,budget:int,seed:int=42,*,month:str|None=None) -> dict:
    converted=to_terra_aggregatable(frame)
    if converted.empty:
        raise GameError('게임에 사용할 포함 소비가 없습니다. 가상 데이터로 시작해 주세요.')
    profile=automatic_profile(converted,example=bool(frame is not None and frame.attrs.get('synthetic',False)))
    # Original source behavior: derive next game month from observed month unless manually selected.
    setup=automatic_setup(profile,int(budget),int(seed),month=month)
    return new_game(setup['profile'],setup['config'],setup['seed'])

__all__=['to_terra_aggregatable','make_terra_game','load_game','save_game','money_status','GameError']
