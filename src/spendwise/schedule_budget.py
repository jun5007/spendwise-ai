"""Session-only schedule budgeting for Decision Lab.

Schedules reserve a hypothetical amount.  They never create transaction rows or
game ledger entries, which keeps planned and observed spending separate.
"""

from __future__ import annotations

from datetime import date
from uuid import uuid4


MAX_SCHEDULES = 31
MAX_TITLE = 60
MAX_AMOUNT = 100_000_000


class ScheduleBudgetError(ValueError):
    pass


def add_schedule(items: list[dict] | None, when: date, title: str, amount: float, *, category: str | None = None, basis: str | None = None) -> list[dict]:
    schedules = [dict(item) for item in (items or [])]
    clean_title = str(title or "").strip()
    if not clean_title or len(clean_title) > MAX_TITLE:
        raise ScheduleBudgetError(f"일정명은 1~{MAX_TITLE}자로 입력하세요.")
    if not isinstance(when, date):
        raise ScheduleBudgetError("유효한 일정 날짜를 선택하세요.")
    value = float(amount)
    if value < 0 or value > MAX_AMOUNT:
        raise ScheduleBudgetError(f"예상 지출은 0원 이상 {MAX_AMOUNT:,}원 이하여야 합니다.")
    if len(schedules) >= MAX_SCHEDULES:
        raise ScheduleBudgetError(f"일정은 최대 {MAX_SCHEDULES}개까지 등록할 수 있습니다.")
    key = (when.isoformat(), clean_title.casefold())
    if any((str(item["날짜"]), str(item["일정명"]).casefold()) == key for item in schedules):
        raise ScheduleBudgetError("같은 날짜에 같은 이름의 일정이 이미 있습니다.")
    new_item = {"id": uuid4().hex, "날짜": when.isoformat(), "일정명": clean_title, "예상지출": round(value)}
    if category is not None:
        new_item["소비카테고리"] = str(category)
    if basis is not None:
        new_item["산정근거"] = str(basis)
    schedules.append(new_item)
    return sorted(schedules, key=lambda item: (item["날짜"], item["일정명"], item["id"]))


def remove_schedule(items: list[dict] | None, schedule_id: str) -> list[dict]:
    return [dict(item) for item in (items or []) if str(item.get("id")) != str(schedule_id)]


def schedule_total(items: list[dict] | None) -> int:
    return round(sum(max(float(item.get("예상지출", 0)), 0.0) for item in (items or [])))


def public_schedule_table(items: list[dict] | None) -> list[dict]:
    """Return display fields only; identifiers stay in session state."""
    return [{key: item[key] for key in ("날짜", "일정명", "예상지출")} for item in (items or [])]


def update_schedule(items: list[dict] | None, schedule_id: str, when: date, title: str, amount: float, *, category: str | None = None, basis: str | None = None) -> list[dict]:
    """Replace exactly one schedule while preserving its stable session ID."""
    original = [dict(item) for item in (items or [])]
    selected = [item for item in original if item.get("id") == schedule_id]
    if len(selected) != 1:
        raise ScheduleBudgetError("수정할 일정을 찾지 못했습니다.")
    rest = [item for item in original if item.get("id") != schedule_id]
    new_items = add_schedule(rest, when, title, amount)
    # Find the new item by its content, then preserve the original identifier.
    updated = next(item for item in new_items if item["날짜"] == when.isoformat() and item["일정명"] == title.strip())
    updated["id"] = schedule_id
    if category is not None:
        updated["소비카테고리"] = str(category)
    if basis is not None:
        updated["산정근거"] = str(basis)
    return sorted(new_items, key=lambda item: (item["날짜"], item["일정명"], item["id"]))
