from __future__ import annotations

from datetime import date, datetime

import pandas as pd


def format_won(value: float | int, include_unit: bool = True) -> str:
    """Format an exact Korean won value without silently rounding to a larger unit."""
    amount = int(round(float(value)))
    text = f"{amount:,}"
    return f"{text}원" if include_unit else text


def format_korean_date(value: date | datetime | pd.Timestamp | str) -> str:
    timestamp = pd.Timestamp(value)
    if pd.isna(timestamp):
        return "-"
    return f"{timestamp.year}년 {timestamp.month}월 {timestamp.day}일"


def format_korean_month(value: date | datetime | pd.Timestamp | str) -> str:
    timestamp = pd.Timestamp(value)
    if pd.isna(timestamp):
        return "-"
    return f"{timestamp.year}년 {timestamp.month}월"


def chart_amount_unit(max_value: float | int) -> tuple[float, str]:
    """Choose a readable graph scale while tooltips keep the exact won value."""
    return (10_000.0, "만원") if abs(float(max_value)) >= 1_000_000 else (1.0, "원")


def add_chart_amount(frame: pd.DataFrame, source: str = "출금액") -> tuple[pd.DataFrame, str]:
    result = frame.copy()
    maximum = result[source].abs().max() if not result.empty else 0
    divisor, unit = chart_amount_unit(maximum)
    result["차트금액"] = result[source] / divisor
    result["정확한금액"] = result[source].map(format_won)
    return result, unit
