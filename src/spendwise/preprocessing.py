from __future__ import annotations

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
import re
from typing import Mapping

import pandas as pd

from .categorizer import classify_category, classify_type
from .errors import UnsupportedFormatError, ValidationError
from .tabular_io import load_tabular_source


NORMALIZED_COLUMNS = [
    "거래일시", "거래내용", "입금액", "출금액", "잔액", "원거래유형",
    "표준거래유형", "소비카테고리", "소비포함여부", "메모", "원본은행", "원본행번호",
]
REQUIRED_FIELDS = ("거래일시", "거래내용", "입금액", "출금액")
OPTIONAL_FIELDS = ("잔액", "원거래유형", "메모", "거래시간")
ALIASES: dict[str, tuple[str, ...]] = {
    "거래일시": ("거래일시", "거래 일시", "거래일자", "거래 일자", "일시", "날짜", "이용일시", "거래시간"),
    "거래내용": ("거래내용", "거래 내용", "내용", "적요", "상호", "가맹점", "거래처", "거래상대방", "표시내용"),
    "입금액": ("입금액", "입금", "받은금액", "받은 금액", "입금금액"),
    "출금액": ("출금액", "출금", "보낸금액", "보낸 금액", "쓴 금액", "출금금액", "이용금액"),
    "잔액": ("잔액", "거래후잔액", "거래 후 잔액", "예금잔액"),
    "원거래유형": ("거래유형", "거래 유형", "구분", "입출금구분", "거래구분"),
    "메모": ("메모", "비고", "내메모", "적요메모"),
    "거래시간": ("거래시간", "거래 시간", "시간", "이용시간", "승인시간"),
    "금액": ("금액", "거래금액", "거래 금액"),
}

BANK_PATTERNS = {
    "카카오뱅크": r"카카오뱅크|kakao\s*bank",
    "토스뱅크": r"토스뱅크|toss\s*bank",
    "KB국민은행": r"KB국민|국민은행|KB스타",
    "하나은행": r"하나은행|하나원큐|KEB하나",
    "신한은행": r"신한은행|신한\s*SOL",
    "우리은행": r"우리은행|우리WON",
    "NH농협은행": r"NH농협|농협은행|올원뱅크",
    "IBK기업은행": r"IBK기업|기업은행|i-ONE",
}
SYNTHETIC_VERIFIED_BANKS = {"카카오뱅크", "토스뱅크"}


@dataclass(frozen=True)
class WorkbookInspection:
    sheet_name: str
    sheet_names: list[str]
    header_row: int
    columns: list[str]
    suggested_mapping: dict[str, str | None]
    confidence: dict[str, float]
    preview_rows: list[dict]
    source_format: str = "XLSX"
    encoding: str | None = None
    detected_bank: str = "기타 은행"
    bank_confidence: float = 0.0
    support_status: str = "실제 검증 필요"
    mapping_reasons: dict[str, str] | None = None
    observation_start: str | None = None
    observation_end: str | None = None
    period_basis: str = "거래 최소·최대일만 확인 · 수집 완전성 미확인"
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


def _key(value: object) -> str:
    return re.sub(r"[\s_\-()/]", "", str(value or "")).lower()


def suggest_column_mapping(columns: list[str]) -> tuple[dict[str, str | None], dict[str, float]]:
    mapping: dict[str, str | None] = {}
    confidence: dict[str, float] = {}
    for target in (*REQUIRED_FIELDS, *OPTIONAL_FIELDS, "금액"):
        aliases = {_key(alias) for alias in ALIASES[target]}
        best_column, best_score = None, 0.0
        for column in columns:
            candidate = _key(column)
            score = 1.0 if candidate in aliases else max(SequenceMatcher(None, candidate, alias).ratio() for alias in aliases)
            if score > best_score:
                best_column, best_score = column, score
        threshold = 0.62 if target in REQUIRED_FIELDS else 0.72
        mapping[target] = best_column if best_score >= threshold else None
        confidence[target] = round(best_score, 2) if mapping[target] else 0.0
    return mapping, confidence


def _mapping_reasons(mapping: dict[str, str | None], confidence: dict[str, float]) -> dict[str, str]:
    reasons = {}
    for field, column in mapping.items():
        if not column:
            reasons[field] = "일치 후보 없음 · 사용자 확인 필요"
        elif confidence[field] >= 0.99:
            reasons[field] = f"'{column}' 열 이름이 알려진 별칭과 일치"
        else:
            reasons[field] = f"'{column}' 문자열 유사도 {confidence[field]:.0%} · 사용자 확인 필요"
    return reasons


def _detect_bank(preview: pd.DataFrame, columns: list[str]) -> tuple[str, float, str]:
    text = " ".join(columns + [str(value) for value in preview.astype(str).to_numpy().ravel()])
    for bank, pattern in BANK_PATTERNS.items():
        if re.search(pattern, text, re.IGNORECASE):
            status = "합성 형식 검증" if bank in SYNTHETIC_VERIFIED_BANKS else "일반 열 매핑 합성 검증 · 실제 발급 파일 확인 필요"
            return bank, 0.9, status
    return "기타 은행", 0.2, "일반 열 매핑 가능 · 은행과 실제 발급 형식 확인 필요"


def _observation_period(preview: pd.DataFrame) -> tuple[str | None, str | None, str]:
    text = " ".join(str(value) for value in preview.astype(str).to_numpy().ravel())
    pattern = re.compile(
        r"(?:조회\s*기간|거래\s*기간|기간)?\s*[:：]?\s*"
        r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})\s*(?:~|～|-|부터)\s*"
        r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})"
    )
    match = pattern.search(text)
    if not match:
        return None, None, "거래 최소·최대일만 확인 · 수집 완전성 미확인"
    values = [int(value) for value in match.groups()]
    start = f"{values[0]:04d}-{values[1]:02d}-{values[2]:02d}"
    end = f"{values[3]:04d}-{values[4]:02d}-{values[5]:02d}"
    return start, end, "파일의 조회 기간 문구 · 사용자 최종 확인 필요"


def estimate_header_row(preview: pd.DataFrame) -> tuple[int, float]:
    best_row, best_score = 0, -1.0
    alias_keys = {target: {_key(alias) for alias in aliases} for target, aliases in ALIASES.items()}
    for index, row in preview.iterrows():
        values = [_key(value) for value in row.dropna() if _key(value)]
        matched = sum(any(value in aliases for value in values) for aliases in alias_keys.values())
        score = matched * 10 + min(len(values), 8)
        if score > best_score:
            best_row, best_score = int(index), score
    return best_row, best_score


def inspect_transaction_file(data: bytes, filename: str = "", password: str = "") -> WorkbookInspection:
    source = load_tabular_source(data, filename, password)
    try:
        candidates = []
        raw_previews = {}
        for sheet in source.sheet_names:
            preview = source.read(sheet_name=sheet, header=None, nrows=40)
            raw_previews[sheet] = preview
            header, score = estimate_header_row(preview)
            candidates.append((score, sheet, header))
        if not candidates:
            raise UnsupportedFormatError("거래내역 시트를 찾지 못했습니다.")
        _, sheet_name, header_row = max(candidates, key=lambda item: item[0])
        sample = source.read(sheet_name=sheet_name, header=header_row, nrows=8)
    except UnsupportedFormatError:
        raise
    except Exception as exc:
        raise UnsupportedFormatError("파일의 시트·구분자와 제목 행을 확인하지 못했습니다. 파일이 손상되지 않았는지 확인해 주세요.") from exc
    columns = [str(column).strip() for column in sample.columns if not str(column).startswith("Unnamed")]
    mapping, confidence = suggest_column_mapping(columns)
    preview = sample.loc[:, [column for column in sample.columns if str(column).strip() in columns]].fillna("").head(5)
    bank, bank_confidence, support_status = _detect_bank(raw_previews[sheet_name], columns)
    observation_start, observation_end, period_basis = _observation_period(raw_previews[sheet_name])
    return WorkbookInspection(
        sheet_name,
        list(source.sheet_names),
        header_row,
        columns,
        mapping,
        confidence,
        preview.to_dict("records"),
        source.source_format,
        source.encoding,
        bank,
        bank_confidence,
        support_status,
        _mapping_reasons(mapping, confidence),
        observation_start,
        observation_end,
        period_basis,
        source.warnings,
    )


def inspect_workbook(data: bytes, password: str = "") -> WorkbookInspection:
    """Backward-compatible inspector; content detection is used instead of the extension."""
    return inspect_transaction_file(data, password=password)


def _clean_amount(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.replace(r"[^0-9.\-+]", "", regex=True).replace({"": "0", "nan": "0"})
    return pd.to_numeric(cleaned, errors="coerce").fillna(0)


def normalize_workbook(
    data: bytes,
    bank: str,
    password: str = "",
    *,
    sheet_name: str | None = None,
    header_row: int | None = None,
    mapping: Mapping[str, str | None] | None = None,
    filename: str = "",
) -> pd.DataFrame:
    inspection = inspect_transaction_file(data, filename, password)
    chosen_sheet = sheet_name if sheet_name is not None else inspection.sheet_name
    chosen_header = header_row if header_row is not None else inspection.header_row
    selected = dict(mapping or inspection.suggested_mapping)
    source = load_tabular_source(data, filename, password)
    try:
        raw = source.read(sheet_name=chosen_sheet, header=chosen_header)
    except Exception as exc:
        raise UnsupportedFormatError("선택한 시트·CSV와 제목 행으로 파일을 읽지 못했습니다.") from exc
    normalized_names = {str(column).strip(): column for column in raw.columns}
    missing = [field for field in ("거래일시", "거래내용") if not selected.get(field) or selected[field] not in normalized_names]
    has_split_amounts = (
        all(selected.get(field) in normalized_names for field in ("입금액", "출금액"))
        and selected.get("입금액") != selected.get("출금액")
    )
    has_single_amount = selected.get("금액") in normalized_names
    if missing:
        raise UnsupportedFormatError(f"'{missing[0]}'에 해당하는 열을 찾지 못했습니다. 아래 열 매핑에서 직접 선택해 주세요.")
    if not has_split_amounts and not has_single_amount:
        raise UnsupportedFormatError("입금액·출금액 열 또는 단일 금액 열을 찾지 못했습니다. 아래 열 매핑에서 직접 선택해 주세요.")

    result = pd.DataFrame(index=raw.index)
    date_values = raw[normalized_names[selected["거래일시"]]].astype(str)
    time_column = selected.get("거래시간")
    if time_column in normalized_names and time_column != selected.get("거래일시"):
        date_values = date_values.str.strip() + " " + raw[normalized_names[time_column]].fillna("").astype(str).str.strip()
    result["거래일시"] = pd.to_datetime(date_values, errors="coerce")
    result["거래내용"] = raw[normalized_names[selected["거래내용"]]].fillna("").astype(str).str.strip()
    if has_split_amounts:
        result["입금액"] = _clean_amount(raw[normalized_names[selected["입금액"]]]).abs()
        result["출금액"] = _clean_amount(raw[normalized_names[selected["출금액"]]]).abs()
    else:
        amount = _clean_amount(raw[normalized_names[selected["금액"]]])
        direction_column = selected.get("원거래유형")
        if direction_column in normalized_names:
            direction = raw[normalized_names[direction_column]].fillna("").astype(str)
            incoming = direction.str.contains("입금|받|수입|환불", regex=True)
            result["입금액"] = amount.abs().where(incoming, 0)
            result["출금액"] = amount.abs().where(~incoming, 0)
        else:
            if not ((amount > 0).any() and (amount < 0).any()):
                raise UnsupportedFormatError("단일 금액 열의 입출금 방향을 확정할 수 없습니다. 거래구분 열을 연결해 주세요.")
            result["입금액"] = amount.clip(lower=0)
            result["출금액"] = (-amount.clip(upper=0)).abs()
    for target in ("잔액",):
        column = selected.get(target)
        result[target] = _clean_amount(raw[normalized_names[column]]) if column in normalized_names else 0.0
    for target in ("원거래유형", "메모"):
        column = selected.get(target)
        result[target] = raw[normalized_names[column]].fillna("").astype(str) if column in normalized_names else ""
    result["원본행번호"] = raw.index.to_series().astype(int) + chosen_header + 2
    original_count = len(result)
    invalid_date = result["거래일시"].isna()
    zero_amount = (result["입금액"] == 0) & (result["출금액"] == 0)
    result = result[~invalid_date & ~zero_amount].copy()
    if result.empty:
        raise ValidationError("날짜와 금액이 유효한 거래 행이 없습니다. 제목 행과 열 매핑을 다시 확인해 주세요.")
    classified = [
        classify_type(
            row["거래내용"],
            row["입금액"],
            row["출금액"],
            row["원거래유형"],
        )
        for _, row in result.iterrows()
    ]
    result["표준거래유형"] = [value[0] for value in classified]
    result["소비포함여부"] = pd.Series([value[1] for value in classified], index=result.index, dtype=bool)
    result["소비카테고리"] = result["거래내용"].map(classify_category)
    result["원본은행"] = bank
    result = result[NORMALIZED_COLUMNS].sort_values("거래일시").reset_index(drop=True)
    duplicate_count = int(result.duplicated(subset=["거래일시", "거래내용", "입금액", "출금액"], keep=False).sum())
    observation_start = inspection.observation_start if inspection else None
    observation_end = inspection.observation_end if inspection else None
    period_basis = inspection.period_basis if inspection else "사용자 지정 제목 행 · 조회 기간 미확인"
    result.attrs["preprocessing_report"] = {
        "원본행수": original_count, "분석행수": len(result), "제외행수": original_count - len(result),
        "날짜오류행": int(invalid_date.sum()), "금액없음행": int((zero_amount & ~invalid_date).sum()), "중복후보행": duplicate_count,
        "입금합계": float(result["입금액"].sum()), "출금합계": float(result["출금액"].sum()),
        "파일형식": source.source_format, "인코딩": source.encoding,
        "조회시작일": observation_start, "조회종료일": observation_end, "기간근거": period_basis,
        "수집완전성확인": bool(observation_start and observation_end),
    }
    return result
