from __future__ import annotations

import pandas as pd


VALUE_COLUMNS = ["거래키", "만족도", "소비목적", "재소비의향", "유지희망", "개인메모"]
ESSENTIAL_PURPOSES = {"필수생활", "의료", "교통"}


def transaction_key(row: pd.Series) -> str:
    return f"{row.get('원본은행', '')}:{int(row.get('원본행번호', row.name))}"


def upsert_value_record(records: pd.DataFrame | None, key: str, satisfaction: int, purpose: str, repurchase: str, keep: bool, memo: str = "") -> pd.DataFrame:
    result = records.copy() if records is not None else pd.DataFrame(columns=VALUE_COLUMNS)
    row = {"거래키": key, "만족도": min(max(int(satisfaction), 1), 5), "소비목적": purpose, "재소비의향": repurchase, "유지희망": bool(keep), "개인메모": str(memo)[:200]}
    result = result[result["거래키"] != key]
    return pd.concat([result, pd.DataFrame([row])], ignore_index=True)


def analyze_values(frame: pd.DataFrame, records: pd.DataFrame | None) -> dict:
    if records is None or records.empty:
        return {"응답수": 0, "판단보류": True, "목적별": pd.DataFrame(), "높은만족": pd.DataFrame(), "낮은반복": pd.DataFrame(), "메모제외집계": {}}
    keyed = frame.copy()
    keyed["거래키"] = keyed.apply(transaction_key, axis=1)
    merged = keyed.merge(records, on="거래키", how="inner")
    purpose = merged.groupby("소비목적").agg(응답수=("만족도", "size"), 평균만족도=("만족도", "mean"), 지출액=("출금액", "sum")).reset_index()
    high = merged.sort_values(["만족도", "출금액"], ascending=[False, True]).head(5)
    low = merged[(merged["만족도"] <= 2) & (~merged["소비목적"].isin(ESSENTIAL_PURPOSES))].sort_values("출금액", ascending=False)
    return {
        "응답수": len(merged), "판단보류": len(merged) < 5, "목적별": purpose, "높은만족": high, "낮은반복": low,
        "메모제외집계": {"응답수": len(merged), "평균만족도": round(float(merged["만족도"].mean()), 2), "목적별평균": purpose[["소비목적", "평균만족도"]].to_dict("records")},
    }
