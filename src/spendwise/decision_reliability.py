"""Deterministic sensitivity analysis for Decision Lab assumptions."""

from __future__ import annotations

from copy import deepcopy
from itertools import product
import math

import numpy as np
import pandas as pd

from .decision_lab import ESSENTIAL_CATEGORIES, compare_decisions


RESULT_VERSION = "decision-reliability-1.0"


def _duplicate_candidate_keys(frame: pd.DataFrame) -> set[tuple[str, int]]:
    report = frame.attrs.get("multi_bank_report", {})
    candidates = report.get("중복후보")
    keys: set[tuple[str, int]] = set()
    if isinstance(candidates, pd.DataFrame):
        for row in candidates.to_dict("records"):
            keys.add((str(row["파일A"]), int(row["행A"])))
            keys.add((str(row["파일B"]), int(row["행B"])))
    return keys


def _assumption_frame(
    frame: pd.DataFrame,
    review_rate: float,
    cpi_delta: float,
    optional_variation: float,
) -> tuple[pd.DataFrame, int]:
    candidate = frame.copy(deep=True)
    candidate["출금액"] = candidate["출금액"].astype(float)
    protected_duplicates = _duplicate_candidate_keys(frame)
    review_mask = candidate["표준거래유형"].eq("확인 필요") & (candidate["출금액"] > 0)
    review_indexes = []
    for index, row in candidate.loc[review_mask].sort_values(["출금액", "거래일시"], ascending=[False, True]).iterrows():
        key = (str(row.get("원본파일ID", "")), int(row["원본행번호"]))
        if key not in protected_duplicates:
            review_indexes.append(index)
    include_count = min(math.ceil(len(review_indexes) * max(min(review_rate, 1.0), 0.0)), len(review_indexes))
    selected = review_indexes[:include_count]
    if selected:
        candidate.loc[selected, "표준거래유형"] = "소비"
        candidate.loc[selected, "소비포함여부"] = True
        candidate.loc[selected, "소비카테고리"] = candidate.loc[selected, "소비카테고리"].replace("", "기타").fillna("기타")

    spend_mask = candidate["소비포함여부"].astype(bool) & (candidate["출금액"] > 0)
    optional_mask = spend_mask & ~candidate["소비카테고리"].isin(ESSENTIAL_CATEGORIES)
    factor = max((1.0 + cpi_delta) * (1.0 + optional_variation), 0.0)
    candidate.loc[optional_mask, "출금액"] *= factor
    return candidate, include_count


def analyze_decision_reliability(
    frame: pd.DataFrame,
    starting_budget: float,
    days: int,
    fixed_expenses: float,
    emergency_fund: float,
    savings_goal: float,
    scenarios: list[dict],
    *,
    review_rates: tuple[float, ...] = (0.0, 0.5, 1.0),
    cpi_deltas: tuple[float, ...] = (-0.02, 0.0, 0.02),
    optional_variations: tuple[float, ...] = (-0.1, 0.0, 0.1),
    schedule_variations: tuple[float, ...] = (-0.2, 0.0, 0.2),
) -> dict:
    """Evaluate scenarios over a disclosed deterministic assumption grid."""
    if frame is None or frame.empty:
        raise ValueError("신뢰성 지도에 사용할 거래가 없습니다.")
    before = frame.copy(deep=True)
    combinations = list(product(review_rates, cpi_deltas, optional_variations, schedule_variations))
    if not combinations or len(combinations) > 625:
        raise ValueError("가정 조합은 1개 이상 625개 이하이어야 합니다.")

    rows = []
    baseline_result = None
    for run_id, (review_rate, cpi_delta, optional_variation, schedule_variation) in enumerate(combinations, start=1):
        assumed, included_count = _assumption_frame(frame, review_rate, cpi_delta, optional_variation)
        adjusted_scenarios = deepcopy(scenarios)
        for scenario in adjusted_scenarios:
            scenario["extra_spend"] = max(float(scenario.get("extra_spend", 0)) * (1.0 + schedule_variation), 0.0)
        result = compare_decisions(
            assumed,
            starting_budget,
            days,
            fixed_expenses,
            emergency_fund,
            savings_goal,
            adjusted_scenarios,
        )
        is_baseline = review_rate == 0 and cpi_delta == 0 and optional_variation == 0 and schedule_variation == 0
        if is_baseline:
            baseline_result = result
        for item in result["summary"].to_dict("records"):
            rows.append({
                "실행번호": run_id,
                "시나리오": item["시나리오"],
                "미확인소비가정": review_rate,
                "미확인포함건수": included_count,
                "CPI가정변화": cpi_delta,
                "비필수소비변동": optional_variation,
                "일정비용변동": schedule_variation,
                "예상시뮬레이션지출": float(item["예상시뮬레이션지출"]),
                "가상예산잔액": float(item["가상예산잔액"]),
                "저축목표달성": bool(item["저축목표달성"]),
                "필수지출유지": item["필수지출유지"],
            })
    detail = pd.DataFrame(rows)
    if baseline_result is None:
        baseline_result = compare_decisions(frame, starting_budget, days, fixed_expenses, emergency_fund, savings_goal, scenarios)

    ranges = (
        detail.groupby("시나리오", as_index=False)
        .agg(
            최소지출=("예상시뮬레이션지출", "min"),
            최대지출=("예상시뮬레이션지출", "max"),
            최소잔액=("가상예산잔액", "min"),
            최대잔액=("가상예산잔액", "max"),
            목표달성경우=("저축목표달성", "sum"),
            검증경우=("저축목표달성", "size"),
        )
    )
    ranges["결과상태"] = np.select(
        [ranges["목표달성경우"].eq(ranges["검증경우"]), ranges["목표달성경우"].eq(0)],
        ["가정 범위 내 목표 상태 유지", "가정 범위 내 모든 경우 목표 미충족"],
        default="일부 가정에서 목표 상태 변경",
    )

    winners = (
        detail.loc[detail.groupby("실행번호")["가상예산잔액"].idxmax(), ["실행번호", "시나리오"]]
        .rename(columns={"시나리오": "최고잔액시나리오"})
    )
    winner_names = sorted(winners["최고잔액시나리오"].unique())
    rank_reversal = len(winner_names) > 1

    dimension_labels = {
        "미확인소비가정": "확인 필요 거래 포함",
        "CPI가정변화": "CPI 가정",
        "비필수소비변동": "비필수 소비 변동",
        "일정비용변동": "예정 일정 비용",
    }
    sensitivity_rows = []
    for column, label in dimension_labels.items():
        grouped = detail.groupby(column)["가상예산잔액"].mean()
        sensitivity_rows.append({"가정": label, "평균잔액영향범위": float(grouped.max() - grouped.min())})
    sensitivity = pd.DataFrame(sensitivity_rows).sort_values("평균잔액영향범위", ascending=False).reset_index(drop=True)

    thresholds = []
    target_balance = float(emergency_fund) + float(savings_goal)
    for row, scenario in zip(baseline_result["summary"].to_dict("records"), baseline_result["scenarios"]):
        current_extra = float(scenario.get("extra_spend", 0))
        threshold = current_extra + float(row["가상예산잔액"]) - target_balance
        thresholds.append({
            "시나리오": row["시나리오"],
            "목표유지가능추가비용상한": max(threshold, 0.0),
            "현재목표달성": bool(row["저축목표달성"]),
            "해석": "이 상한을 초과하면 동일한 다른 가정에서 목표 상태가 바뀝니다." if threshold >= 0 else "현재 기준에서도 목표를 충족하지 못합니다.",
        })

    evidence = baseline_result["evidence"]
    passport = {
        "결과버전": RESULT_VERSION,
        "분석기간": f"{evidence['관측시작일']} ~ {evidence['관측종료일']}",
        "데이터판정": evidence["데이터판정"],
        "판정기준": evidence["판정기준"],
        "전체거래수": evidence["전체거래수"],
        "소비포함거래수": evidence["소비포함거래수"],
        "분석제외거래수": evidence["분석제외거래수"],
        "확인필요거래수": evidence["확인필요거래수"],
        "필수지출보호": "식비·교통·주거/통신·교육·의료 감축 계산 제외",
        "가정조합수": len(combinations),
        "CPI민감도범위": f"{min(cpi_deltas):+.1%} ~ {max(cpi_deltas):+.1%}",
        "비필수소비변동범위": f"{min(optional_variations):+.1%} ~ {max(optional_variations):+.1%}",
        "일정비용변동범위": f"{min(schedule_variations):+.1%} ~ {max(schedule_variations):+.1%}",
        "시나리오가정": "; ".join(
            f"{item.get('name', '시나리오')} · 조정 {item.get('reductions', {})} · 추가비용 {float(item.get('extra_spend', 0)):,.0f}원"
            for item in scenarios
        ),
        "순위변경": rank_reversal,
        "한계": "사용자가 지정한 결정론적 가정 격자이며 확률·신뢰구간·절약 보장이 아닙니다.",
    }
    pd.testing.assert_frame_equal(frame, before)
    return {
        "version": RESULT_VERSION,
        "detail": detail,
        "ranges": ranges,
        "sensitivity": sensitivity,
        "thresholds": pd.DataFrame(thresholds),
        "rank_reversal": rank_reversal,
        "winner_names": winner_names,
        "passport": passport,
        "baseline": baseline_result,
        "assumption_grid": {
            "review_rates": review_rates,
            "cpi_deltas": cpi_deltas,
            "optional_variations": optional_variations,
            "schedule_variations": schedule_variations,
        },
    }


def build_reliability_report(result: dict) -> str:
    passport = result["passport"]
    lines = [
        "# Decision Evidence Passport",
        "",
        "> 거래 원문이나 계좌정보 없이 집계와 가정만 기록한 결정론적 민감도 분석입니다.",
        "",
        *[f"- {key}: {value}" for key, value in passport.items()],
        "",
        "## 시나리오 범위",
        "",
        "| 시나리오 | 최소 지출 | 최대 지출 | 최소 잔액 | 최대 잔액 | 결과 상태 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for row in result["ranges"].to_dict("records"):
        lines.append(
            f"| {row['시나리오']} | {row['최소지출']:,.0f}원 | {row['최대지출']:,.0f}원 | "
            f"{row['최소잔액']:,.0f}원 | {row['최대잔액']:,.0f}원 | {row['결과상태']} |"
        )
    lines.extend(["", "## 목표 상태가 바뀌는 추가 비용 조건", ""])
    for row in result["thresholds"].to_dict("records"):
        lines.append(f"- {row['시나리오']}: {row['목표유지가능추가비용상한']:,.0f}원 · {row['해석']}")
    lines.extend(["", "원본 거래명, 메모, 계좌, 비밀번호, API 키와 원본 행은 포함하지 않습니다.", ""])
    return "\n".join(lines)
