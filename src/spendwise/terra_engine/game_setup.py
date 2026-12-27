"""예산 하나로 만드는 게임 설정. 실제 소비 사실과 게임용 가정을 구분한다."""
from __future__ import annotations

import pandas as pd

from .game import GameError, build_profile, make_plan, month_days, MAX_MONEY
from .game_events import GOALS, PROTECTED


def automatic_profile(frame, report=None, example=False):
    """자료 범위 안에서 결제가 있는 가장 최근 완전한 월, 없으면 최근 월."""
    if frame is None or frame.empty:
        raise GameError('소비내역을 업로드하거나 합성 예제로 체험해 주세요.')
    report = report or {}
    coverage = report.get('coverage')
    try:
        lo, hi = (pd.Timestamp(x).normalize() for x in coverage) if coverage else (
            frame.date.min().normalize(), frame.date.max().normalize())
        if pd.isna(lo) or pd.isna(hi) or lo > hi:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        lo, hi = frame.date.min().normalize(), frame.date.max().normalize()
        coverage = None
    # 빈 월을 순회하지 않는다. 환불만 남은 월도 build_profile에서 걸러진다.
    months = sorted(frame.loc[frame.included & frame.date.between(lo, hi), 'date']
                    .dt.strftime('%Y-%m').unique(), reverse=True)
    recent = None
    for month in months:
        profile = build_profile(frame, month, lo, hi, bool(coverage), example)
        if not profile['patterns']:
            continue
        recent = recent or profile
        if profile['full']:
            return profile
    if recent:
        return recent
    raise GameError('분석에 포함된 결제 내역이 없습니다. 데이터 화면에서 내역을 확인해 주세요.')


def next_game_month(profile):
    source = pd.Period(profile['source_month'], freq='M')
    return min(source + 1, pd.Period('2100-12', freq='M')).strftime('%Y-%m')


def automatic_setup(profile, budget, seed=42, *, month=None):
    """가격·식사비를 목표 예산에 맞춰 왜곡하지 않는다. 예비비만 여유 내에서 배정."""
    if type(budget) is not int or not 1 <= budget <= MAX_MONEY:
        raise GameError('예산은 1원부터 10억 원 사이의 정수로 입력해 주세요.')
    target = next_game_month(profile) if month is None else month
    days = month_days(target)
    observed = max(1, profile['observed_days'])
    food = next((p['total'] for p in profile['patterns'] if p['category'] == '식비'), 0)
    # 내역에 식비가 없다면 기록 누락/외부 식사 제공을 추측하지 않고 게임용 기본값 사용.
    daily_food = max(1000, min(10000, int(food / observed * .55) // 100 * 100)) if food else 5000
    fixed = [dict(category=p['category'], amount=p['fixed_total'], day=1)
             for p in profile['patterns'] if p['fixed_total'] > 0]
    protected = {p['category']: round(p['total'] * days / observed)
                 for p in profile['patterns'] if p['category'] in PROTECTED and p['total'] > 0}
    config = dict(month=target, budget=budget, reserve=0, daily_food=daily_food,
                  meals_covered=False, fixed=fixed, protected_amounts=protected,
                  keep=[], reduce=[], goals=GOALS[:2], effort_per_week=7,
                  pricing='observed', surprises=False, acknowledge_partial=not profile['full'])
    base_plan = make_plan(profile, config, seed)
    pattern_count = len(base_plan['events'])
    observed_choices = sum(r['count'] for r in profile['patterns'] if r['category'] not in PROTECTED)
    config['surprise_limit'] = min(2, min(pattern_count, observed_choices) // 9)
    config['surprises'] = bool(config['surprise_limit'])
    # 5%, 최대 5만원. 필수 지출을 빼고 남는 금액보다 많이 묶지 않는다.
    config['reserve'] = min(50_000, (budget * 5 // 100) // 100 * 100,
                            max(0, budget - base_plan['required']))
    plan = make_plan(profile, config, seed)
    notes = [
        '기준 월은 조회기간에 온전히 포함된 가장 최근 결제 월을 우선 선택합니다.',
        f'기본 식사비는 하루 {daily_food:,}원입니다. ' + (
            '기록된 변동 식비의 일평균 55%를 참고한 게임용 가정입니다 (1천~1만원).'
            if food else '식비 기록이 없어 게임용 가정 5천 원을 적용했습니다.'),
        '고정비로 표시된 금액은 중복 없이 이어받아 게임 첫날에 결제합니다. 실제 결제일을 예측하지 않습니다.',
        '교육·건강·주거·통신 금액은 기록된 규모로 자동 반영합니다. 실제 다음 달 청구액은 다를 수 있습니다.',
        f"기록 기반 상황 {pattern_count}개, 가상 돌발 상황 {config['surprise_limit']}개입니다. 돌발 상황은 기록 기반 상황 9개당 최대 1개, 한 달 최대 2개입니다.",
        '목표는 예산 안에서 완주·예비비 유지이며, 직접 준비할 여력은 매주 7회 주어집니다.',
    ]
    if not profile['full']:
        notes.append(f"부분 자료 {profile['observed_days']}일을 한 달로 환산한 가상 연습입니다. 기록이 완전하다고 간주하지 않습니다.")
    return dict(profile=profile, config=config, plan=plan, seed=seed, notes=notes,
                minimum_budget=plan['required'])
