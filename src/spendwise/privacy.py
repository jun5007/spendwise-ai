from __future__ import annotations

import re
import pandas as pd

PATTERNS = [
    (re.compile(r"\b\d{2,4}-\d{3,4}-\d{4}\b"), "[전화번호]"),
    (re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"), "[이메일]"),
    (re.compile(r"\b\d{2,6}-\d{2,6}-\d{2,6}\b"), "[계좌정보]"),
]
COUNTERPARTY_PATTERNS = [
    re.compile(r"(?P<prefix>송금|이체)\s*[:\-]?\s*[가-힣]{2,4}"),
    re.compile(r"[가-힣]{2,4}\s*(?P<suffix>에게\s*(?:송금|이체))"),
]


def mask_text(value: object) -> str:
    text = str(value or "")
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    for pattern in COUNTERPARTY_PATTERNS:
        if "prefix" in pattern.groupindex:
            text = pattern.sub(lambda match: f"{match.group('prefix')} [상대방]", text)
        else:
            text = pattern.sub(lambda match: f"[상대방] {match.group('suffix')}", text)
    return text


def detect_sensitive(value: object) -> list[str]:
    text = str(value or "")
    labels = []
    for pattern, replacement in PATTERNS:
        if pattern.search(text):
            labels.append(replacement.strip("[]"))
    return labels


def safe_preview(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    if "거래내용" in result:
        result["거래내용"] = result["거래내용"].map(mask_text)
    return result

