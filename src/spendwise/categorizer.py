from __future__ import annotations

import re

CATEGORY_RULES = {
    "카페": r"스타벅스|투썸|메가커피|컴포즈|카페|coffee",
    "식비": r"식당|김밥|국밥|버거|치킨|피자|배달|요기요|배민|쿠팡이츠",
    "교통": r"교통|버스|지하철|택시|카카오.?T|철도|KTX",
    "쇼핑": r"쿠팡|무신사|올리브영|다이소|백화점|쇼핑",
    "여가": r"영화|CGV|메가박스|넷플릭스|유튜브|게임|노래방|여행",
    "주거/통신": r"월세|관리비|전기|가스|통신|휴대폰|인터넷",
    "교육": r"교재|서점|학원|강의|등록금",
    "의료": r"병원|약국|의원|치과",
    "금융수수료": r"수수료|이용료|해외결제수수료|매매수수료",
}


SIMPLE_PAY = r"카카오\s*페이|네이버\s*(?:페이|파이낸셜)|토스\s*페이|페이코|PAYCO"
INVESTMENT = r"증권|주식|펀드|ETF|CMA|ISA|연금저축|업비트|빗썸|코인|가상자산"
OWN_TRANSFER = r"본인\s*(?:명의)?\s*계좌|본인계좌|내\s*계좌|자기\s*계좌|계좌\s*간\s*이체"
PEER_TRANSFER = r"타인\s*송금|친구.*송금|지인.*송금|회비\s*송금|용돈\s*송금"


def classify_category(description: str) -> str:
    text = str(description or "")
    for category, pattern in CATEGORY_RULES.items():
        if re.search(pattern, text, re.IGNORECASE):
            return category
    return "기타"


def classify_type(
    description: str,
    deposit: float,
    withdrawal: float,
    original_type: str = "",
) -> tuple[str, bool]:
    """Classify conservatively using direction, description and bank type.

    A payment-provider or person's name alone is not enough evidence to call a
    transfer consumption or to identify it as the user's own account.  Ambiguous
    money movement is therefore excluded from spending until the user reviews it.
    """
    text = str(description or "")
    source_type = str(original_type or "")
    combined = f"{text} {source_type}"
    if deposit > 0:
        if re.search(r"환불|취소|캐시백|결제취소", combined, re.IGNORECASE):
            return "환불", False
        return "입금", False
    if withdrawal <= 0:
        return "확인 필요", False
    if re.search(r"환불|취소|결제취소", combined, re.IGNORECASE):
        return "확인 필요", False
    if re.search(r"적금|예금|저축|세이프\s*박스|저금통", combined, re.IGNORECASE):
        return "저축", False
    if re.search(INVESTMENT, combined, re.IGNORECASE):
        if re.search(r"수수료|이용료|세금", combined, re.IGNORECASE):
            return "소비", True
        return "투자원금", False
    if re.search(SIMPLE_PAY, combined, re.IGNORECASE):
        if re.search(r"충전|머니\s*충전|포인트\s*충전", combined, re.IGNORECASE):
            return "간편결제충전", False
        if re.search(r"결제|승인|구매|가맹점|주문|체크카드", combined, re.IGNORECASE):
            return "소비", True
        return "확인 필요", False
    if re.search(OWN_TRANSFER, combined, re.IGNORECASE):
        return "본인계좌이체", False
    if re.search(PEER_TRANSFER, combined, re.IGNORECASE):
        return "타인송금", False
    if re.search(r"ATM|현금\s*인출", combined, re.IGNORECASE):
        return "현금인출", False
    if re.search(r"이체|송금|계좌", combined, re.IGNORECASE):
        return "확인 필요", False
    return "소비", True

