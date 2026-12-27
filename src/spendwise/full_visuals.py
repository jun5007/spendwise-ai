"""Integrated visual views adapted from M-CHECK and 소비내역분석.

The functions accept only the normalized in-memory frame and return aggregates
or Plotly figures.  They never persist uploaded rows or call a network service.
"""
from __future__ import annotations

import calendar
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .analysis import spending_only


def month_spending(frame: pd.DataFrame | None, month: str) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["거래일시", "소비카테고리", "출금액"])
    data = spending_only(frame).copy()
    data["거래일시"] = pd.to_datetime(data["거래일시"], errors="coerce")
    data["출금액"] = pd.to_numeric(data["출금액"], errors="coerce")
    return data.loc[
        data["거래일시"].dt.to_period("M").astype(str).eq(month)
        & data["출금액"].gt(0)
    ].copy()


def dashboard_aggregates(frame: pd.DataFrame | None, month: str) -> dict:
    data = month_spending(frame, month)
    if data.empty:
        empty = pd.DataFrame()
        return {"category": empty, "daily": empty, "monthly": empty}
    category = (data.groupby("소비카테고리", dropna=False)["출금액"]
                .agg(합계="sum", 건수="count").reset_index()
                .rename(columns={"소비카테고리": "카테고리"})
                .sort_values("합계", ascending=False))
    category["비중(%)"] = (category["합계"] / category["합계"].sum() * 100).round(1)
    data["일자"] = data["거래일시"].dt.date
    daily = data.groupby("일자", as_index=False)["출금액"].sum().rename(columns={"출금액": "금액"})
    all_spend = spending_only(frame).copy()
    all_spend["거래일시"] = pd.to_datetime(all_spend["거래일시"], errors="coerce")
    all_spend["출금액"] = pd.to_numeric(all_spend["출금액"], errors="coerce")
    all_spend["월"] = all_spend["거래일시"].dt.to_period("M").astype(str)
    monthly = all_spend.loc[all_spend["출금액"].gt(0)].groupby("월", as_index=False)["출금액"].sum().rename(columns={"출금액": "금액"})
    return {"category": category, "daily": daily, "monthly": monthly}


def original_pace_projection(observed_spent: int, *, month: str, as_of: date) -> dict:
    """Chae Taehoon's original calendar-day pace, explicitly labeled as an estimate."""
    year, mon = map(int, month.split("-"))
    days = calendar.monthrange(year, mon)[1]
    elapsed = max(1, min(days, as_of.day if (as_of.year, as_of.month) == (year, mon) else days))
    projected = int(round(int(observed_spent) / elapsed * days))
    return {"elapsed_days": elapsed, "days_in_month": days, "projected": projected,
            "formula": "관측 소비 ÷ 달력 경과일 × 해당 월 일수"}


def category_bar(category: pd.DataFrame):
    fig = px.bar(category, x="카테고리", y="합계", color="카테고리", text="합계",
                 title="카테고리별 지출 합계")
    fig.update_traces(texttemplate="%{text:,.0f}원", textposition="outside")
    fig.update_layout(showlegend=False, yaxis_title="금액(원)", xaxis_title=None, height=340)
    return fig


def category_donut(category: pd.DataFrame):
    fig = px.pie(category, names="카테고리", values="합계", hole=.42,
                 title="카테고리별 지출 비중")
    fig.update_layout(height=340)
    return fig


def daily_line(daily: pd.DataFrame):
    fig = px.line(daily, x="일자", y="금액", markers=True, title="일별 지출 추이")
    fig.update_layout(yaxis_title="금액(원)", xaxis_title="날짜", height=330)
    return fig


def monthly_line(monthly: pd.DataFrame):
    fig = px.line(monthly, x="월", y="금액", markers=True, title="월별 지출 추이")
    fig.update_layout(yaxis_title="금액(원)", xaxis_title="월", height=320)
    return fig


def mcheck_relative_bar(detail: pd.DataFrame):
    fig = go.Figure()
    fig.add_bar(name="이전 월평균", x=detail["category"], y=detail["base"], marker_color="#A8C9C1")
    fig.add_bar(name="비교 월평균", x=detail["category"], y=detail["compare"], marker_color="#167C71")
    fig.update_layout(barmode="group", title="카테고리별 이전·현재 상대 비교", height=360,
                      yaxis_title="월평균 소비금액(원)", legend_orientation="h")
    return fig


def mcheck_factor_bar(detail: pd.DataFrame):
    long = detail[["category", "price", "freq", "upgrade"]].melt(
        id_vars="category", var_name="요인", value_name="금액")
    long["요인"] = long["요인"].map({"price": "물가 기준", "freq": "결제 빈도", "upgrade": "건당 금액"})
    fig = px.bar(long, x="category", y="금액", color="요인", barmode="relative",
                 title="소비 변화 3요인 분해", color_discrete_map={
                     "물가 기준": "#D4A35A", "결제 빈도": "#4D8DB7", "건당 금액": "#8D6EAB"})
    fig.update_layout(height=380, xaxis_title="카테고리", yaxis_title="증감 기여액(원)", legend_orientation="h")
    return fig


def mcheck_waterfall(totals: dict):
    fig = go.Figure(go.Waterfall(
        x=["이전 지출", "물가 기준", "결제 빈도", "건당 금액", "현재 지출"],
        y=[totals["base"], totals["price"], totals["freq"], totals["upgrade"], totals["compare"]],
        measure=["absolute", "relative", "relative", "relative", "total"],
        connector={"line": {"color": "#8A9A9A"}},
    ))
    fig.update_layout(title="이전 지출에서 현재 지출까지", height=360, yaxis_title="월평균 금액(원)")
    return fig
