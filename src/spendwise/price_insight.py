"""Explain monthly spending changes with an auditable CPI decomposition.

This module intentionally reuses SpendWise's conservative spending scope.  It
does not infer product quantities or causal effects from payment records.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

import pandas as pd

from .analysis import spending_only


RESULT_VERSION = "price-insight-1.0"
OFFLINE_SOURCE = "국가데이터처 2026년 10월 소비자물가동향(2026-11-03), 전년동월비"
OFFLINE_SOURCE_URL = "https://www.mods.go.kr/board.es?act=view&bid=213&list_no=447801&mid=a10301040100"
ECOS_BASE = "https://ecos.bok.or.kr/api"
ECOS_DEFAULT_STAT = "901Y009"
FIXED_FEE_CATEGORIES = {"주거/통신"}


@dataclass(frozen=True)
class CpiMapping:
    item: str
    annual_rate: float
    confidence: str
    note: str


# Broad categories are deliberately mapped conservatively.  Rates are official
# headline/division values; mixed SpendWise categories are marked as fallbacks.
DEFAULT_CPI_MAPPINGS: dict[str, CpiMapping] = {
    "식비": CpiMapping("총지수", 2.8, "대체 매핑", "외식·배달·장보기가 혼합되어 총지수를 사용"),
    "카페": CpiMapping("음식 및 숙박", 3.0, "확정에 가까운 매핑", "카페 품목을 별도 식별하지 못해 상위 지출목적 사용"),
    "교통": CpiMapping("교통", 6.8, "대체 매핑", "대중교통·택시·주유가 혼합될 수 있음"),
    "쇼핑": CpiMapping("의류 및 신발", 2.4, "대체 매핑", "상품 구성이 확인되지 않아 대표 항목 사용"),
    "여가": CpiMapping("오락 및 문화", 5.1, "확정에 가까운 매핑", "숙박·주점 등이 섞이면 부정확할 수 있음"),
    "주거/통신": CpiMapping("총지수", 2.8, "대체 매핑", "주거·통신 혼합 카테고리"),
    "교육": CpiMapping("교육", 1.7, "확정에 가까운 매핑", "개별 교육 서비스와 차이가 있을 수 있음"),
    "의료": CpiMapping("보건", 2.1, "확정에 가까운 매핑", "개별 의료·약국 품목과 차이가 있을 수 있음"),
    "금융수수료": CpiMapping("총지수", 2.8, "모호", "직접 대응하는 CPI 항목을 확정하지 않음"),
    "기타": CpiMapping("총지수", 2.8, "모호", "분류를 확인하기 전 총지수를 임시 사용"),
}


class PriceInsightError(ValueError):
    """A user-actionable Price Insight validation error."""


def _period(value: object) -> pd.Period:
    try:
        return pd.Period(value, freq="M")
    except Exception as exc:
        raise PriceInsightError("비교 기간은 YYYY-MM 형식의 유효한 월이어야 합니다.") from exc


def complete_observed_months(frame: pd.DataFrame | None) -> list[pd.Period]:
    """Return calendar months bounded by the available period evidence.

    This does not by itself prove that every source transaction was collected.
    Use :func:`observation_month_evidence` to distinguish date coverage from a
    user- or metadata-confirmed collection period.
    """
    if frame is None or frame.empty or "거래일시" not in frame:
        return []
    dates = pd.to_datetime(frame["거래일시"], errors="coerce").dropna()
    if dates.empty:
        return []
    report = frame.attrs.get("preprocessing_report", {})
    start = pd.to_datetime(report.get("조회시작일"), errors="coerce")
    end = pd.to_datetime(report.get("조회종료일"), errors="coerce")
    if pd.isna(start) or pd.isna(end):
        start, end = dates.min().normalize(), dates.max().normalize()
    months = pd.period_range(start.to_period("M"), end.to_period("M"), freq="M")
    return [
        month for month in months
        if start <= month.start_time.normalize() and end >= month.end_time.normalize()
    ]


def observation_month_evidence(frame: pd.DataFrame | None) -> dict:
    months = complete_observed_months(frame)
    if frame is None or frame.empty:
        return {"months": [], "confirmed": False, "basis": "데이터 없음", "warning": "비교할 거래가 없습니다."}
    report = frame.attrs.get("preprocessing_report", {})
    confirmed = bool(
        frame.attrs.get("user_period_confirmed")
        or frame.attrs.get("observation_confirmed")
        or report.get("수집완전성확인")
    )
    basis = str(report.get("기간근거") or "거래 최소·최대일")
    warning = (
        "파일 조회 기간 또는 사용자 확인을 근거로 월 경계를 확인했습니다. 그래도 다른 계좌·현금·누락 파일은 반영되지 않을 수 있습니다."
        if confirmed
        else "거래의 처음·마지막 날짜로 자료상 월 경계만 계산했습니다. 해당 기간의 모든 거래가 수집됐다는 뜻은 아닙니다."
    )
    return {"months": months, "confirmed": confirmed, "basis": basis, "warning": warning}


def recommend_decision_adjustment(result: dict, category: str) -> dict:
    """Translate an observed behaviour-related increase into a disclosed lab input.

    This is a convenience default, not an optimized or predicted saving rate.  It
    deliberately ignores the CPI baseline and never recommends more than 60%.
    """
    detail = result.get("detail")
    if not isinstance(detail, pd.DataFrame) or detail.empty:
        raise PriceInsightError("Decision Lab 추천값을 계산할 Price Insight 결과가 없습니다.")
    selected = detail.loc[detail["소비카테고리"].astype(str).eq(str(category))]
    if selected.empty:
        raise PriceInsightError("선택한 카테고리의 Price Insight 결과가 없습니다.")
    row = selected.iloc[0]
    compare_average = float(row["비교월평균"])
    behaviour_effect = float(row["결제빈도효과"]) + float(row["건당지출변화효과"])
    if compare_average <= 0 or behaviour_effect <= 0:
        rate = 0
    else:
        raw_rate = behaviour_effect / compare_average * 100
        rate = int(min(60, max(5, round(raw_rate / 5) * 5)))
    return {
        "소비카테고리": str(category),
        "추천감축률": rate,
        "행동관련증가": behaviour_effect,
        "비교월평균": compare_average,
        "근거": "물가 기준 효과를 제외한 결제 빈도·건당 지출 증가 비중을 5% 단위, 최대 60%로 제한",
        "한계": "관측 변화에서 만든 실험 시작값이며 실제 절약 가능액이나 최적 행동을 뜻하지 않습니다.",
    }


def suggested_periods(frame: pd.DataFrame | None) -> tuple[list[pd.Period], list[pd.Period], str]:
    """Prefer three year-over-year months, otherwise return a non-overlapping fallback."""
    months = complete_observed_months(frame)
    if len(months) < 2:
        return [], [], "완전히 관측된 월이 2개 이상 필요합니다. 부분 월은 월평균 비교에서 제외합니다."
    recent = months[-min(3, len(months) // 2):]
    prior_year = [month - 12 for month in recent]
    if all(month in months for month in prior_year):
        return prior_year, recent, "최근 기간과 전년 동일 월을 비교합니다."
    size = min(3, len(months) // 2)
    return months[-2 * size:-size], months[-size:], "전년 동일 월이 없어 인접 기간을 비교합니다. 계절 효과에 주의하세요."


def _validate_months(base_months: list[object], compare_months: list[object], available: list[pd.Period]) -> tuple[list[pd.Period], list[pd.Period]]:
    base = sorted({_period(value) for value in base_months})
    compare = sorted({_period(value) for value in compare_months})
    if not base or not compare:
        raise PriceInsightError("이전 기간과 비교 기간을 각각 한 달 이상 선택하세요.")
    if set(base) & set(compare):
        raise PriceInsightError("이전 기간과 비교 기간은 서로 겹칠 수 없습니다.")
    missing = sorted((set(base) | set(compare)) - set(available))
    if missing:
        raise PriceInsightError("부분 관측 월 또는 데이터에 없는 월은 비교할 수 없습니다: " + ", ".join(map(str, missing)))
    if max(base) >= min(compare):
        raise PriceInsightError("이전 기간은 비교 기간보다 앞서야 합니다.")
    return base, compare


def annual_rates_for_categories(
    categories: list[str],
    overrides: dict[str, float] | None = None,
) -> tuple[dict[str, float], pd.DataFrame]:
    """Return validated annual rates and the explicit category mapping table."""
    overrides = overrides or {}
    rates: dict[str, float] = {}
    rows = []
    for category in sorted(set(str(item) for item in categories)):
        mapping = DEFAULT_CPI_MAPPINGS.get(category, DEFAULT_CPI_MAPPINGS["기타"])
        rate = float(overrides.get(category, mapping.annual_rate))
        if not -100 < rate <= 1000:
            raise PriceInsightError(f"{category} 물가율은 -100%보다 크고 1000% 이하여야 합니다.")
        rates[category] = rate
        rows.append({
            "소비카테고리": category,
            "CPI항목": mapping.item,
            "연간물가율": rate,
            "매핑상태": mapping.confidence,
            "매핑근거": mapping.note,
        })
    return rates, pd.DataFrame(rows)


def _gap_months(base: list[pd.Period], compare: list[pd.Period]) -> float:
    serial = lambda values: sum(item.year * 12 + item.month for item in values) / len(values)
    gap = serial(compare) - serial(base)
    if gap <= 0:
        raise PriceInsightError("비교 기간은 이전 기간보다 뒤여야 합니다.")
    return gap


def _ratios(rates: dict[str, float], gap_months: float) -> dict[str, float]:
    ratios = {category: (1.0 + rate / 100.0) ** (gap_months / 12.0) for category, rate in rates.items()}
    if any(not pd.notna(value) or value <= 0 for value in ratios.values()):
        raise PriceInsightError("물가 배율은 0보다 커야 합니다.")
    return ratios


def compare_price_effects(
    frame: pd.DataFrame,
    base_months: list[object],
    compare_months: list[object],
    annual_rates: dict[str, float] | None = None,
    *,
    source: str = OFFLINE_SOURCE,
) -> dict:
    """Decompose category monthly-average changes without mutating ``frame``."""
    if frame is None or frame.empty:
        raise PriceInsightError("분석할 거래가 없습니다.")
    before = frame.copy(deep=True)
    observation = observation_month_evidence(frame)
    available = observation["months"]
    base, compare = _validate_months(base_months, compare_months, available)
    spend = spending_only(frame).copy()
    if spend.empty:
        raise PriceInsightError("소비로 확인된 거래가 없습니다.")
    spend["월"] = pd.to_datetime(spend["거래일시"]).dt.to_period("M")
    spend["소비카테고리"] = spend["소비카테고리"].fillna("기타").replace("", "기타").astype(str)
    categories = sorted(spend["소비카테고리"].unique())
    defaults, mapping = annual_rates_for_categories(categories, annual_rates)
    gap = _gap_months(base, compare)
    ratios = _ratios(defaults, gap)

    amount = spend.pivot_table(index="월", columns="소비카테고리", values="출금액", aggfunc="sum", fill_value=0)
    count = spend.pivot_table(index="월", columns="소비카테고리", values="출금액", aggfunc="size", fill_value=0)
    amount = amount.reindex(index=available, columns=categories, fill_value=0.0)
    count = count.reindex(index=available, columns=categories, fill_value=0.0)
    e0, e1 = amount.loc[base].mean(), amount.loc[compare].mean()
    n0, n1 = count.loc[base].mean(), count.loc[compare].mean()

    rows = []
    for category in categories:
        old, new = float(e0[category]), float(e1[category])
        old_n, new_n = float(n0[category]), float(n1[category])
        if old == 0 and new == 0:
            continue
        ratio = ratios[category]
        price = old * (ratio - 1.0)
        old_avg = old / old_n if old_n else None
        new_avg = new / new_n if new_n else None
        if category in FIXED_FEE_CATEGORIES:
            frequency = 0.0
            amount_change = new - old * ratio
            edge = "고정요금형"
        elif old_n > 0 and new_n > 0:
            frequency = (new_n - old_n) * old_avg * ratio
            amount_change = new_n * (new_avg - old_avg * ratio)
            edge = "일반"
        elif old_n == 0:
            frequency, amount_change, edge = new, 0.0, "신규 소비"
        else:
            frequency, amount_change, edge = -old * ratio, 0.0, "소비 중단"
        change = new - old
        residual = change - (price + frequency + amount_change)
        if abs(residual) > 1e-6:
            amount_change += residual
        rows.append({
            "소비카테고리": category,
            "이전월평균": old,
            "비교월평균": new,
            "월평균증감": change,
            "이전월평균횟수": old_n,
            "비교월평균횟수": new_n,
            "이전건당금액": old_avg,
            "비교건당금액": new_avg,
            "물가배율": ratio,
            "물가기준효과": price,
            "결제빈도효과": frequency,
            "건당지출변화효과": amount_change,
            "경계처리": edge,
        })
    detail = pd.DataFrame(rows).sort_values("월평균증감", key=lambda values: values.abs(), ascending=False).reset_index(drop=True)
    if detail.empty:
        raise PriceInsightError("선택한 기간에 비교할 소비가 없습니다.")
    totals = {key: float(detail[key].sum()) for key in ("이전월평균", "비교월평균", "월평균증감", "물가기준효과", "결제빈도효과", "건당지출변화효과")}
    totals["분해오차"] = totals["월평균증감"] - totals["물가기준효과"] - totals["결제빈도효과"] - totals["건당지출변화효과"]
    pd.testing.assert_frame_equal(frame, before)
    return {
        "version": RESULT_VERSION,
        "detail": detail,
        "totals": totals,
        "mapping": mapping,
        "base_months": base,
        "compare_months": compare,
        "gap_months": gap,
        "source": source,
        "source_url": OFFLINE_SOURCE_URL,
        "observation": observation,
        "assumptions": [
            "소비포함여부가 참이고 출금액이 양수인 거래만 사용합니다.",
            observation["warning"],
            "자료상 월 경계가 확인된 달만 월평균에 포함하며 자료가 없는 달을 소비 0원으로 만들지 않습니다.",
            "물가 기준 효과는 공공 CPI를 적용한 설명적 시뮬레이션이며 개인 구매가격의 인과 효과가 아닙니다.",
            "결제 횟수는 상품 수량이 아니며 건당 변화에는 품목·수량·할인·가맹점·묶음 결제 변화가 함께 섞입니다.",
            "환불·취소는 원결제와 자동 연결하지 않으며 기존 보수적 금융 거래 분류를 유지합니다.",
        ],
    }


def build_price_insight_report(result: dict) -> str:
    totals, detail = result["totals"], result["detail"]
    months = lambda values: ", ".join(str(value) for value in values)
    lines = [
        "# SpendWise Price Insight 보고서",
        "",
        "> 공공물가지표를 이용한 설명적 분해 모델입니다. 개인물가지수나 인과분석이 아닙니다.",
        "> 원본 거래명, 계좌, 메모, 비밀번호와 행 단위 거래는 포함하지 않습니다.",
        "",
        f"- 결과 버전: `{result['version']}`",
        f"- 이전 기간: {months(result['base_months'])}",
        f"- 비교 기간: {months(result['compare_months'])}",
        f"- CPI 출처/입력: {result['source']}",
        f"- 수집 기간 확인: {'확인됨' if result.get('observation', {}).get('confirmed') else '미확인 · 자료상 비교'}",
        f"- 기간 근거: {result.get('observation', {}).get('basis', '미확인')}",
        f"- 이전/비교 월평균: {totals['이전월평균']:,.0f}원 → {totals['비교월평균']:,.0f}원",
        f"- 월평균 증감: {totals['월평균증감']:+,.0f}원",
        f"- 물가 기준/결제 빈도/건당 지출 변화 효과: {totals['물가기준효과']:+,.0f}원 / {totals['결제빈도효과']:+,.0f}원 / {totals['건당지출변화효과']:+,.0f}원",
        f"- 분해 검산 오차: {totals['분해오차']:.6f}원",
        "",
        "| 카테고리 | 이전 월평균 | 비교 월평균 | 증감 | 물가 기준 | 결제 빈도 | 건당 지출 변화 | 경계 처리 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in detail.to_dict("records"):
        lines.append(
            f"| {row['소비카테고리']} | {row['이전월평균']:,.0f}원 | {row['비교월평균']:,.0f}원 | "
            f"{row['월평균증감']:+,.0f}원 | {row['물가기준효과']:+,.0f}원 | {row['결제빈도효과']:+,.0f}원 | "
            f"{row['건당지출변화효과']:+,.0f}원 | {row['경계처리']} |"
        )
    lines.extend(["", "## 가정과 한계", "", *[f"- {item}" for item in result["assumptions"]], ""])
    return "\n".join(lines)


def fetch_ecos_series(
    api_key: str,
    item_code: str,
    start: object,
    end: object,
    *,
    stat_code: str = ECOS_DEFAULT_STAT,
    opener=urlopen,
) -> pd.Series:
    """Fetch explicitly requested monthly ECOS values; never fill missing months."""
    key = str(api_key or "").strip()
    if not key:
        raise PriceInsightError("ECOS 인증키를 입력하세요. 키는 저장하거나 보고서에 포함하지 않습니다.")
    start_period, end_period = _period(start), _period(end)
    if end_period < start_period:
        raise PriceInsightError("ECOS 종료 월은 시작 월보다 빠를 수 없습니다.")
    url = (
        f"{ECOS_BASE}/StatisticSearch/{quote(key, safe='')}/json/kr/1/1000/"
        f"{quote(stat_code, safe='')}/M/{start_period.strftime('%Y%m')}/{end_period.strftime('%Y%m')}/{quote(str(item_code), safe='')}"
    )
    try:
        with opener(url, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise PriceInsightError(f"ECOS 네트워크 오류: {type(exc).__name__}") from None
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        raise PriceInsightError("ECOS 응답을 읽을 수 없습니다.") from None
    if "RESULT" in payload:
        result = payload["RESULT"]
        raise PriceInsightError(f"ECOS 인증/조회 오류: {result.get('CODE', 'UNKNOWN')}")
    rows = payload.get("StatisticSearch", {}).get("row", [])
    values = {}
    for row in rows:
        time = str(row.get("TIME", ""))
        try:
            values[pd.Period(f"{time[:4]}-{time[4:6]}", freq="M")] = float(row["DATA_VALUE"])
        except (KeyError, TypeError, ValueError):
            continue
    expected = list(pd.period_range(start_period, end_period, freq="M"))
    missing = [month for month in expected if month not in values]
    if missing:
        raise PriceInsightError("ECOS에 발표되지 않았거나 누락된 월이 있습니다: " + ", ".join(map(str, missing)))
    return pd.Series(values).sort_index()


def ratio_from_monthly_index(series: pd.Series, base_months: list[object], compare_months: list[object]) -> float:
    base = [_period(value) for value in base_months]
    compare = [_period(value) for value in compare_months]
    missing = [month for month in base + compare if month not in series.index]
    if missing:
        raise PriceInsightError("물가지수에 필요한 월이 없습니다: " + ", ".join(map(str, sorted(set(missing)))))
    ratio = float(series.loc[compare].mean() / series.loc[base].mean())
    if not pd.notna(ratio) or ratio <= 0:
        raise PriceInsightError("계산된 물가 배율은 0보다 커야 합니다.")
    return ratio
