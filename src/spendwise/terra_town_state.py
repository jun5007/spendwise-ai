"""도트 게임 화면과 기존 원장 사이의 경계. 게임 금액은 Python에서만 정한다."""
from __future__ import annotations

import calendar
from collections import Counter
from uuid import uuid4

from .terra_engine.game import (
    GameError, choose, effort_left, emergency_day, finish_day, goals_status,
    load_game, money_status, option_reason, pending_events, save_game,
)
from .terra_engine.town_stories import story_for
from .terra_engine.calendar_budget import playing_calendar

PLACES = {
    'home': '다락방', 'cafe': '창가 카페', 'diner': '골목 식당', 'market': '동네 마켓',
    'shop': '상점 거리', 'campus': '학교 앞 광장', 'transit': '버스 정류장',
    'park': '느티 공원', 'workshop': '골목 작업실',
}
EVENINGS = (
    ('home', '불을 켜고 가계부를 펴요', '하루 동안 쓴 금액을 한 줄로 남겨요.', 'book'),
    ('park', '산책로에 노을이 내려요', '벤치에서 잠시 쉬며 오늘 지출을 돌아봐요.', 'lamp'),
    ('campus', '광장의 마지막 종소리', '집으로 돌아가기 전에 오늘의 기록을 정리해요.', 'pencil'),
    ('transit', '돌아가는 정류장에서', '저녁 버스를 기다리며 오늘의 가계부를 덮어요.', 'ticket'),
)


def new_screen():
    return dict(run=uuid4().hex, step=0, receipt='', message='', download=None,
                visible_event=None, terra_failure=None, deck=None)


def receipt_entry(state, screen):
    return next((r for r in reversed(state['ledger'])
                 if r['id'] == screen['receipt'] and r['day'] == state['day'] and 'option' in r), None)


def playback_view(state, screen):
    """The browser receives every local scene once play starts, including receipts and offline branches."""
    view = game_view(state, screen)
    if screen.get('deck') is None:
        base = dict(state, ledger=[])
        events = []
        days_seen = set()
        for event in state['plan']['events']:
            story = story_for(base, event, local_only=True, include_openings=True)
            day = event['day']
            light = 'dusk' if day in days_seen else 'day'
            days_seen.add(day)
            origin = ('돌발 상황' if event['kind']=='surprise' else
                      '합성 예제 기반' if state['profile']['mode']=='example' else '내 거래 기반')
            events.append(dict(id=event['id'], day=day, category=event['category'], source=source_note(state, event, story),
                               sourceType=origin, options=event['options'], story=story, kind=event['kind'],
                               art=scene(story['place'], 'event', light=light, prop=story['prop'],
                                         weather=story['weather'], variant=story['variant'])))
        evenings = []
        for day in range(1, state['plan']['days']+1):
            place, title, body, prop = EVENINGS[(day-1)%len(EVENINGS)]
            if not events:
                body = '선택 소비로 분류된 기록이 없어 이번 달은 예정 지출만 반영해요. 달력에서 금액을 확인할 수 있어요.'
            evenings.append(dict(title=title, body=body, scene=scene(place, 'evening', light='night' if day%2 else 'dusk',
                                                                    prop=prop, variant=day)))
        cfg = state['config']
        screen['deck'] = dict(events=events, evenings=evenings, mandatory=[
            dict(day=r['day'], label=r['title'], category=r['category'], cost=r['cost'], automatic=True)
            for r in state['plan']['mandatory']], reserve=cfg['reserve'], effort=cfg['effort_per_week'],
            flexible=state['plan']['flexible'], keep=cfg['keep'])
    view['deck'] = screen['deck']
    view['chosen'] = {r['id']:r['option'] for r in state['ledger'] if 'option' in r}
    view['stories'] = state.get('ai_scenes', {})
    return view


def scene(place, phase, *, prop='book', light='day', weather='clear', variant=0, option=''):
    return dict(place=place, name=PLACES[place], phase=phase, prop=prop, light=light,
                weather=weather, variant=variant, optionId=option)


def title_view(month=''):
    return dict(phase='intro', month=month, scene=scene('park', 'intro', prop='book', variant=2))


def source_note(state, event, story):
    if event['kind'] == 'surprise':
        return '게임에서 추가한 가상 사건이에요. 거래내역에서 추정한 상황이 아니에요.'
    profile = state['profile']
    row = next(p for p in profile['patterns'] if p['category'] == event['category'])
    origin = '합성 예제' if profile['mode'] == 'example' else '내 기록'
    parts = [f"{origin} {profile['source_month']} · {row['category']} {row['count']}건",
             f"결제 중앙값 {row['median']:,}원"]
    detail = story.get('detail')
    if detail:
        parts.append(f"{detail} {row['details'][detail]}건 반영")
    if not profile['full']:
        parts.append(f"부분 자료 {profile['observed_days']}일")
    elif row['count'] >= 4 and max(row['weekday_rate'], row['weekend_rate']) > 1.25 * min(row['weekday_rate'], row['weekend_rate']):
        parts.append(('주말' if row['weekend_rate'] > row['weekday_rate'] else '평일')+' 하루당 결제가 더 잦았어요')
    if event['category'] == '미분류':
        parts.append('업종 미확인 · 금액과 횟수만 반영')
    return ' · '.join(parts)


def game_view(state, screen):
    day, days = state['day'], state['plan']['days']
    year, month = map(int, state['config']['month'].split('-'))
    totals = money_status(state)
    events = pending_events(state)
    entries = state['ledger']
    receipt = receipt_entry(state, screen)
    current = None
    if state['status'] != 'playing':
        phase = 'complete' if state['status'] == 'completed' else 'insufficient'
    elif receipt:
        phase = 'receipt'
        current = next(e for e in state['plan']['events'] if e['id'] == receipt['id'])
    elif events:
        phase, current = 'event', events[0]
    else:
        phase = 'evening'

    daily = [0] * days
    ledger = []
    by_id = {e['id']: e for e in state['plan']['events']}
    for r in entries:
        daily[r['day']-1] += r['cost']
        label = r['title']
        if 'option' in r:
            label = story_for(state, by_id[r['id']])['labels'][r['option']]
        ledger.append(dict(day=r['day'], label=label, category=r['category'], cost=r['cost'],
                           automatic='option' not in r))
    week = (day-1)//7*7+1
    view = dict(phase=phase, run=screen['run'], step=screen['step'], message=screen['message'],
                download=screen['download'], month=state['config']['month'], day=day, days=days,
                startWeekday=calendar.weekday(year, month, 1), budget=state['config']['budget'],
                money=totals, effort=effort_left(state), eventId='', pending=len(events),
                daily=daily, today=daily[day-1], weekStart=week, weekTotal=sum(daily[week-1:day]),
                ledger=ledger, goals=goals_status(state), options=[], delta=None,
                canStop=False, category='', source='', sourceType='', receiptLabel='', weekEnd=day%7 == 0 or day==days)
    if state['config'].get('calendar_events'):
        view['calendarPlan'] = playing_calendar(state)
    if current:
        story = story_for(state, current)
        option = receipt['option'] if receipt else ''
        # Use the same light and props for a choice and its receipt.
        day_events = [e['id'] for e in state['plan']['events'] if e['day'] == day]
        light = 'dusk' if day_events.index(current['id']) > 0 else 'day'
        view.update(eventId=current['id'], category=current['category'],
                    title=story['title'], body=story['body'], surprise=current['kind']=='surprise',
                    source=source_note(state, current, story),
                    sourceType='돌발 상황' if current['kind']=='surprise' else (
                        '합성 예제 기반' if state['profile']['mode']=='example' else '내 거래 기반'),
                    scene=scene(story['place'], phase, light=light, prop=story['prop'],
                                weather=story['weather'], variant=story['variant'], option=option))
        if story.get('generated'):
            view['sourceType'] += ' · GPT 장면'
        if receipt:
            view.update(body=story['receipts'][option], receiptLabel=story['labels'][option],
                        delta=receipt['cost'])
        else:
            for o in current['options']:
                why = option_reason(state, current, o)
                view['options'].append(dict(id=o['id'], label=story['labels'][o['id']],
                    cost=o['cost'], effort=o['effort'], reason=why,
                    reserve=max(0, o['cost']-totals['spendable']) if not why else 0))
            view['canStop'] = all(o['reason'] for o in view['options'])
    elif phase == 'evening':
        place, title, body, prop = EVENINGS[(day-1)%len(EVENINGS)]
        if not state['plan']['events']:
            body = '선택 소비로 분류된 기록이 없어 이번 달은 예정 지출만 반영해요. 달력에서 금액을 확인할 수 있어요.'
        view.update(title=title, body=body, scene=scene(place, phase, light='night' if day%2 else 'dusk',
                                                        prop=prop, variant=day))
    else:
        complete = phase == 'complete'
        view.update(title='한 달의 가계부를 완성했어요' if complete else '여기까지의 선택을 돌아봐요',
                    body='아래에서 계획과 실제 게임 지출을 비교해 보세요.' if complete else
                         '남은 필수 지출을 확보하면 다음 선택을 하기 어려워요. 예산을 바꿔 다시 시도할 수 있어요.',
                    scene=scene('home' if complete else 'workshop', phase, light='dusk', prop='book', variant=day))
    return view


def dispatch(state, screen, action):
    """현재 화면의 한 명령만 받는다. 돌아오는 값은 적용 여부와 교체할 게임이다."""
    if not isinstance(action, dict) or action.get('run') != screen['run']:
        return False, state
    if action.get('kind') == 'playback':
        batch = action.get('actions')
        if not isinstance(batch, list) or not 1 <= len(batch) <= 256:
            return False, state
        accepted = False
        for entry in batch:
            if (not isinstance(entry, dict) or type(entry.get('step')) is not int
                    or entry.get('kind') not in ('choose', 'continue', 'next', 'stop', 'save', 'restore', 'exit')):
                break
            if entry['step'] < screen['step']:
                continue  # Acknowledgement of this step may still be travelling to the browser.
            ok, updated = dispatch(state, screen, dict(entry, run=action['run']))
            accepted |= ok
            if not ok or updated is not state or screen['message']:
                return accepted, updated
        return accepted, state
    if (action.get('run') != screen['run']
            or type(action.get('step')) is not int or action['step'] != screen['step']):
        return False, state
    kind = action.get('kind')
    if type(action.get('day')) is not int or action['day'] != state['day']:
        return False, state
    screen.update(step=screen['step']+1, message='', download=None)
    try:
        if kind == 'save':
            visible = pending_events(state)
            if visible and action.get('localVisible') == visible[0]['id']:
                retire_late_story(state, visible[0]['id'])
            screen['download'] = save_game(state).decode('utf-8')
        elif kind == 'restore':
            raw = action.get('content')
            if not isinstance(raw, str) or len(raw)>1500000:
                raise GameError('1.5 MB 이하의 소비노트 저장 파일을 선택해 주세요.')
            try:
                content = raw.encode('utf-8')
            except UnicodeError:
                raise GameError('UTF-8 형식의 JSON 저장 파일을 선택해 주세요.') from None
            restored = load_game(content)
            screen.update(new_screen(), message='저장한 게임을 이어갑니다.')
            return True, restored
        elif kind == 'exit':
            if action.get('confirmed') is True:
                return True, None
            raise GameError('설정으로 돌아가려면 메뉴에서 한 번 더 확인해 주세요.')
        elif state['status'] != 'playing':
            raise GameError('이번 게임은 끝났습니다.')
        elif kind == 'choose':
            events = pending_events(state)
            if screen['receipt'] or not events or action.get('event') != events[0]['id']:
                raise GameError('현재 화면의 선택지를 다시 확인해 주세요.')
            choose(state, events[0]['id'], action.get('option'))
            if action.get('usedLocalStory') is True:
                retire_late_story(state, events[0]['id'])
            screen['receipt'] = events[0]['id']
        elif kind == 'continue' and screen['receipt'] and action.get('event') == screen['receipt']:
            screen['receipt'] = ''
        elif kind == 'next' and not screen['receipt']:
            finish_day(state, state['day'])
        elif kind == 'stop' and not screen['receipt']:
            events = pending_events(state)
            if not events or action.get('event') != events[0]['id'] or any(
                not option_reason(state, events[0], opt) for opt in events[0]['options']
            ):
                raise GameError('현재 상황에서 선택할 수 있는 항목이 있습니다.')
            emergency_day(state)
        else:
            raise GameError('현재 화면에서 가능한 동작을 선택해 주세요.')
    except GameError as exc:
        screen['message'] = str(exc)
    return True, state


def retire_late_story(state, event_id):
    """Retain exactly the wording a player saw when they played ahead of server messages."""
    scenes = state.get('ai_scenes', {})
    if scenes.pop(event_id, None) is not None:
        for other_id, entry in list(scenes.items()):
            if entry.get('previous') == event_id:
                scenes[other_id] = {'scene':entry['scene']}
        if not scenes:
            state.pop('ai_scenes', None)


def month_takeaway(state):
    counts = Counter(r['option'] for r in state['ledger'] if 'option' in r)
    kinds = [('save', '직접 준비·보류'), ('small', '작게 구매'), ('usual', '평소 규모로 구매')]
    summary = ' · '.join(f'{label} {counts[key]}회' for key, label in kinds)
    if state['status'] != 'completed':
        return summary, '중간 기록이에요. 다음 게임에서는 필수 지출과 예비비를 먼저 확보해 보세요.'
    spent = state['config']['budget'] - money_status(state)['remaining']
    reserve = state['config']['reserve']
    return summary, (f'같은 한 달을 다시 보낸다면 게임 지출 {spent:,}원에 목표 예비비 {reserve:,}원을 '
                     f'더한 {spent+reserve:,}원을 다음 예산의 비교 기준으로 삼을 수 있어요.')
