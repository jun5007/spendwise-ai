from __future__ import annotations

from typing import Mapping

from .errors import UnsupportedFormatError
from .preprocessing import NORMALIZED_COLUMNS, inspect_transaction_file, inspect_workbook, normalize_workbook


SUPPORTED_BANKS = {
    "카카오뱅크", "토스뱅크", "KB국민은행", "하나은행", "신한은행",
    "우리은행", "NH농협은행", "IBK기업은행", "기타 은행",
}
STANDARD_COLUMNS = NORMALIZED_COLUMNS


def inspect_columns(data: bytes, password: str = "") -> list[str]:
    return inspect_workbook(data, password).columns


def parse_bank_excel(data: bytes, bank: str, password: str = "", mapping: Mapping[str, str] | None = None):
    """Backward-compatible entry point backed by the common preprocessing pipeline."""
    if bank not in SUPPORTED_BANKS:
        raise UnsupportedFormatError(f"지원하지 않는 은행입니다: {bank}")
    inspection = inspect_workbook(data, password)
    selected = dict(inspection.suggested_mapping)
    if mapping:
        selected.update(mapping)
    return normalize_workbook(
        data,
        bank,
        password,
        sheet_name=inspection.sheet_name,
        header_row=inspection.header_row,
        mapping=selected,
    )


def parse_transaction_file(
    data: bytes,
    bank: str,
    *,
    filename: str = "",
    password: str = "",
    mapping: Mapping[str, str | None] | None = None,
    sheet_name: str | None = None,
    header_row: int | None = None,
):
    """Parse CSV/XLS/XLSX content through the common 12-column schema."""
    if bank not in SUPPORTED_BANKS:
        raise UnsupportedFormatError(f"지원하지 않는 은행입니다: {bank}")
    inspection = inspect_transaction_file(data, filename, password)
    selected = dict(inspection.suggested_mapping)
    if mapping:
        selected.update(mapping)
    return normalize_workbook(
        data,
        bank,
        password,
        sheet_name=sheet_name if sheet_name is not None else inspection.sheet_name,
        header_row=header_row if header_row is not None else inspection.header_row,
        mapping=selected,
        filename=filename,
    )
