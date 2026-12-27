"""Privacy-safe report exports built only from aggregate transaction data."""

from __future__ import annotations

import pandas as pd

from .analysis import data_quality_report, diagnose, spending_only, summaries
from .personalized_challenge import personalized_challenge_result


def category_report_table(frame: pd.DataFrame) -> pd.DataFrame:
    spend = spending_only(frame)
    if spend.empty:
        return pd.DataFrame(columns=["소비카테고리", "거래수", "지출합계", "소비비중"])
    table = (
        spend.groupby("소비카테고리", as_index=False)
        .agg(거래수=("출금액", "size"), 지출합계=("출금액", "sum"))
        .sort_values("지출합계", ascending=False)
    )
    total = float(table["지출합계"].sum())
    table["소비비중"] = table["지출합계"].div(total).fillna(0)
    return table


def build_category_csv(frame: pd.DataFrame) -> bytes:
    """Return Excel-friendly UTF-8 CSV without any row-level identifiers."""
    return category_report_table(frame).to_csv(index=False).encode("utf-8-sig")


def build_decision_lab_report(result: dict) -> str:
    """Export a reproducible aggregate-only Decision Lab experiment."""
    evidence = result["evidence"]
    summary = result["summary"]
    category_basis = result["category_basis"]
    lines = [
        "# SpendWise Decision Lab 실험 보고서",
        "",
        "> 교육용 조건부 시뮬레이션입니다. 실제 미래 지출·잔액·절약 효과를 보장하지 않습니다.",
        "> 계좌번호, 원본 거래명, 메모, 파일 비밀번호와 행 단위 거래는 포함하지 않습니다.",
        "",
        "## 재현 정보",
        "",
        f"- 결과 버전: `{evidence['결과버전']}`",
        f"- 사용 데이터 기간: {evidence['관측시작일']} ~ {evidence['관측종료일']} ({evidence['관측일수']}일)",
        f"- 전체 / 소비 포함 / 제외 거래: {evidence['전체거래수']} / {evidence['소비포함거래수']} / {evidence['분석제외거래수']}건",
        f"- 확인 필요 거래: {evidence['확인필요거래수']}건",
        f"- 데이터 판정: {evidence['데이터판정']} ({evidence['판정기준']})",
        f"- 실험 기간: {evidence['실험기간일']}일",
        f"- 동일 관측 소비 기준선: {evidence['관측소비기준선']:,.0f}원",
        "",
        "## 선택 조건과 결과",
        "",
        "| 시나리오 | 적용 조건 | 시뮬레이션 지출 | 기준선 차이 | 가상 예산 잔액 | 비상금 제외 여유 | 저축 목표 | 필수지출 | 만족 가정 |",
        "|---|---|---:|---:|---:|---:|---|---|---:|",
    ]
    for row in summary.to_dict("records"):
        lines.append(
            f"| {row['시나리오']} | {row['적용조건']} | {row['예상시뮬레이션지출']:,.0f}원 | "
            f"{row['관측기준선차이']:+,.0f}원 | {row['가상예산잔액']:,.0f}원 | {row['비상금제외여유']:,.0f}원 | "
            f"{'달성' if row['저축목표달성'] else '미달성'} | {row['필수지출유지']} | {row['생활만족가정']:+d}점 |"
        )
    lines.extend(["", "## 카테고리 계산 기준", "", "| 카테고리 | 거래 수 | 관측 합계 | 중앙값 | 관측 일평균 | 실험 기간 기준 | 필수 후보 |", "|---|---:|---:|---:|---:|---:|---|"])
    for row in category_basis.to_dict("records"):
        lines.append(
            f"| {row['소비카테고리']} | {row['거래수']} | {row['관측합계']:,.0f}원 | {row['거래중앙값']:,.0f}원 | "
            f"{row['관측일평균']:,.0f}원 | {row['실험기간기준']:,.0f}원 | {'예' if row['필수후보'] else '아니오'} |"
        )
    lines.extend([
        "",
        "## 계산 가정과 한계",
        "",
        *[f"- {item}" for item in result["assumptions"]],
        f"- 기타 카테고리 금액: {evidence['기타카테고리금액']:,.0f}원",
        f"- 확인 필요 출금액: {evidence['확인필요출금액']:,.0f}원 (소비로 임의 확정하지 않음)",
        "",
    ])
    return "\n".join(lines)


def build_markdown_report(frame: pd.DataFrame, challenge_state: dict | None = None) -> str:
    quality = data_quality_report(frame)
    summary = summaries(frame)
    categories = category_report_table(frame)
    findings = diagnose(frame)
    start = quality["시작일"]
    end = quality["종료일"]

    lines = [
        "# SpendWise AI 분석 요약",
        "",
        "> 이 파일은 집계 결과만 포함합니다. 계좌번호, 개인 이름, 원본 거래명, 메모와 원본 행은 포함하지 않습니다.",
        "",
        "## 분석 기간과 데이터 품질",
        "",
        f"- 분석 기간: {start:%Y-%m-%d} ~ {end:%Y-%m-%d} ({quality['분석기간일']}일)",
        f"- 전체 거래: {quality['전체거래수']:,}건",
        f"- 소비 분류 거래: {quality['소비거래수']:,}건",
        f"- 확인 필요 거래: {quality['확인필요거래수']:,}건",
        f"- 기타 카테고리 소비 비중: {quality['기타소비비중']:.1%}",
        f"- 데이터 상태: {quality['데이터상태']}",
        f"- 안내: {quality['안내']}",
        "",
        "## 소비 통계",
        "",
        f"- 관측 소비 합계: {float(summary['total']):,.0f}원",
        f"- 환불 입금 합계: {quality['환불입금액']:,.0f}원",
        f"- 포함 기준: {quality['소비포함기준']}",
        f"- 환불 기준: {quality['환불처리기준']}",
        "",
        "| 카테고리 | 거래 수 | 지출 합계 | 비중 |",
        "|---|---:|---:|---:|",
    ]
    for row in categories.itertuples(index=False):
        lines.append(f"| {row.소비카테고리} | {row.거래수:,} | {row.지출합계:,.0f}원 | {row.소비비중:.1%} |")

    lines.extend(["", "## 주요 관측 패턴", ""])
    if findings:
        for finding in findings:
            lines.append(f"- **{finding['제목']}**: {finding['근거']}")
    else:
        lines.append("- 소비로 확인된 거래가 부족해 패턴을 제시하지 않았습니다.")

    lines.extend([
        "",
        "## 분류 한계와 확인할 사항",
        "",
        "- 사람 이름이나 간편결제 사업자명만으로 거래 목적을 확정하지 않습니다.",
        "- `확인 필요` 거래는 사용자가 원본 은행 내역을 보고 직접 판단해야 합니다.",
        "- 환불은 원결제 연결이 확인되지 않아 소비 합계에서 자동 차감하지 않습니다.",
        "- 현금 사용, 다른 계좌와 관측 기간 밖 거래는 분석에 포함되지 않을 수 있습니다.",
    ])

    if challenge_state and challenge_state.get("_game_mode") == "personalized" and challenge_state.get("완료"):
        result = personalized_challenge_result(challenge_state)
        lines.extend([
            "",
            "## 개인 맞춤 챌린지 결과",
            "",
            f"- 월간 관측 기준선: {result['월간관측기준']:,.0f}원",
            f"- 선택된 이벤트의 관측 기준 합계: {result['이벤트관측기준']:,.0f}원",
            f"- 게임 선택 지출: {result['게임선택지출']:,.0f}원",
            f"- 시뮬레이션 차이: {result['시뮬레이션차이']:+,.0f}원",
            f"- 피드백: {result['피드백']}",
            f"- 주의: {result['주의']}",
        ])

    lines.extend([
        "",
        "## 다음 행동 제안",
        "",
        "1. 확인 필요 거래와 기타 카테고리를 먼저 검토합니다.",
        "2. 필수지출은 단순 감축 대상으로 보지 않고 계약·지원·대체 조건을 확인합니다.",
        "3. 다음 관측 기간의 실제 지출과 시뮬레이션 결과를 구분해 비교합니다.",
        "",
        "_SpendWise AI의 계산은 교육용 의사결정 보조이며 금융 자문이나 미래 잔액 보장이 아닙니다._",
    ])
    return "\n".join(lines) + "\n"
