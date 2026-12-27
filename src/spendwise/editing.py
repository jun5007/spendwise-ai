from __future__ import annotations

import pandas as pd


EDITABLE_COLUMNS = ["표준거래유형", "소비카테고리", "소비포함여부"]
NON_CONSUMPTION_TYPES = {
    "저축", "이체", "입금", "환불", "확인 필요", "투자원금",
    "본인계좌이체", "간편결제충전", "타인송금", "현금인출",
}


def apply_transaction_edits(original: pd.DataFrame, edited: pd.DataFrame) -> pd.DataFrame:
    """Apply user classifications without overwriting unmasked transaction text."""
    if len(original) != len(edited):
        raise ValueError("편집된 거래 행 수가 원본과 다릅니다.")
    result = original.copy(deep=True)
    for column in EDITABLE_COLUMNS:
        if column in edited:
            result[column] = edited[column].to_numpy()
    result.loc[result["표준거래유형"].isin(NON_CONSUMPTION_TYPES), "소비포함여부"] = False
    result.loc[result["표준거래유형"].eq("소비"), "소비포함여부"] = True
    changed_mask = pd.Series(False, index=result.index)
    for column in EDITABLE_COLUMNS:
        if column in original and column in result:
            changed_mask |= original[column].reset_index(drop=True).ne(result[column].reset_index(drop=True)).to_numpy()
    before_amount = float(original.loc[original["소비포함여부"].astype(bool), "출금액"].sum())
    after_amount = float(result.loc[result["소비포함여부"].astype(bool), "출금액"].sum())
    result.attrs["classification_review"] = {
        "수정거래수": int(changed_mask.sum()),
        "수정전소비금액": before_amount,
        "수정후소비금액": after_amount,
        "소비금액변화": after_amount - before_amount,
        "확인필요거래수": int(result["표준거래유형"].eq("확인 필요").sum()),
        "기타카테고리거래수": int(result["소비카테고리"].eq("기타").sum()),
    }
    return result

