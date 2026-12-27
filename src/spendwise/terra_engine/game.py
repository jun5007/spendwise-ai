"""순수 Python 게임 엔진. 가격/상태는 AI 없이 계산하고 저장 파일은 행동을 재생한다."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analysis import ledger, month_bounds
from .calendar_budget import CalendarEntry, MAX_ENTRIES, MAX_MONEY, check_entries, month_days, valid_month
from .terra_models import SavedScene
from .importer import CATEGORIES, SAFE_DETAILS
from .game_events import TEMPLATES, PROTECTED, GOALS, choices

LEGACY_VERSION = 1
CAMPUS_VERSION = 3
CALENDAR_VERSION = 4
VERSION = 5


class GameError(ValueError):
    pass


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)


def valid_category(value):
    if value not in CATEGORIES:
        raise ValueError('허용되지 않은 카테고리입니다.')
    return value


class Pattern(StrictModel):
    category: str
    total: int = Field(ge=0, le=MAX_MONEY)
    count: int = Field(ge=0, le=100_000)
    median: int = Field(ge=0, le=MAX_MONEY)
    weekday_rate: float = Field(ge=0, le=100_000)
    weekend_rate: float = Field(ge=0, le=100_000)
    phase_weights: list[float] = Field(min_length=3, max_length=3)
    fixed_total: int = Field(ge=0, le=MAX_MONEY)
    lower_quartile: int | None = Field(default=None, ge=0, le=MAX_MONEY)
    details: dict[str, int] | None = Field(default=None, max_length=len(SAFE_DETAILS))

    @model_validator(mode='after')
    def safe_details(self):
        counts = self.details or {}
        if any(SAFE_DETAILS.get(label) != self.category or count < 1 for label, count in counts.items()):
            raise ValueError('기록된 범주의 세부 분류와 건수를 확인해 주세요.')
        if sum(counts.values()) > self.count:
            raise ValueError('세부 분류 건수가 전체 건수를 초과합니다.')
        if self.lower_quartile is not None and self.lower_quartile > self.median:
            raise ValueError('하위 결제 금액이 중앙값을 초과합니다.')
        return self

    _cat = field_validator('category')(valid_category)

    @field_validator('phase_weights')
    @classmethod
    def phases(cls, value):
        if any(x < 0 or x > MAX_MONEY for x in value):
            raise ValueError('기간 비중이 올바르지 않습니다.')
        return value


class Profile(StrictModel):
    source_month: str
    observed_days: int = Field(ge=0, le=31)
    full: bool
    mode: Literal['observed', 'example'] = 'observed'
    gross: int = Field(ge=0, le=MAX_MONEY)
    refund: int = Field(ge=0, le=MAX_MONEY)
    net: int = Field(ge=-MAX_MONEY, le=MAX_MONEY)
    patterns: list[Pattern] = Field(max_length=14)
    _month = field_validator('source_month')(valid_month)

    @model_validator(mode='after')
    def unique(self):
        if len({x.category for x in self.patterns}) != len(self.patterns):
            raise ValueError('범주가 중복되었습니다.')
        if self.net != self.gross-self.refund:
            raise ValueError('집계 합계가 일치하지 않습니다.')
        return self


class FixedItem(StrictModel):
    category: str
    amount: int = Field(ge=1, le=MAX_MONEY)
    day: int = Field(ge=1, le=31)
    _cat = field_validator('category')(valid_category)


class GameConfig(StrictModel):
    month: str
    budget: int = Field(ge=1, le=MAX_MONEY)
    reserve: int = Field(ge=0, le=MAX_MONEY)
    daily_food: int = Field(ge=0, le=1_000_000)
    meals_covered: bool = False
    fixed: list[FixedItem] = Field(default_factory=list, max_length=30)
    keep: list[str] = Field(default_factory=list, max_length=14)
    reduce: list[str] = Field(default_factory=list, max_length=14)
    goals: list[str] = Field(default_factory=lambda: [GOALS[0]], min_length=1, max_length=3)
    effort_per_week: int = Field(default=7, ge=0, le=21)
    pricing: Literal['observed'] | None = None
    surprise_limit: int | None = Field(default=None, ge=0, le=2)
    surprises: bool = True
    acknowledge_partial: bool = False
    allocations: dict[str, int] = Field(default_factory=dict)
    protected_amounts: dict[str, int] = Field(default_factory=dict)
    calendar_events: list[CalendarEntry] | None = Field(default=None, min_length=1, max_length=MAX_ENTRIES)
    _month = field_validator('month')(valid_month)

    @field_validator('keep', 'reduce')
    @classmethod
    def cats(cls, value):
        for cat in value:
            valid_category(cat)
        if len(set(value)) != len(value):
            raise ValueError('선택 범주가 중복되었습니다.')
        return value

    @field_validator('goals')
    @classmethod
    def allowed_goals(cls, value):
        if not set(value) <= set(GOALS) or len(value) != len(set(value)):
            raise ValueError('목표 설정을 확인해 주세요.')
        return value

    @field_validator('allocations', 'protected_amounts')
    @classmethod
    def allowed_allocations(cls, value):
        for key, amount in value.items():
            valid_category(key)
            if type(amount) is not int or not 0 <= amount <= MAX_MONEY:
                raise ValueError('배분 금액은 0 이상의 정수여야 합니다.')
        return value

    @model_validator(mode='after')
    def amounts(self):
        if self.reserve > self.budget:
            raise ValueError('예비비는 총예산을 초과할 수 없습니다.')
        if self.daily_food == 0 and not self.meals_covered:
            raise ValueError('식사비가 0원이면 다른 방식으로 식사가 제공되는지 확인해 주세요.')
        if set(self.keep) & set(self.reduce):
            raise ValueError('유지 항목과 줄일 항목은 겹치지 않게 선택해 주세요.')
        if any(x.day > month_days(self.month) for x in self.fixed):
            raise ValueError('고정비 결제일이 선택한 달의 마지막 날보다 큽니다.')
        if not set(self.protected_amounts) <= PROTECTED:
            raise ValueError('필수 항목 설정을 확인해 주세요.')
        if self.calendar_events:
            check_entries(self.calendar_events, month_days(self.month))
        return self


def build_profile(frame, month, coverage_start, coverage_end, complete=False, example=False):
    """집계만 반환. 원문, 거래 ID, 실제 거래별 날짜는 출력에 존재하지 않는다."""
    start, end = month_bounds(month)
    lo, hi = max(start, pd.Timestamp(coverage_start)), min(end, pd.Timestamp(coverage_end))
    days = max(0, (hi-lo).days+1)
    events = ledger(frame)
    actual = events[events.date.between(lo, hi)] if days and not events.empty else events.iloc[:0]
    purchases = frame[frame.included & frame.date.between(lo, hi)].copy() if days else frame.iloc[:0].copy()
    # 판정 시점까지 실제로 취소된 금액만 패턴의 가격에서 제외한다.
    refunded = purchases.refund.where(purchases.refund_date.le(hi), 0)
    purchases['effective'] = (purchases.gross-refunded).clip(lower=0)
    purchases = purchases[purchases.effective.gt(0)]
    dates = pd.date_range(lo, hi) if days else pd.DatetimeIndex([])
    wd = max(1, int((dates.day_of_week < 5).sum()))
    we = max(1, int((dates.day_of_week >= 5).sum()))
    rows = []
    for cat, part in purchases.groupby('category'):
        if cat not in CATEGORIES:
            continue
        var = part[~part.fixed]
        phases = [float(var.loc[((var.date.dt.day-1)//11).clip(upper=2).eq(i), 'effective'].sum()) for i in range(3)]
        rows.append(dict(category=cat, total=int(var.effective.sum()), count=len(var),
                         median=int(var.effective.median()) if len(var) else 0,
                         lower_quartile=int(var.effective.quantile(.25)) if len(var) >= 4 else None,
                         details={str(label):int(n) for label, n in var.detail.value_counts().items()
                                  if label != cat and SAFE_DETAILS.get(label) == cat} or None,
                         weekday_rate=float((var.date.dt.day_of_week < 5).sum()/wd),
                         weekend_rate=float((var.date.dt.day_of_week >= 5).sum()/we),
                         phase_weights=phases, fixed_total=int(part.loc[part.fixed, 'effective'].sum())))
    gross, refund = int(actual.gross.sum()), int(actual.refund.sum())
    return Profile(source_month=month, observed_days=days,
                   full=bool(complete and lo == start and hi == end),
                   mode='example' if example else 'observed', gross=gross, refund=refund,
                   net=gross-refund, patterns=rows).model_dump(exclude_none=True)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _validated(profile, config):
    try:
        p = Profile.model_validate(profile)
        c = GameConfig.model_validate(config)
    except ValueError as exc:
        raise GameError(str(exc)) from None
    if p.observed_days < 1 or not p.patterns:
        raise GameError('선택한 기간에 분석할 결제가 없습니다. 다른 월이나 합성 예제를 선택해 주세요.')
    if not p.full and not c.acknowledge_partial:
        raise GameError('불완전한 기간의 패턴을 사용하는 것에 확인이 필요합니다.')
    return p, c


def _split(total, weights):
    """원 단위 최대나머지 방식. 합계는 입력 total과 항상 같다."""
    if not weights:
        return []
    if sum(weights) <= 0:
        weights = [1]*len(weights)
    exact = [total*w/sum(weights) for w in weights]
    vals = [math.floor(x) for x in exact]
    for i in sorted(range(len(vals)), key=lambda j: (exact[j]-vals[j], -j), reverse=True)[:total-sum(vals)]:
        vals[i] += 1
    return vals


def make_plan(profile, config, seed=1):
    p, c = _validated(profile, config)
    if type(seed) is not int or not 0 <= seed <= 2**31-1:
        raise GameError('시드는 0 ~ 2147483647 정수입니다.')
    rng = random.Random(seed)
    days = month_days(c.month)
    dates = pd.date_range(c.month+'-01', periods=days)
    occupied = [0]*days
    events = []
    # 예산이 달라져도 가격과 발생 횟수를 바꾸지 않는다.
    active = []
    for row in p.patterns:
        total = round(row.total*days/p.observed_days)
        if row.category == '식비':
            total = max(0, total-c.daily_food*days)
        # 새 고정비는 변동 패턴에서 해당 금액을 대체. 기존 고정비 제안분은 이미 제외됨.
        extra_fixed = max(0, sum(x.amount for x in c.fixed if x.category == row.category)-row.fixed_total)
        total = max(0, total-extra_fixed)
        if row.category in c.protected_amounts:
            total = c.protected_amounts[row.category]
        if total > 0:
            count = max(1, round(row.count*days/p.observed_days))
            active.append((row, total, min(days, count)))
    raw_counts = [x[2] for x in active]
    max_events = days*2
    counts = raw_counts if sum(raw_counts) <= max_events else [1+x for x in _split(max_events-len(active), raw_counts)]
    for (row, total, _), count in zip(active, counts):
        count = min(count, total)
        amounts = _split(total, [rng.uniform(.8, 1.2) for _ in range(count)])
        templates = TEMPLATES[row.category].copy()
        rng.shuffle(templates)
        for j, amount in enumerate(amounts):
            available = [i for i in range(days) if occupied[i] < 2]
            weights = []
            for i in available:
                weekday_rate = row.weekend_rate if dates[i].weekday() >= 5 else row.weekday_rate
                phase = min(2, i*3//days)
                phase_weight = (row.phase_weights[phase]+1)/(sum(row.phase_weights)+3)
                weights.append((weekday_rate+.1)*(phase_weight+.05))
            chosen = rng.choices(available, weights=weights, k=1)[0]
            occupied[chosen] += 1
            title, body = templates[j % len(templates)]
            protected = row.category in PROTECTED
            options = choices(row.category, amount, protected)
            # New games can scale a smaller basket to the observed lower-price tier.
            # The event baseline already excludes protected basic food and fixed costs.
            if c.pricing and not protected and row.lower_quartile and row.lower_quartile < row.median:
                options[1]['cost'] = max(1, amount * row.lower_quartile // row.median)
            events.append(dict(id=f'p{CATEGORIES.index(row.category)}-{j}', day=chosen+1,
                               category=row.category, title=title, body=body,
                               kind='protected' if protected else 'choice', baseline=amount,
                               options=options))
    surprise_count = c.surprise_limit if c.pricing and c.surprise_limit is not None else 2
    if c.surprises:
        for j, day in enumerate(sorted(rng.sample(range(3, days), surprise_count))):
            cost = rng.choice([3000, 5000, 8000, 10000])
            events.append(dict(id=f'u{j}', day=day, category='기타', kind='surprise', baseline=cost,
                               title=['작은 수선이 필요한 날', '준비물을 보완하는 날'][j],
                               body='게임용 돌발 상황입니다. 실제 내역에서 예측한 사건이 아닙니다. 비용은 최대 10,000원입니다.',
                               options=[dict(id='save', label='직접 준비·수선하기', cost=0, effort=1, enjoyment=0),
                                        dict(id='small', label='필요한 부분만 해결', cost=cost//2, effort=0, enjoyment=0),
                                        dict(id='usual', label='편리하게 해결', cost=cost, effort=0, enjoyment=0)]))
    events.sort(key=lambda x: (x['day'], x['id']))
    mandatory = []
    for day in range(1, days+1):
        if c.daily_food:
            mandatory.append(dict(id=f'food-{day}', day=day, category='식비', cost=c.daily_food, title='확보한 기본 식사비', kind='essential'))
    for i, item in enumerate(c.fixed):
        mandatory.append(dict(id=f'fixed-{i}', day=item.day, category=item.category, cost=item.amount,
                              title=f'{item.category} 고정비', kind='fixed'))
    for event in events:
        if event['kind'] == 'protected':
            mandatory.append(dict(id=event['id'], day=event['day'], category=event['category'],
                                  cost=event['baseline'], title=event['title'], kind='protected'))
    mandatory.sort(key=lambda x: (x['day'], x['id']))
    required = sum(x['cost'] for x in mandatory)
    available = c.budget-c.reserve-required
    variable = [x for x in events if x['kind'] != 'protected']
    targets = {cat: sum(x['baseline'] for x in variable if x['category'] == cat) for cat in CATEGORIES}
    targets = {k: v for k, v in targets.items() if v}
    alloc_cats = list(targets) or ['기타']
    automatic = dict(zip(alloc_cats, _split(max(0, available), [targets.get(k, 1) for k in alloc_cats])))
    return dict(events=variable, mandatory=mandatory, required=required, flexible=available,
                suggested_allocations=automatic, days=days,
                baseline=required+sum(x['baseline'] for x in variable))


def new_game(profile, config, seed=1, *, version=None):
    p, c = _validated(profile, config)
    if version is None:
        version = VERSION if c.pricing else LEGACY_VERSION
    if (type(version) is not int or version not in (1, 2, CAMPUS_VERSION, CALENDAR_VERSION, VERSION)
            or (version >= 2) != (c.pricing == 'observed')
            or (version < CALENDAR_VERSION and c.calendar_events)
            or (version == CALENDAR_VERSION and (not c.calendar_events or any(e.title for e in c.calendar_events)))):
        raise GameError('저장 버전과 가격 방식 또는 일정 형식을 확인해 주세요.')
    plan = make_plan(p.model_dump(exclude_none=True), c.model_dump(exclude_none=True), seed)
    if plan['flexible'] < 0:
        raise GameError(f"필수·계획 지출과 예비비에 {-plan['flexible']:,}원이 부족합니다. 예산이나 확인한 계획을 수정해 주세요.")
    allocations = c.allocations or plan['suggested_allocations']
    if sum(allocations.values()) != plan['flexible']:
        raise GameError(f"선택 소비 배분 합계는 {plan['flexible']:,}원이어야 합니다.")
    c.allocations = allocations
    snapshot = p.model_dump(exclude_none=True)
    if not c.pricing:
        for row in snapshot['patterns']:
            row.pop('details', None)
            row.pop('lower_quartile', None)
    state = dict(version=version, profile=snapshot,
                 config=c.model_dump(exclude_none=True), seed=seed,
                 plan=plan, day=1, status='playing', ledger=[], resolved=[], actions=[],
                 effort_used={}, enjoyment={}, source_fingerprint=fingerprint(snapshot))
    _settle(state)
    return state


def _settle(state):
    """당일의 기본/고정/보호 지출을 정확히 한 번 자동 반영."""
    paid = {x['id'] for x in state['ledger']}
    for item in state['plan']['mandatory']:
        if item['day'] <= state['day'] and item['id'] not in paid:
            if item['cost'] > remaining(state):
                raise GameError('필수 지출을 처리할 잔액이 부족합니다.')
            state['ledger'].append(copy.deepcopy(item))
            paid.add(item['id'])


def remaining(state):
    return state['config']['budget']-sum(x['cost'] for x in state['ledger'])


def unpaid_required(state):
    paid = {x['id'] for x in state['ledger']}
    return sum(x['cost'] for x in state['plan']['mandatory'] if x['id'] not in paid)


def money_status(state):
    balance = remaining(state)
    reserved = unpaid_required(state)
    available = max(0, balance-reserved)
    reserve_left = min(state['config']['reserve'], available)
    days = state['plan']['days']-state['day']+1 if state['status'] == 'playing' else 0
    return dict(remaining=balance, required=reserved, available=available, reserve_left=reserve_left,
                spendable=max(0, available-reserve_left), days=days,
                daily=max(0, available-reserve_left)//days if days else 0)


def todays_events(state):
    return [e for e in state['plan']['events'] if e['day'] == state['day']]


def pending_events(state):
    done = set(state['resolved'])
    return [e for e in todays_events(state) if e['id'] not in done]


def effort_left(state):
    week = str((state['day']-1)//7)
    return state['config']['effort_per_week']-state['effort_used'].get(week, 0)


def option_reason(state, event, option):
    if state['status'] != 'playing' or event['day'] != state['day']:
        return '오늘의 선택이 아닙니다.'
    if event['id'] in state['resolved']:
        return '이미 반영한 선택입니다.'
    if option['effort'] > effort_left(state):
        return '이번 주 준비 여력이 부족합니다. 다른 선택을 비교해 보세요.'
    if option['cost'] > money_status(state)['available']:
        return '남은 필수 지출을 확보하면 이 금액을 쓸 수 없습니다.'
    return ''


def choose(state, event_id, option_id):
    # 재전송은 무해하게 처리. 다른 옵션으로 덮어쓰지 않는다.
    if event_id in state['resolved']:
        return state
    event = next((e for e in pending_events(state) if e['id'] == event_id), None)
    if event is None:
        raise GameError('현재 선택할 수 있는 상황이 아닙니다.')
    option = next((o for o in event['options'] if o['id'] == option_id), None)
    if option is None:
        raise GameError('선택지를 확인해 주세요.')
    reason = option_reason(state, event, option)
    if reason:
        raise GameError(reason)
    state['ledger'].append(dict(id=event_id, day=state['day'], category=event['category'],
                                cost=option['cost'], title=event['title'], kind=event['kind'],
                                choice=option['label'], option=option_id, baseline=event['baseline']))
    state['resolved'].append(event_id)
    week = str((state['day']-1)//7)
    state['effort_used'][week] = state['effort_used'].get(week, 0)+option['effort']
    state['enjoyment'][event['category']] = state['enjoyment'].get(event['category'], 0)+option['enjoyment']
    state['actions'].append(dict(kind='choose', event=event_id, option=option_id))
    return state


def finish_day(state, expected_day):
    if state['day'] != expected_day or state['status'] != 'playing':
        return state
    if pending_events(state):
        raise GameError('오늘의 선택을 먼저 마쳐 주세요.')
    state['actions'].append(dict(kind='next', day=expected_day))
    if state['day'] == state['plan']['days']:
        state['status'] = 'completed'
    else:
        state['day'] += 1
        _settle(state)
    return state


def emergency_day(state):
    """선택을 감당할 수 없으면 실패 결과로 종료. 돈이나 준비 여력을 생성하지 않는다."""
    if state['status'] != 'playing':
        return
    pending = pending_events(state)
    if not pending or all(any(not option_reason(state, e, o) for o in e['options']) for e in pending):
        raise GameError('아직 가능한 선택이 있습니다.')
    state['status'] = 'insufficient'
    state['actions'].append(dict(kind='stop', day=state['day']))


def category_results(state):
    rows = []
    for cat in CATEGORIES:
        actual = sum(x['cost'] for x in state['ledger'] if x['category'] == cat)
        planned = sum(x['cost'] for x in state['plan']['mandatory'] if x['category'] == cat)
        baseline = planned+sum(x['baseline'] for x in state['plan']['events'] if x['category'] == cat)
        target = planned+state['config']['allocations'].get(cat, 0)
        if actual or target or baseline:
            rows.append(dict(category=cat, target=target, actual=actual, baseline=baseline))
    return rows


def goals_status(state):
    status = money_status(state)
    result = []
    for goal in state['config']['goals']:
        if goal == GOALS[0]:
            result.append(dict(goal=goal, passed=state['status']=='completed' and remaining(state)>=0,
                               detail='월말까지 모든 계획 지출과 선택을 처리'))
        elif goal == GOALS[1]:
            result.append(dict(goal=goal, passed=status['reserve_left']>=state['config']['reserve'],
                               detail=f"예비비 {status['reserve_left']:,} / {state['config']['reserve']:,}원"))
        else:
            opportunities = [x for x in state['plan']['events'] if x['category'] in state['config']['keep'] and x['kind']=='choice']
            possible = len(opportunities)*2
            earned = sum(state['enjoyment'].get(cat, 0) for cat in state['config']['keep'])
            result.append(dict(goal=goal, passed=bool(possible and earned>=math.ceil(possible*.5)),
                               detail=f'유지 항목 경험 점수 {earned} / {possible} (목표 50%)' if possible else '해당 선택 상황이 없어 평가하지 않음'))
    return result


class Action(StrictModel):
    kind: Literal['choose', 'next', 'stop']
    event: str | None = Field(default=None, max_length=30)
    option: Literal['save', 'small', 'usual', 'planned'] | None = None
    day: int | None = Field(default=None, ge=1, le=31)


class SavedGame(StrictModel):
    version: Literal[1, 2, 3, 4, 5]
    profile: Profile
    config: GameConfig
    seed: int = Field(ge=0, le=2**31-1)
    actions: list[Action] = Field(max_length=160)
    ai_scenes: dict[str, SavedScene] | None = Field(default=None, max_length=64)


def save_game(state):
    data = {k: state[k] for k in ('version', 'profile', 'config', 'seed', 'actions')}
    if state.get('ai_scenes'):
        data['ai_scenes'] = state['ai_scenes']
    return json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')


def load_game(content):
    if len(content) > 1_500_000:
        raise GameError('게임 저장 파일은 1.5 MB 이하만 읽을 수 있습니다.')
    try:
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('중복된 키')
                result[key] = value
            return result
        data = json.loads(content.decode('utf-8-sig'), object_pairs_hook=unique_pairs)
        stored = SavedGame.model_validate(data)
        state = new_game(stored.profile.model_dump(exclude_none=True), stored.config.model_dump(exclude_none=True),
                         stored.seed, version=stored.version)
        if stored.ai_scenes:
            order = [e['id'] for e in sorted(state['plan']['events'], key=lambda e:e['day'])]
            if stored.version < 5 or not set(stored.ai_scenes) <= set(order):
                raise ValueError('저장된 AI 장면의 버전이나 일정이 맞지 않아요.')
            for event_id, entry in stored.ai_scenes.items():
                if entry.previous is not None and (order.index(event_id) == 0 or order[order.index(event_id)-1] != entry.previous):
                    raise ValueError('이어지는 장면의 순서가 맞지 않아요.')
            state['ai_scenes'] = {key:value.model_dump(exclude_none=True) for key,value in stored.ai_scenes.items()}
        for action in stored.actions:
            before = len(state['actions'])
            if action.kind == 'choose' and action.event is not None and action.option is not None and action.day is None:
                choose(state, action.event, action.option)
            elif action.kind == 'next' and action.day is not None and action.event is None and action.option is None:
                finish_day(state, action.day)
            elif action.kind == 'stop' and action.day == state['day'] and action.event is None and action.option is None:
                emergency_day(state)
            else:
                raise ValueError('행동 형식')
            if len(state['actions']) != before+1:
                raise ValueError('중복 또는 순서 오류')
        return state
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        raise GameError('저장 파일 형식·버전 또는 행동 순서가 올바르지 않습니다. 소비노트에서 받은 JSON을 사용해 주세요.') from None
