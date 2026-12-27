"""Small, validated schedule snapshot for the unified five-member budget flow.

The snapshot contains explicitly entered schedule fields only, never bank transactions.
The file is unencrypted and may include personal event titles; users must choose where to save it.
"""
from __future__ import annotations

from datetime import date
import json
import re

from .integrated_planner import CATEGORIES
from .schedule_budget import MAX_AMOUNT, MAX_SCHEDULES, MAX_TITLE, ScheduleBudgetError

FORMAT = 'unified-schedules-v1'
MAX_FILE_BYTES = 100_000
_ALLOWED = frozenset(('id', '날짜', '일정명', '예상지출', '소비카테고리', '산정근거'))


def _valid_items(items: object) -> list[dict]:
    if not isinstance(items, list) or len(items) > MAX_SCHEDULES:
        raise ScheduleBudgetError(f'일정은 목록이며 최대 {MAX_SCHEDULES}건입니다.')
    result: list[dict] = []
    names: set[tuple[str, str]] = set()
    identifiers: set[str] = set()
    for entry in items:
        if not isinstance(entry, dict) or set(entry) - _ALLOWED:
            raise ScheduleBudgetError('일정 파일에 허용하지 않는 필드가 있습니다.')
        identifier = entry.get('id')
        if not isinstance(identifier, str) or re.fullmatch(r'[0-9a-f]{32}', identifier) is None:
            raise ScheduleBudgetError('일정 식별자가 잘못되었습니다.')
        if identifier in identifiers:
            raise ScheduleBudgetError('중복된 일정 식별자가 있습니다.')
        identifiers.add(identifier)
        day = entry.get('날짜')
        if not isinstance(day, str):
            raise ScheduleBudgetError('일정 날짜가 잘못되었습니다.')
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError as exc:
            raise ScheduleBudgetError('일정 날짜는 YYYY-MM-DD 형식이어야 합니다.') from exc
        title = entry.get('일정명')
        if not isinstance(title, str) or not title.strip() or title != title.strip() or len(title) > MAX_TITLE:
            raise ScheduleBudgetError('일정 이름이 잘못되었습니다.')
        key = (day, title.casefold())
        if key in names:
            raise ScheduleBudgetError('같은 날짜의 중복된 일정이 있습니다.')
        names.add(key)
        amount = entry.get('예상지출')
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= MAX_AMOUNT:
            raise ScheduleBudgetError('일정 예상 지출은 한도 내 정수여야 합니다.')
        category = entry.get('소비카테고리', '기타')
        if not isinstance(category, str) or category not in CATEGORIES:
            raise ScheduleBudgetError('소비 카테고리가 올바르지 않습니다.')
        basis = entry.get('산정근거', '사용자 입력')
        if not isinstance(basis, str) or len(basis) > 200:
            raise ScheduleBudgetError('일정 산정근거가 올바르지 않습니다.')
        result.append({'id': identifier, '날짜': day, '일정명': title,
                       '예상지출': amount, '소비카테고리': category, '산정근거': basis})
    return sorted(result, key=lambda item: (item['날짜'], item['일정명'], item['id']))


def export_schedules(items: list[dict] | None) -> bytes:
    """Export only the bounded schedule allowlist; no underlying transaction rows."""
    cleaned = _valid_items(list(items or []))
    output = json.dumps({'format': FORMAT, 'schedules': cleaned}, ensure_ascii=False,
                        separators=(',', ':'), sort_keys=True).encode('utf-8')
    if len(output) > MAX_FILE_BYTES:
        raise ScheduleBudgetError('일정 저장 파일 크기 제한을 초과했습니다.')
    return output


def import_schedules(raw: bytes) -> list[dict]:
    """Validate a schedule snapshot without writing it to the filesystem."""
    if not isinstance(raw, bytes) or len(raw) > MAX_FILE_BYTES:
        raise ScheduleBudgetError('일정 JSON은 최대 100KB입니다.')
    try:
        def unique_pairs(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError('중복된 JSON 키')
                obj[key] = value
            return obj
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_pairs)
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise ScheduleBudgetError('일정 JSON 형식이 올바르지 않습니다.') from exc
    if not isinstance(data, dict) or set(data) != {'format', 'schedules'} or data['format'] != FORMAT:
        raise ScheduleBudgetError('지원하지 않는 일정 저장 파일입니다.')
    return _valid_items(data['schedules'])
