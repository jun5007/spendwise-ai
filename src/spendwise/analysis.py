from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest


def spending_only(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[frame["소비포함여부"].astype(bool) & (frame["출금액"] > 0)].copy()


def data_quality_report(frame: pd.DataFrame | None) -> dict:
    """Return aggregate-only evidence about what enters spending analysis.

    The report intentionally does not contain transaction descriptions, memos,
    account identifiers or row-level data.  Its sufficiency label is an
    operational UI guardrail, not a statistical confidence score.
    """
    if frame is None or frame.empty:
        return {
            "전체거래수": 0,
            "소비거래수": 0,
            "확인필요거래수": 0,
            "기타소비거래수": 0,
            "기타소비비중": 0.0,
            "관측소비액": 0.0,
            "환불입금액": 0.0,
            "분석기간일": 0,
            "시작일": None,
            "종료일": None,
            "데이터상태": "데이터 없음",
            "안내": "거래내역이 없어 소비 성향이나 생활비 기준선을 계산하지 않습니다.",
            "유형별건수": {},
        }

    spend = spending_only(frame)
    start = frame["거래일시"].min()
    end = frame["거래일시"].max()
    days = max(int((end.normalize() - start.normalize()).days) + 1, 1)
    review_mask = frame["표준거래유형"].eq("확인 필요")
    other = spend[spend["소비카테고리"].eq("기타")]
    total_spend = float(spend["출금액"].sum())
    refund_mask = frame["표준거래유형"].eq("환불") & (frame["입금액"] > 0)

    if days < 14 or len(spend) < 10:
        status = "부족"
        guidance = "관측 기간이 14일 미만이거나 소비 거래가 10건 미만이라 개인화 결과를 확정하지 않습니다."
    elif days < 28 or len(spend) < 20:
        status = "제한적"
        guidance = "짧은 기간의 관측값입니다. 월간 기준선과 소비 성향은 참고용으로만 확인하세요."
    else:
        status = "기본 분석 가능"
        guidance = "기본 집계가 가능한 분량이지만 계절성·현금 사용·다른 계좌 거래는 반영되지 않을 수 있습니다."

    return {
        "전체거래수": int(len(frame)),
        "소비거래수": int(len(spend)),
        "확인필요거래수": int(review_mask.sum()),
        "확인필요출금액": float(frame.loc[review_mask, "출금액"].sum()),
        "기타소비거래수": int(len(other)),
        "기타소비비중": float(other["출금액"].sum() / total_spend) if total_spend else 0.0,
        "관측소비액": total_spend,
        "환불입금액": float(frame.loc[refund_mask, "입금액"].sum()),
        "분석기간일": days,
        "시작일": start,
        "종료일": end,
        "데이터상태": status,
        "안내": guidance,
        "유형별건수": {str(key): int(value) for key, value in frame["표준거래유형"].value_counts().items()},
        "소비포함기준": "소비포함여부가 참이고 출금액이 0원보다 큰 거래",
        "환불처리기준": "환불 입금은 별도 표시하며 원결제와의 연결을 확인하지 않고 소비액에서 자동 차감하지 않음",
    }


def summaries(frame: pd.DataFrame) -> dict[str, pd.DataFrame | float | int]:
    spend = spending_only(frame)
    if spend.empty:
        return {"total": 0.0, "count": 0, "monthly": pd.DataFrame(), "weekly": pd.DataFrame(), "weekday": pd.DataFrame(), "category": pd.DataFrame()}
    spend["월"] = spend["거래일시"].dt.to_period("M").apply(lambda p: f"{p.year}년 {p.month}월")
    spend["주"] = spend["거래일시"].dt.to_period("W").apply(lambda p: f"{p.start_time.month}월 {p.start_time.day}일 주")
    weekdays = ["월", "화", "수", "목", "금", "토", "일"]
    spend["요일"] = pd.Categorical(spend["거래일시"].dt.day_of_week.map(dict(enumerate(weekdays))), weekdays, ordered=True)
    group = lambda key: spend.groupby(key, observed=False)["출금액"].sum().reset_index()
    return {"total": float(spend["출금액"].sum()), "count": len(spend), "monthly": group("월"), "weekly": group("주"), "weekday": group("요일"), "category": group("소비카테고리").sort_values("출금액", ascending=False)}


def detect_recurring(frame: pd.DataFrame, excluded_names: set[str] | None = None) -> pd.DataFrame:
    spend = spending_only(frame)
    excluded_names = excluded_names or set()
    if spend.empty:
        return pd.DataFrame(columns=["거래내용", "횟수", "평균금액", "평균간격일", "근거"])
    rows = []
    for name, group in spend.groupby("거래내용"):
        if name in excluded_names:
            continue
        if len(group) < 2:
            continue
        dates = group["거래일시"].sort_values()
        gaps = dates.diff().dt.days.dropna()
        avg_gap = float(gaps.mean()) if len(gaps) else 0
        amounts = group["출금액"]
        stable = amounts.mean() > 0 and amounts.std(ddof=0) / amounts.mean() <= 0.15
        if stable and 20 <= avg_gap <= 40:
            next_date = dates.max() + pd.to_timedelta(round(avg_gap), unit="D") if len(group) >= 3 else pd.NaT
            rows.append({
                "거래내용": name, "반복횟수": len(group), "평균금액": round(amounts.mean()), "평균결제간격일": round(avg_gap, 1),
                "다음예상결제일": next_date, "월간반복지출추정": round(amounts.mean() * 30.44 / avg_gap) if avg_gap else 0,
                "구독확인": "사용자 확인 필요", "근거": "금액 변동 15% 이내, 결제 간격 20~40일",
            })
    columns = ["거래내용", "반복횟수", "평균금액", "평균결제간격일", "다음예상결제일", "월간반복지출추정", "구독확인", "근거"]
    return pd.DataFrame(rows, columns=columns)


def detect_anomalies(frame: pd.DataFrame) -> pd.DataFrame:
    spend = spending_only(frame)
    if len(spend) < 8:
        return spend.iloc[0:0].assign(이상근거=pd.Series(dtype=str))
    features = np.column_stack([np.log1p(spend["출금액"]), spend["거래일시"].dt.day_of_week])
    model = IsolationForest(contamination=min(0.15, 2 / len(spend)), random_state=42)
    spend["이상후보"] = model.fit_predict(features) == -1
    median = max(float(spend["출금액"].median()), 1)
    def anomaly_reason(amount: float) -> str:
        ratio = amount / median
        direction = "평소보다 매우 큰 금액" if ratio >= 1 else "평소보다 매우 작은 금액"
        return f"{direction} · 일반 소비 중앙값의 {ratio:.1f}배 · 요일 패턴을 함께 비교한 후보"
    spend["이상근거"] = spend["출금액"].map(anomaly_reason)
    return spend[spend["이상후보"]].sort_values("출금액", ascending=False)


def diagnose(frame: pd.DataFrame) -> list[dict[str, str]]:
    summary = summaries(frame)
    category = summary["category"]
    spend = spending_only(frame)
    findings: list[dict[str, str]] = []
    if isinstance(category, pd.DataFrame) and not category.empty:
        top = category.iloc[0]
        share = float(top["출금액"]) / max(float(summary["total"]), 1)
        findings.append({"제목": f"{top['소비카테고리']} 지출 비중이 가장 큽니다", "근거": f"총 소비 {summary['total']:,.0f}원 중 {top['출금액']:,.0f}원({share:.1%})"})
    recurring = detect_recurring(frame)
    if not recurring.empty:
        findings.append({"제목": "반복 결제 후보가 있습니다", "근거": f"주기와 금액이 비슷한 결제 {len(recurring)}건을 찾았습니다."})
    if not spend.empty:
        weekday_names = {0: "월요일", 1: "화요일", 2: "수요일", 3: "목요일", 4: "금요일", 5: "토요일", 6: "일요일"}
        peak_weekday = weekday_names[int(spend["거래일시"].dt.day_of_week.value_counts().index[0])]
        peak_hour = int(spend["거래일시"].dt.hour.value_counts().index[0])
        findings.append({"제목": "소비가 집중되는 시점이 있습니다", "근거": f"거래 건수 기준 최다 요일은 {peak_weekday}, 최다 시간대는 {peak_hour}시입니다."})
        essential_categories = {"교통", "주거/통신", "교육", "의료"}
        essential = float(spend.loc[spend["소비카테고리"].isin(essential_categories), "출금액"].sum())
        optional = float(spend["출금액"].sum()) - essential
        findings.append({"제목": "필수 후보와 선택적 지출을 분리했습니다", "근거": f"카테고리 규칙 기준 필수 후보 {essential:,.0f}원, 선택적 후보 {optional:,.0f}원입니다. 실제 목적은 사용자가 수정해야 합니다."})
        monthly = spend.assign(월=spend["거래일시"].dt.to_period("M")).groupby("월")["출금액"].sum().sort_index()
        if len(monthly) >= 2:
            previous, current = float(monthly.iloc[-2]), float(monthly.iloc[-1])
            change = (current - previous) / previous if previous else 0
            findings.append({"제목": "최근 월 지출 변화를 확인했습니다", "근거": f"직전 월 {previous:,.0f}원 대비 최근 월 {current:,.0f}원으로 {change:+.1%} 변했습니다. 부분 월이면 직접 비교에 주의해야 합니다."})
    return findings

