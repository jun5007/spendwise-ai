"""Content-aware, read-only loading for CSV, XLS and XLSX transaction files."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pandas as pd

from .crypto import decrypt_excel_in_memory
from .errors import DecryptionError, UnsupportedFormatError, ValidationError


MAX_UPLOAD_BYTES = 20 * 1024 * 1024
OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")


def _is_xlsx(data: bytes) -> bool:
    try:
        with ZipFile(BytesIO(data)) as archive:
            return "[Content_Types].xml" in archive.namelist() and any(
                name.startswith("xl/") for name in archive.namelist()
            )
    except BadZipFile:
        return False


def _decode_csv(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            continue
        return text, encoding
    raise UnsupportedFormatError("CSV 문자 인코딩을 확인하지 못했습니다. UTF-8 또는 CP949로 저장해 주세요.")


@dataclass
class TabularSource:
    source_format: str
    sheet_names: list[str]
    stream: BytesIO | None = None
    text: str | None = None
    encoding: str | None = None
    engine: str | None = None
    warnings: tuple[str, ...] = ()

    def read(self, *, sheet_name: str | None, header: int | None, nrows: int | None = None) -> pd.DataFrame:
        if self.source_format == "CSV":
            return pd.read_csv(
                StringIO(self.text or ""),
                header=header,
                nrows=nrows,
                sep=None,
                engine="python",
            )
        if self.stream is None:
            raise UnsupportedFormatError("Excel 데이터 스트림이 없습니다.")
        self.stream.seek(0)
        return pd.read_excel(
            self.stream,
            sheet_name=sheet_name,
            header=header,
            nrows=nrows,
            engine=self.engine,
        )


def load_tabular_source(data: bytes, filename: str = "", password: str = "") -> TabularSource:
    if not data:
        raise UnsupportedFormatError("업로드한 파일이 비어 있습니다.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationError(f"파일은 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB 이하만 처리합니다.")

    suffix = Path(filename).suffix.lower()
    warnings: list[str] = []
    if _is_xlsx(data):
        stream = BytesIO(data)
        workbook = pd.ExcelFile(stream, engine="openpyxl")
        detected = "XLSX"
        engine = "openpyxl"
    elif data.startswith(OLE_SIGNATURE):
        try:
            stream = BytesIO(data)
            workbook = pd.ExcelFile(stream, engine="xlrd")
            detected = "XLS"
            engine = "xlrd"
            if password:
                warnings.append("일반 XLS로 읽혔으므로 입력한 비밀번호는 사용하지 않았습니다.")
        except ImportError as exc:
            raise UnsupportedFormatError("구형 XLS를 읽으려면 xlrd가 필요합니다. 설치 안내를 확인해 주세요.") from exc
        except Exception:
            if not password:
                raise DecryptionError(
                    "암호화된 Excel로 보입니다. 암호화 XLSX이면 비밀번호를 입력하세요. 암호화 XLS는 지원하지 않습니다."
                ) from None
            # OOXML-encrypted XLSX is itself an OLE container. Preserve an
            # actionable password/corruption error; do not mislabel it as XLS.
            stream = decrypt_excel_in_memory(data, password)
            workbook = pd.ExcelFile(stream, engine="openpyxl")
            detected = "XLSX"
            engine = "openpyxl"
            warnings.append("메모리에서 복호화한 XLSX입니다. 복호화 파일은 저장하지 않았습니다.")
    else:
        text, encoding = _decode_csv(data)
        try:
            sample = pd.read_csv(StringIO(text), header=None, nrows=5, sep=None, engine="python")
        except Exception as exc:
            raise UnsupportedFormatError("CSV 열 구분자와 행 구조를 읽지 못했습니다.") from exc
        if sample.empty or sample.shape[1] < 2:
            raise UnsupportedFormatError("거래 열이 두 개 이상인 CSV가 필요합니다.")
        detected = "CSV"
        if suffix and suffix != ".csv":
            warnings.append(f"확장자는 {suffix}이지만 파일 내용은 CSV로 판별했습니다.")
        return TabularSource("CSV", ["CSV"], text=text, encoding=encoding, warnings=tuple(warnings))

    expected_suffix = ".xlsx" if detected == "XLSX" else ".xls"
    if suffix and suffix != expected_suffix:
        warnings.append(f"확장자는 {suffix}이지만 파일 내용은 {detected}로 판별했습니다.")
    return TabularSource(
        detected,
        list(workbook.sheet_names),
        stream=stream,
        engine=engine,
        warnings=tuple(warnings),
    )
