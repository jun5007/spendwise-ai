"""일정 제목을 기기 안에서 분류한다. 예문만 메모리에 색인하고 이용자 입력은 저장하지 않는다."""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from functools import lru_cache
from math import log, sqrt
import re
import unicodedata


# 횟수는 한 사람의 한 일정에 대한 가정이다. 단가는 별도로 거래 기록에서 구한다.
ACTIVITIES = {
    '회식·뒤풀이': {'식비': 1},
    '친구와 식사': {'식비': 1},
    '카페 약속': {'카페·간식': 1},
    '팀플 회의': {'식비': 1, '카페·간식': 1},
    '통학 수업': {'교통': 2},
    '시험·도서관 공부': {'편의점': 1},
    '동아리 모임': {'식비': 1, '문화·여가': 1},
    '영화·공연': {'문화·여가': 1},
    '장보기': {'장보기': 1},
    '선물 준비': {'쇼핑': 1},
    '지출 없는 일정': {},
    '기타 일정': {},
}
EXAMPLES = {
    '회식·뒤풀이': ('회식', '학과 회식', '알바 회식', '동아리 회식', '부서 회식', '연구실 회식',
                 '과 회식 가는 날', '팀 회식', '개강총회 뒤풀이', '축제 끝나고 뒷풀이',
                 '종강 파티', '과 동기들이랑 술 한잔', '동아리 뒤풀이', '신입생 환영회', '새내기 과팅'),
    '친구와 식사': ('친구와 식사', '점심', '저녁 약속', '동기랑 저녁 먹기', '친구랑 밥', '밥약',
                 '선배랑 밥약', '학식', '점심 약속', '같이 고기 먹기', '피자 먹으러 가기',
                 '동생이랑 외식', '과제 끝나고 치킨', '팀플 끝나고 저녁', '떡볶이 먹기', '배달 음식'),
    '카페 약속': ('카페', '커피', '팀플 끝나고 카페', '공강에 카페', '친구랑 카페 가기',
               '카페에서 팀플', '동기랑 커피 한잔', '디저트 먹으러 가기', '카페에서 과제', '카공', '아아 테이크아웃'),
    '팀플 회의': ('팀플', '팀플 회의', '조별 과제 모임', '조모임', '조별 발표 준비',
              '팀 프로젝트 회의', '팀원들과 과제', '팀 회의', '캡스톤 회의', '대면 팀플'),
    '통학 수업': ('통학', '등교', '버스 타고 학교', '지하철로 등교', '통학 수업', '학교 왕복',
               '학교 가는 날', '전공 수업 가기', '오전 강의 들으러 가기', '셔틀 타고 등교'),
    '시험·도서관 공부': ('시험공부', '도서관 공부', '도서관에서 시험 준비', '도서관 열람실 공부', '밤샘 공부',
                     '중간고사 준비', '기말 공부', '공시 공부', '시험 기간 독서실', '도서관 간식 사기'),
    '동아리 모임': ('동아리 모임', '동아리 정기 모임', '학회 모임', '동아리 정모', '동아리 활동',
                '소모임 정모', '밴드부 정기 모임', '학회 정기모임'),
    '영화·공연': ('영화', '영화관', '동기랑 영화 보기', '시사회', '뮤지컬', '연극 보기', '전시 보러 가기',
               '졸업전시 관람', '전시회', '페스티벌', '콘서트', '영화 약속', '공연 관람', '야구장 직관', '축구 경기 직관'),
    '장보기': ('장보기', '마트', '마트에서 장 보기', '자취방 식재료 사기', '일주일치 장보기',
            '반찬 사러 가기', '식료품 장보기', '과일이랑 채소 사기', '기숙사 간식 장보기'),
    '선물 준비': ('생일 선물', '선물', '졸업 선물 준비', '친구 생일 선물 사기', '어버이날 선물',
              '선물 고르기', '생일 꽃다발', '동기 생일 케이크 사기'),
    '지출 없는 일정': ('온라인 팀플', '줌 회의', '화상 회의', '비대면 수업', '온라인 강의', '집에서 과제',
                  '집에서 공부', '집에서 쉬기', '교내 산책', '도서관 책 반납', '과제 제출', '학교 운동장 산책'),
}


def clean_title(value):
    if not isinstance(value, str):
        raise ValueError('일정 이름을 입력해 주세요.')
    title = ' '.join(unicodedata.normalize('NFKC', value).split())
    if not title or len(title) > 72 or any(unicodedata.category(ch).startswith('C') for ch in title):
        raise ValueError('일정 이름은 1~72자로 적어 주세요.')
    return title


def _terms(text):
    words = re.findall(r'[가-힣a-z0-9]+', text.casefold())
    compact = ''.join(words)
    tokens = Counter('w:' + word for word in words)
    for n in (2, 3):
        tokens.update(compact[i:i+n] for i in range(len(compact) - n + 1))
    return tokens


def _vector(counts, weights, unseen):
    values = {s: (1 + log(count)) * weights.get(s, unseen) for s, count in counts.items()}
    length = sqrt(sum(v*v for v in values.values())) or 1
    return {s: v / length for s, v in values.items()}


@lru_cache(maxsize=1)
def _model():
    samples = [(kind, _terms(phrase)) for kind, phrases in EXAMPLES.items() for phrase in phrases]
    frequencies = Counter(term for _, counts in samples for term in counts)
    weights = {s: 1 + log((1 + len(samples)) / (1 + count)) for s, count in frequencies.items()}
    unseen = 1 + log(1 + len(samples))
    return weights, unseen, [(k, _vector(c, weights, unseen)) for k, c in samples]


# 단독으로도 활동을 가리키는 학습 예문. 조사나 일정 설명이 붙었을 때 함께 사용한다.
_ANCHORS = {phrase: kind for kind, phrases in EXAMPLES.items() for phrase in phrases
            if re.fullmatch(r'[가-힣]{2,}', phrase)}
_PARTICLES = re.compile(r'(?:이|가|을|를|은|는|에|이면|이라|이라서|인데|이랑|하고|있는|있어|있음|예정)?$')


def classify_event(title):
    """문자 n-gram TF-IDF와 범주별 가까운 예문 두 개의 코사인 유사도를 사용한다."""
    title = clean_title(title)
    # 회비 숫자는 활동 종류를 설명하지 않는다.
    text = re.sub(r'(?:참가비|회비|입장료|내 몫|1인당)?\s*\d[\d.,만천백 원]*원', ' ', title)
    clauses = re.split(r'(?:끝나고|마치고|끝난 뒤|끝나면|끝난 후)\s*', text)
    if len(clauses) > 1 and len(clauses[-1].strip()) >= 2:
        text = clauses[-1]
    text = re.sub(r'[0-9]+\s*(?:년|월|일|시|분|명|시반|차)(?:에|까지|부터)?', ' ', text)
    words = re.findall(r'[가-힣]+', text)
    anchors = {kind for word in words for phrase, kind in _ANCHORS.items()
               if word.startswith(phrase) and _PARTICLES.fullmatch(word[len(phrase):])}
    weights, unseen, examples = _model()
    query = _vector(_terms(text), weights, unseen)
    by_kind = defaultdict(list)
    for kind, example in examples:
        score = sum(value * query.get(key, 0) for key, value in example.items())
        by_kind[kind].append(score)
    scores = []
    for kind, matches in by_kind.items():
        best, runner = sorted(matches, reverse=True)[:2]
        score = 0.85 * best + 0.15 * runner
        if len(anchors) == 1 and kind in anchors:
            score = max(score, 0.53)
        scores.append((score, kind))
    scores.sort(reverse=True)
    best, kind = scores[0]
    if best < 0.21 or best - scores[1][0] < 0.035:
        return '기타 일정'
    return kind


# 1인 금액이 명시돼 있을 때만 여러 금액 중 하나를 선택한다. 인원수·날짜는 금액이 아니다.
_NUM = r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?'
_CURRENCY = rf'(?<![\d.,])(?P<money>(?:{_NUM}\s*만\s*)?(?:{_NUM}\s*천\s*)?(?:{_NUM}\s*백\s*)?(?:{_NUM})?)\s*원'
_MONEY_RE = re.compile(_CURRENCY)
_PERSON = r'(?:1인(?:당|분)?|인당|각자|내\s*몫|본인\s*부담(?:금)?)'
_FEE = r'(?:회비|참가비|입장료)'
_PREFIX_END = r'(?:은|는)?\s*[:：=]?\s*$'
_PERSON_PREFIX = re.compile(_PERSON + _PREFIX_END)
_FEE_PREFIX = re.compile(_FEE + _PREFIX_END)
_GROUP = re.compile(r'(?:총액|전체|단체(?:\s*(?:비용|금액))?|합계|총)\s*(?:회비|금액|예산|비용)?\s*[:：=]?\s*$')
# '회비 2만'처럼 원을 생략한 표현은 회비나 1인 금액 표기가 있을 때만 인식한다.
_FEE_SHORTHAND = re.compile(rf'({_PERSON}|{_FEE})([은는]?\s*[:：=]?\s*)'
                            rf'((?:{_NUM}\s*만\s*)?(?:{_NUM}\s*천\s*)?(?:{_NUM}\s*백)?|{_NUM}\s*만)'
                            r'(?<!\s)(?=\s*(?:$|[,)/·]|씩))')
_FREE = re.compile(r'무료(?!\s*(?:아니|아님|아닌|아닐|취소))|회비[가는]?\s*(?:없|면제)|(?:선배|친구|교수님|회사)(?:가|이|님이)?\s*(?:사준|쏜다|부담)|더치페이\s*없')


def mixed_free_event(title):
    """A free component can coexist with another paid activity in the same plan."""
    if re.search(r'(?:전부|모두|전체|전액|모든\s*비용)(?:가|이|는|을)?\s*(?:무료|지원|면제)', title):
        return False
    domains = (r'셔틀|버스|지하철|택시|막차|교통', r'회식|뒤풀이|식사|학식|밥|저녁|점심',
               r'카페|커피|간식|디저트', r'공연|관람|입장|영화|전시', r'선물|교재|장보기')
    return sum(bool(re.search(pattern, title)) for pattern in domains) > 1


def stated_cost(title):
    """Return (amount, source) when the title gives a personal price, otherwise (None, '')."""
    title = _FEE_SHORTHAND.sub(lambda m: m[0]+'원' if m[3] else m[0], title)
    values = []
    for match in _MONEY_RE.finditer(title):
        raw = match['money'].strip()
        if not raw:
            continue
        won = sum(Decimal(number.replace(',', '')) * {'만': 10000, '천': 1000, '백': 100, '': 1}[unit]
                  for number, unit in re.findall(rf'({_NUM})\s*([만천백]?)', raw))
        if 0 <= won <= 1_000_000_000 and won == int(won):
            prefix = title[:match.start()].rstrip()
            if _GROUP.search(prefix):
                priority = 0
            elif _PERSON_PREFIX.search(prefix):
                priority = 3
            elif _FEE_PREFIX.search(prefix):
                priority = 2
            else:
                priority = 1
            values.append((int(won), priority))
    if values:
        top = max(rank for _, rank in values)
        candidates = {amount for amount, rank in values if rank == top}
        if top and len(candidates) == 1 and (top >= 3 or len(values) == 1):
            return candidates.pop(), '일정에 적은 금액'
    if not values and _FREE.search(title):
        return 0, '일정에 적은 무료·지원 조건'
    return None, ''
