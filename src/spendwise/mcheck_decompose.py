# Adapted from Son Chaeyoung M-CHECK (MIT License).
# Attribution and license: third_party/M_CHECK_LICENSE.txt
"""지출 증가를 세 조각으로 나눕니다.

카테고리마다 월평균 기준으로
  n = 결제 횟수, a = 건당 금액, E = n × a,  p = 물가 배율(요즘 ÷ 예전)

  물가 몫   = E0 × (p − 1)            같은 걸 같은 만큼 사도 더 드는 돈
  횟수 몫   = (n1 − n0) × a0 × p      더 자주(덜 자주) 산 만큼
  고급화 몫 = n1 × (a1 − a0 × p)      물가보다 더 비싼(싼) 걸 고른 만큼
  세 몫의 합 = E1 − E0  (항상 정확히 일치)

'내 탓' = 횟수 몫 + 고급화 몫.
"""
from __future__ import annotations

import pandas as pd

# 고정 요금형: 횟수·건당으로 나누는 게 의미가 없어 '내 탓'을 전부 '요금·구독 변화'로 봅니다.
BILLS = {'통신·구독', '주거·공과금', '주거/통신'}


def monthly(tx: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(월×카테고리 순지출, 월×카테고리 결제 횟수). 취소(음수)는 금액에서만 빠지고 횟수엔 안 셉니다."""
    t = tx.assign(month=tx['date'].dt.to_period('M'))
    spend = t.pivot_table(index='month', columns='category', values='amount', aggfunc='sum', fill_value=0)
    count = t[t['amount'] > 0].pivot_table(index='month', columns='category', values='amount',
                                            aggfunc='count', fill_value=0)
    full = pd.period_range(spend.index.min(), spend.index.max(), freq='M')
    return spend.reindex(full, fill_value=0), count.reindex(index=full, columns=spend.columns, fill_value=0)


def split(spend: pd.DataFrame, count: pd.DataFrame, base_months, cmp_months, ratios: dict[str, float]) -> pd.DataFrame:
    e0 = spend.reindex(list(base_months)).fillna(0).mean()
    e1 = spend.reindex(list(cmp_months)).fillna(0).mean()
    n0 = count.reindex(list(base_months)).fillna(0).mean()
    n1 = count.reindex(list(cmp_months)).fillna(0).mean()
    rows = []
    for c in spend.columns:
        E0, E1, N0, N1 = float(e0.get(c, 0)), float(e1.get(c, 0)), float(n0.get(c, 0)), float(n1.get(c, 0))
        if E0 == 0 and E1 == 0:
            continue
        p = float(ratios.get(c, ratios.get('기타', 1.0)))
        price = E0 * (p - 1)
        if c in BILLS:
            a0 = E0 / N0 if N0 else None
            a1 = E1 / N1 if N1 else None
            freq, upgrade = E1 - E0 * p, 0.0
        elif N0 > 0 and N1 > 0:
            a0, a1 = E0 / N0, E1 / N1
            freq = (N1 - N0) * a0 * p
            upgrade = N1 * (a1 - a0 * p)
        elif N0 == 0:            # 예전엔 없던 지출 → 전부 횟수
            a0, a1 = None, (E1 / N1 if N1 else None)
            freq, upgrade = E1 - E0 * p, 0.0
        else:                    # 요즘은 안 함
            a0, a1 = E0 / N0, None
            freq, upgrade = E1 - E0 * p, 0.0
        rows.append({'category': c, 'base': E0, 'compare': E1, 'ratio': p,
                     'n0': N0, 'n1': N1, 'a0': a0, 'a1': a1,
                     'same_as_before': E0 * p, 'change': E1 - E0,
                     'price': price, 'freq': freq, 'upgrade': upgrade, 'mine': freq + upgrade})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values('change', key=lambda s: s.abs(), ascending=False).reset_index(drop=True)


def summarize(r: pd.DataFrame) -> dict:
    if r.empty:
        return dict(base=0, compare=0, change=0, price=0, freq=0, upgrade=0, mine=0, personal=None)
    base = r['base'].sum()
    return dict(base=base, compare=r['compare'].sum(), change=r['change'].sum(), price=r['price'].sum(),
                freq=r['freq'].sum(), upgrade=r['upgrade'].sum(), mine=r['mine'].sum(),
                personal=(r['same_as_before'].sum() / base - 1) if base > 0 else None)


def verdict(row: dict) -> str:
    c, chg = row['category'], row['change']
    w = lambda x: f'{abs(x):,.0f}원'
    if abs(chg) < 1000 and abs(row['mine']) < 1000:
        return f'**{c}**: 거의 그대로예요.'
    if c in BILLS:
        extra = f" · 요금·구독 변화 {'+' if row['mine'] >= 0 else '−'}{w(row['mine'])} (월 {row['n0']:.0f}건 → {row['n1']:.0f}건)" \
            if abs(row['mine']) >= 500 else ''
        return f"**{c}**: 월 {w(chg)} {'늘었' if chg > 0 else '줄었'}어요. 물가 +{w(row['price'])}{extra}"
    if row['n0'] == 0:
        return f'**{c}**: 예전엔 없던 지출이에요. 월 {w(chg)} 새로 생겼어요.'
    if row['n1'] == 0:
        return f'**{c}**: 요즘은 안 써요. 월 {w(chg)} 줄었어요.'
    head = f'**{c}**: 월 {w(chg)} {"늘었" if chg > 0 else "줄었"}어요.'
    parts = []
    if abs(row['price']) >= 500:
        parts.append(f'물가 {"+" if row["price"] > 0 else "−"}{w(row["price"])}')
    if abs(row['freq']) >= 500:
        parts.append(f'{"더 자주 가서 +" if row["freq"] > 0 else "덜 자주 가서 −"}{w(row["freq"])} '
                     f'(월 {row["n0"]:.1f}회 → {row["n1"]:.1f}회)')
    if abs(row['upgrade']) >= 500:
        if row['upgrade'] > 0:
            label = '더 비싼 걸 골라서 +'
        elif row['a1'] > row['a0']:
            label = '건당 값이 물가만큼은 안 올라서 −'
        else:
            label = '더 싼 걸 골라서 −'
        parts.append(f'{label}{w(row["upgrade"])} (건당 {row["a0"]:,.0f}원 → {row["a1"]:,.0f}원)')
    tail = ' · '.join(parts)
    if chg > 0 and row['price'] >= chg:
        return f'{head} 전부 물가 탓이에요. ({tail})'
    return f'{head} {tail}' if tail else head
