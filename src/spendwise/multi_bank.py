"""Safe multi-file integration without automatic transaction deletion."""

from __future__ import annotations

import hashlib
from itertools import combinations

import pandas as pd

from .errors import ValidationError


def file_fingerprint(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _candidate_pairs(frame: pd.DataFrame) -> pd.DataFrame:
    columns = ["후보유형", "파일A", "행A", "파일B", "행B", "금액", "일자차이", "근거"]
    if frame.empty or "원본파일ID" not in frame:
        return pd.DataFrame(columns=columns)
    rows = []
    records = frame.reset_index(drop=True).copy()
    transfer_pattern = r"이체|송금|계좌|카드대금|카드결제|신용카드"
    records["_거래일"] = pd.to_datetime(records["거래일시"]).dt.normalize()
    records["_후보키워드"] = (
        records["거래내용"].fillna("").astype(str) + " "
        + records["표준거래유형"].fillna("").astype(str)
    ).str.contains(transfer_pattern, regex=True, case=False)

    # 금액/내용이 전혀 다른 모든 행을 O(n²)로 비교하지 않는다. 완전 동일 후보와
    # 이체·카드 후보가 될 수 있는 동일 금액 그룹만 제한적으로 비교한다.
    pair_indexes: set[tuple[int, int]] = set()
    exact_keys = ["거래일시", "거래내용", "출금액", "입금액"]
    for _, group in records.groupby(exact_keys, dropna=False, sort=False):
        if group["원본파일ID"].nunique() > 1:
            pair_indexes.update(combinations(group.index.tolist(), 2))

    amount_candidates: dict[float, set[int]] = {}
    for index, row in records.iterrows():
        if row["_후보키워드"]:
            for amount in (float(row["출금액"]), float(row["입금액"])):
                if amount > 0:
                    amount_candidates.setdefault(amount, set()).add(index)
        else:
            # 반대편 행에 이체 키워드가 있을 수 있으므로 금액 인덱스에는 포함한다.
            for amount in (float(row["출금액"]), float(row["입금액"])):
                if amount > 0:
                    amount_candidates.setdefault(amount, set()).add(index)
    keyword_indexes = set(records.index[records["_후보키워드"]])
    for indexes in amount_candidates.values():
        if indexes & keyword_indexes:
            pair_indexes.update(combinations(sorted(indexes), 2))

    for left_index, right_index in sorted(pair_indexes):
        left, right = records.iloc[left_index], records.iloc[right_index]
        if left["원본파일ID"] == right["원본파일ID"]:
            continue
        left_date, right_date = pd.Timestamp(left["거래일시"]), pd.Timestamp(right["거래일시"])
        day_gap = abs((left_date.normalize() - right_date.normalize()).days)
        left_out, right_out = float(left["출금액"]), float(right["출금액"])
        left_in, right_in = float(left["입금액"]), float(right["입금액"])
        exact = (
            left_date == right_date
            and str(left["거래내용"]) == str(right["거래내용"])
            and left_out == right_out
            and left_in == right_in
        )
        opposite = day_gap <= 2 and (
            (left_out > 0 and right_in > 0 and left_out == right_in)
            or (right_out > 0 and left_in > 0 and right_out == left_in)
        )
        keyword = bool(left["_후보키워드"] or right["_후보키워드"])
        same_outgoing = day_gap <= 2 and left_out > 0 and left_out == right_out and keyword
        if exact:
            candidate_type, amount, reason = "파일 간 완전 동일 거래", max(left_out, left_in), "시간·내용·입금·출금이 모두 같음"
        elif opposite and keyword:
            candidate_type, amount, reason = "계좌 간 이체 후보", max(left_out, right_out), "2일 이내 반대 방향 동일 금액과 이체 관련 표현"
        elif same_outgoing:
            candidate_type, amount, reason = "카드대금·중복 반영 후보", left_out, "2일 이내 동일 출금액과 카드/이체 관련 표현"
        else:
            continue
        rows.append({
            "후보유형": candidate_type,
            "파일A": left["원본파일ID"],
            "행A": int(left["원본행번호"]),
            "파일B": right["원본파일ID"],
            "행B": int(right["원본행번호"]),
            "금액": amount,
            "일자차이": day_gap,
            "근거": reason,
        })
    return pd.DataFrame(rows, columns=columns)


def combine_transaction_sources(sources: list[dict], *, same_owner_confirmed: bool) -> pd.DataFrame:
    if not same_owner_confirmed:
        raise ValidationError("모든 파일이 같은 사용자의 거래내역인지 확인해야 통합할 수 있습니다.")
    if not sources:
        raise ValidationError("통합할 정상 파일을 하나 이상 선택하세요.")
    hashes = [str(source.get("sha256", "")) for source in sources]
    if not all(hashes) or len(hashes) != len(set(hashes)):
        raise ValidationError("동일한 파일이 두 번 포함되었습니다. 파일 해시가 같은 업로드는 통합하지 않습니다.")

    frames = []
    source_rows = []
    for source in sources:
        frame = source.get("frame")
        if not isinstance(frame, pd.DataFrame) or frame.empty:
            raise ValidationError("정규화가 끝난 정상 파일만 통합할 수 있습니다.")
        copied = frame.copy(deep=True)
        source_id = str(source.get("source_id") or source["sha256"][:12])
        copied["원본파일ID"] = source_id
        frames.append(copied)
        source_rows.append({
            "원본파일ID": source_id,
            "은행": str(copied["원본은행"].iloc[0]),
            "거래건수": int(len(copied)),
            "입금합계": float(copied["입금액"].sum()),
            "출금합계": float(copied["출금액"].sum()),
            "시작일": pd.to_datetime(copied["거래일시"]).min().date().isoformat(),
            "종료일": pd.to_datetime(copied["거래일시"]).max().date().isoformat(),
        })

    combined = pd.concat(frames, ignore_index=True).sort_values("거래일시").reset_index(drop=True)
    candidates = _candidate_pairs(combined)
    source_summary = pd.DataFrame(source_rows)
    overlaps = []
    for left, right in combinations(source_rows, 2):
        start = max(pd.Timestamp(left["시작일"]), pd.Timestamp(right["시작일"]))
        end = min(pd.Timestamp(left["종료일"]), pd.Timestamp(right["종료일"]))
        if start <= end:
            overlaps.append({"파일A": left["원본파일ID"], "파일B": right["원본파일ID"], "겹침시작": start.date().isoformat(), "겹침종료": end.date().isoformat()})
    combined.attrs["multi_bank_report"] = {
        "파일수": len(sources),
        "거래건수": len(combined),
        "은행수": int(combined["원본은행"].nunique()),
        "입금합계": float(combined["입금액"].sum()),
        "출금합계": float(combined["출금액"].sum()),
        "원본별요약": source_summary,
        "기간겹침": pd.DataFrame(overlaps),
        "중복후보": candidates,
        "정책": "동일 파일 해시만 차단하며 거래 후보는 자동 삭제하지 않고 사용자 확인 전 그대로 보존",
    }
    combined.attrs["observation_confirmed"] = all(
        bool(source["frame"].attrs.get("preprocessing_report", {}).get("수집완전성확인")) for source in sources
    )
    return combined


def source_spending_summary(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["원본은행", "소비건수", "소비합계"])
    spend = frame[frame["소비포함여부"].astype(bool) & (frame["출금액"] > 0)]
    return (
        spend.groupby("원본은행", as_index=False)
        .agg(소비건수=("출금액", "size"), 소비합계=("출금액", "sum"))
        .sort_values("소비합계", ascending=False)
    )
