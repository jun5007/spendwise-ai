from __future__ import annotations

from io import BytesIO
from zipfile import BadZipFile, ZipFile

from .errors import DecryptionError, UnsupportedFormatError


def _is_xlsx(data: bytes) -> bool:
    try:
        with ZipFile(BytesIO(data)) as archive:
            return "[Content_Types].xml" in archive.namelist()
    except BadZipFile:
        return False


def decrypt_excel_in_memory(data: bytes, password: str = "") -> BytesIO:
    """Return an XLSX stream without ever writing decrypted bytes to disk."""
    if not data:
        raise UnsupportedFormatError("업로드한 파일이 비어 있습니다.")
    if _is_xlsx(data):
        stream = BytesIO(data)
        stream.seek(0)
        return stream
    try:
        import msoffcrypto
    except ImportError as exc:
        raise DecryptionError(
            "암호화 Excel 처리를 위한 msoffcrypto-tool이 설치되지 않았습니다."
        ) from exc
    try:
        encrypted = msoffcrypto.OfficeFile(BytesIO(data))
        if not password:
            raise DecryptionError("암호화 파일의 비밀번호를 입력해 주세요.")
        encrypted.load_key(password=password)
        output = BytesIO()
        encrypted.decrypt(output)
        output.seek(0)
        if not _is_xlsx(output.getvalue()):
            raise DecryptionError("복호화 결과가 올바른 .xlsx 파일이 아닙니다.")
        output.seek(0)
        return output
    except DecryptionError:
        raise
    except Exception as exc:
        raise DecryptionError(
            "파일을 열 수 없습니다. 비밀번호, 파일 손상 여부, .xlsx 형식을 확인해 주세요."
        ) from exc

