"""등록한 일정에만 예산을 잡는다. 추천은 계획이며 게임 원장에 결제를 만들지 않는다."""
from __future__ import annotations

import calendar
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .terra_models import ScheduleReading
from .event_intent import ACTIVITIES, classify_event, clean_title, mixed_free_event, stated_cost

MAX_MONEY = 1_000_000_000
MAX_ENTRIES = 248
EXAMPLE_RATES = {'교통': 1500, '식비': 8500, '카페·간식': 4500, '편의점': 3500,
                 '문화·여가': 10000, '장보기': 15000, '쇼핑': 15000}


def valid_month(value):
    try:
        year, month = map(int, value.split('-'))
        if value != f'{year:04d}-{month:02d}' or not 2000 <= year <= 2100:
            raise ValueError()
        calendar.monthrange(year, month)
    except (ValueError, TypeError, AttributeError):
        raise ValueError('연월 형식을 확인해 주세요 (2000-01 ~ 2100-12).') from None
    return value


def month_days(month):
    valid_month(month)
    return calendar.monthrange(*map(int, month.split('-')))[1]


class CalendarEntry(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    day: int = Field(ge=1, le=31)
    kind: str
    amount: int | None = Field(default=None, ge=0, le=MAX_MONEY)
    title: str | None = None
    reading: ScheduleReading | None = None

    @field_validator('kind')
    @classmethod
    def known_activity(cls, value):
        if value not in ACTIVITIES:
            raise ValueError('일정 종류를 확인해 주세요.')
        return value

    @field_validator('title')
    @classmethod
    def valid_title(cls, value):
        return clean_title(value) if value is not None else None

    @model_validator(mode='after')
    def match_activity(self):
        if self.reading and self.kind != self.reading.activity:
            raise ValueError('일정의 분류와 지출 해석이 일치해야 해요.')
        if self.reading and any(e.basis == '명시한 금액' for e in self.reading.expenses):
            if not self.title or stated_cost(self.title)[0] is None:
                raise ValueError('일정에 표시한 회비를 확인해 주세요.')
        return self


def event_title(event):
    return event.get('title') or event['kind']


def check_entries(entries, days):
    seen = set()
    for event in entries:
        key = (event.day, (event.title or event.kind).casefold())
        if event.day > days or key in seen:
            raise ValueError('이 달에 없는 날짜이거나 같은 날 같은 이름의 일정이 겹칩니다.')
        seen.add(key)


class CalendarDocument(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    format: Literal['spendnote-calendar-v1', 'spendnote-calendar-v2', 'spendnote-calendar-v3']
    month: str
    budget: int = Field(ge=1, le=MAX_MONEY)
    events: list[CalendarEntry] = Field(max_length=MAX_ENTRIES)

    @model_validator(mode='after')
    def check_days(self):
        check_entries(self.events, month_days(self.month))
        return self


def update_entries(entries, month, first_day, kind, amount=None, *, title=None, weekly=False,
                   remove=False, original=None, reading=None):
    """한 달 안에서 같은 날짜·이름은 한 건으로 관리한다. 일부 반복만 수정할 수 있다."""
    days = month_days(month)
    draft = CalendarEntry(day=first_day, kind=kind, amount=amount, title=title, reading=reading)
    check_entries([draft], days)
    data = draft.model_dump(exclude_none=True)
    name = event_title(data).casefold()
    old_name = original.casefold() if original is not None else name
    by_key = {(entry['day'], event_title(entry).casefold()): entry for entry in entries}
    dates = range(first_day, days + 1, 7) if weekly else (first_day,)
    for day in dates:
        key = (day, name)
        if old_name != name and key in by_key and not remove:
            raise ValueError(f'{day}일에 같은 이름의 일정이 이미 있어요.')
        by_key.pop((day, old_name), None)
        if not remove:
            by_key[key] = dict(data, day=day)
    if len(by_key) > MAX_ENTRIES:
        raise ValueError(f'한 달에는 일정 {MAX_ENTRIES}건까지 등록할 수 있어요.')
    return [by_key[key] for key in sorted(by_key)]


def record_event(entries, month, day, title, amount=None, *, weekly=False, original=None, reading=None):
    title = clean_title(title)
    kind = reading.activity if reading is not None else classify_event(title)
    return update_entries(entries, month, day, kind, amount, title=title,
                          weekly=weekly, original=original, reading=reading)


def read_calendar(content):
    if len(content) > 1_500_000:
        raise ValueError('1.5 MB 이하의 소비노트 일정 파일을 선택해 주세요.')
    try:
        document = CalendarDocument.model_validate(json.loads(content.decode('utf-8-sig')))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ValueError('소비노트에서 저장한 일정 JSON인지 날짜와 내용을 확인해 주세요.') from None
    return document.model_dump(exclude_none=True)


def _quote(event, rates, source):
    kind = event['kind']
    amount = event.get('amount')
    reading = event.get('reading')
    if amount is not None and not reading:
        # v1 일정에 직접 입력한 금액은 당시 화면의 '기본 식사비를 제외한 추가비용'이다.
        legacy = not event.get('title')
        meal = 0 if legacy or '식비' not in ACTIVITIES[kind] else amount
        return amount, meal, '이전 달력에서 직접 정한 추가비용' if legacy else '직접 정한 일정 금액'
    stated, basis = stated_cost(event['title']) if event.get('title') else (None, '')
    items = reading['expenses'] if reading else [
        dict(category=cat, units=count, basis='중앙값') for cat, count in ACTIVITIES[kind].items()]
    free_clause = basis == '일정에 적은 무료·지원 조건'
    if amount is None and free_clause and not (reading and mixed_free_event(event['title'])):
        return 0, 0, basis
    if amount is None and stated is not None and not any(line['basis'] == '명시한 금액' for line in items):
        if not (free_clause and items):
            meal = stated if any(line['category'] == '식비' for line in items) else 0
            return stated, meal, basis
    if not items:
        if amount is not None:
            return amount, 0, '직접 정한 일정 금액'
        if kind == '지출 없는 일정':
            return 0, 0, '이 일정은 따로 결제할 항목이 없는 활동으로 해석했어요.'
        return None, 0, '이름만으로 지출 항목을 짐작하기 어려워요. 활동이나 회비를 덧붙여 주세요.'
    total = food = 0
    notes = []
    for line in items:
        category, count = line['category'], line['units']
        if line['basis'] == '명시한 금액':
            if stated is None:
                return None, 0, '일정에 적은 회비를 확인해 주세요.'
            price, label = stated, f'{basis} {stated:,}원'
        elif category in rates:
            median, observations, lower = rates[category]
            use_lower = line['basis'] == '낮은 가격대' and lower is not None and lower > 0
            price = lower if use_lower else median
            statistic = source.replace('중앙값', '하위 사분위수') if use_lower else source
            label = f'{statistic} {price:,}원 ({observations}건)'
        else:
            price = EXAMPLE_RATES[category]
            label = f'예시 단가 {price:,}원 (해당 기록 없음)'
        cost = price * count
        total += cost
        if category == '식비':
            food += cost
        notes.append(f'{category} {label} × {count}')
    if amount is not None:
        # Keep prices for non-meal items separate when applying the general daily meal allowance.
        meal = min(food, max(0, amount - (total-food))) if total > food else (amount if food else 0)
        return amount, meal, '직접 정한 일정 금액'
    return total, food, ' · '.join(notes)


def calendar_estimates(profile, month, daily_food, entries):
    rows = [dict(day=d, items=[], expected=0, covered=0, pending=0) for d in range(1, month_days(month) + 1)]
    rates = {p['category']: (p['median'], p['count'], p.get('lower_quartile')) for p in profile['patterns'] if p['count'] and p['median'] > 0}
    source = '합성 기록 중앙값' if profile.get('mode') == 'example' else '내 기록 중앙값'
    for event in sorted(entries, key=lambda e: (e['day'], event_title(e).casefold())):
        row = rows[event['day'] - 1]
        gross, food, basis = _quote(event, rates, source)
        covered = min(max(0, daily_food - row['covered']), food)
        if covered:
            basis += f' · 기본 식사비로 확보한 {covered:,}원 포함'
        extra = None if gross is None else gross - covered
        row['items'].append(dict(kind=event['kind'], title=event_title(event), gross=gross,
                                 covered=covered, estimate=extra, basis=basis))
        row['covered'] += covered
        row['expected'] += extra or 0
        row['pending'] += int(gross is None)
    return rows


def allocate_days(available, needs):
    """요청액까지만 배정한다. 부족할 때 원 단위 나머지가 큰 순서대로 보정한다."""
    budget = max(0, available)
    total = sum(needs)
    if total <= budget:
        return list(needs)
    shares = [divmod(budget * cost, total) for cost in needs]
    result = [value for value, _ in shares]
    order = sorted(range(len(result)), key=lambda i: -shares[i][1])
    for i in order[:budget - sum(result)]:
        result[i] += 1
    return result


def day_budget(row, target):
    """등록한 무료 일정(0)과 가격을 모르는 일정·빈 날짜(None)을 구별한다."""
    if len(row['items']) == row['pending']:
        return None
    return target + row['covered']


def monthly_calendar(profile, config, plan, entries):
    credit = config['daily_food'] if plan['flexible'] >= 0 else 0
    rows = calendar_estimates(profile, config['month'], credit, entries)
    targets = allocate_days(plan['flexible'], [r['expected'] for r in rows])
    for row, target in zip(rows, targets):
        row.update(target=target, event_budget=day_budget(row, target))
        amounts = allocate_days(target, [item['estimate'] or 0 for item in row['items']])
        for item, extra in zip(row['items'], amounts):
            item['extra_budget'] = extra
            item['budget'] = extra + item['covered'] if item['gross'] is not None else None
    return rows


def playing_calendar(state):
    """지난 날의 지출을 반영하고, 앞으로 있을 일정에 남겨둘 수 있는 한도를 계산한다."""
    config, plan = state['config'], state['plan']
    entries = config.get('calendar_events')
    if not entries:
        return None
    rows = calendar_estimates(state['profile'], config['month'], config['daily_food'], entries)
    needs = [r['expected'] for r in rows]
    spent = [0] * len(rows)
    for item in state['ledger']:
        if 'option' in item:
            spent[item['day'] - 1] += item['cost']
    available = max(0, plan['flexible'])
    today = state['day'] - 1
    targets = []
    for i in range(today):
        targets.append(allocate_days(available, needs[i:])[0])
        available = max(0, available - spent[i])
    today_target = allocate_days(available, needs[today:])[0]
    targets.append(today_target)
    rest = available - max(today_target, spent[today])
    targets.extend(allocate_days(rest, needs[today + 1:]))
    return dict(
        days=[dict(day=r['day'], kinds=[item['title'] for item in r['items']], expected=r['expected'],
                   target=target, eventBudget=day_budget(r, target), pending=r['pending'], spent=paid)
              for r, target, paid in zip(rows, targets, spent)],
        todayTarget=today_target, todayLeft=max(0, today_target - spent[today]),
        shortfall=max(0, sum(needs[today + 1:]) + max(0, needs[today] - spent[today])
                      - max(0, available - spent[today])),
    )
