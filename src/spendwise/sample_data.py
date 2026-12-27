from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import random
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from io import BytesIO


def _transactions(seed: int = 42):
    rng = random.Random(seed)
    start = datetime(2026, 7, 1, 9)
    merchants = [("스타벅스", 5500), ("학교앞김밥", 7500), ("대중교통", 1500), ("쿠팡 쇼핑", 32000), ("배달음식", 24000), ("CGV 영화", 15000)]
    rows = []
    for day in range(120):
        if day % 30 == 2:
            rows.append((start + timedelta(days=day), "넷플릭스", 0, 17000))
        if day % 14 == 0:
            rows.append((start + timedelta(days=day), "가상 급여", 500000, 0))
        if day % 21 == 0:
            rows.append((start + timedelta(days=day), "내 적금 이체", 0, 50000))
        if day % 45 == 10:
            rows.append((start + timedelta(days=day), "가상 쇼핑 환불", 12000, 0))
        name, amount = rng.choice(merchants)
        rows.append((start + timedelta(days=day, hours=rng.randrange(12)), name, 0, amount + rng.randrange(-1000, 1001, 500)))
    return rows


def _style(ws):
    for cell in ws[ws.max_row - len(_transactions())]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0F766E")
    ws.freeze_panes = f"A{ws.max_row - len(_transactions()) + 1}"
    for column, width in {"A": 22, "B": 24, "C": 16, "D": 16}.items():
        ws.column_dimensions[column].width = width


def create_sample_files(output_dir: str | Path) -> list[Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows = _transactions()
    files = []
    for bank in ("kakao", "toss"):
        wb = Workbook(); ws = wb.active; ws.title = "거래내역"
        ws.append(["가상 데이터 - 실제 금융정보가 아닙니다"]); ws.append(["SpendWise AI 테스트 전용"])
        headers = ["거래일시", "거래내용", "입금액", "출금액"] if bank == "kakao" else ["거래 일시", "내용", "입금", "출금"]
        if bank == "toss": ws.append(["조회기간: 2026-07-01 ~ 2026-10-31"])
        ws.append(headers)
        for row in rows: ws.append(row)
        _style(ws)
        path = output / f"sample_{bank}_bank.xlsx"; wb.save(path); files.append(path)
    return files


def encrypt_sample_bytes(plain_xlsx: bytes, password: str) -> bytes:
    """Create an encrypted synthetic fixture in memory (msoffcrypto encryption is experimental)."""
    from msoffcrypto.format.ooxml import OOXMLFile
    output = BytesIO()
    OOXMLFile(BytesIO(plain_xlsx)).encrypt(password, output)
    return output.getvalue()


if __name__ == "__main__":
    create_sample_files(Path(__file__).resolve().parents[2] / "data" / "samples")
