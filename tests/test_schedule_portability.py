from __future__ import annotations

import json
from datetime import date
from uuid import uuid4
import pytest

from spendwise.schedule_portability import export_schedules, import_schedules
from spendwise.schedule_budget import ScheduleBudgetError, add_schedule, update_schedule


def _item():
    return add_schedule([], date(2026, 12, 5), '친구와 영화', 12000, category='여가', basis='사용자 입력')[0]


def test_save_restore_roundtrip_preserves_id_and_amount():
    item = _item()
    raw = export_schedules([item])
    decoded = import_schedules(raw)
    assert decoded == [item]
    assert b'account' not in raw


def test_session_change_and_reexport():
    original = _item()
    changed = update_schedule([original], original['id'], date(2026,12,6), '책 구입', 6000, category='쇼핑', basis='사용자 수정')
    assert import_schedules(export_schedules(changed)) == changed


def test_export_disallows_unlisted_financial_fields():
    record = _item()
    record['계좌번호'] = 'secret'
    with pytest.raises(ScheduleBudgetError):
        export_schedules([record])


def test_corrupted_and_unsupported_snapshots_rejected():
    for raw in (b'not-json', b'{}', b'{"format":"bad","schedules":[]}', b'a'*100001,
                b'{"format":"unified-schedules-v1","schedules":[],"schedules":[]}'):
        with pytest.raises(ScheduleBudgetError):
            import_schedules(raw)


def test_duplicate_schedule_and_ids_rejected():
    item = _item()
    second = dict(item, id=uuid4().hex)
    with pytest.raises(ScheduleBudgetError):
        import_schedules(export_schedules([item, second]))
    second = dict(item, 날짜='2026-12-07')
    with pytest.raises(ScheduleBudgetError):
        import_schedules(export_schedules([item, second]))


def test_negative_bool_and_invalid_date_rejected():
    for key, value in [('예상지출', -1), ('예상지출', True), ('날짜', '2026-02-31'), ('id', '123')]:
        record = dict(_item(), **{key: value})
        with pytest.raises(ScheduleBudgetError):
            export_schedules([record])


def test_empty_roundtrip():
    assert import_schedules(export_schedules([])) == []
