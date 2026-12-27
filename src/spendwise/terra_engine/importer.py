"""파일을 메모리에서 읽고 허용된 분석 열만 남깁니다. 원문 사용처는 저장하지 않습니다."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO, StringIO
import hashlib
import re
import unicodedata
import pandas as pd

CATEGORIES = ['식비', '편의점', '카페·간식', '장보기', '교통', '문화·여가', '교육',
              '쇼핑', '의료·건강', '자기관리', '주거·공과금', '통신·구독', '기타', '미분류']
SAFE_DETAILS = {
    '편의점':'편의점', '문화·여가':'문화·여가', '식비·외식':'식비', '교통·택시':'교통',
    '교통·대중교통':'교통', '카페·음료':'카페·간식', '학습·독서실':'교육',
    '장보기·마트':'장보기', '결제대행(분류미확인)':'미분류', '식품·음료':'식비',
    '의료·건강':'의료·건강', '자동판매기':'카페·간식', '교육·운전':'교육',
    '미용':'자기관리', '주점':'문화·여가', '생활서비스':'기타', '인쇄·복사':'교육',
    '도서·교육':'교육', '운동':'자기관리', '쇼핑':'쇼핑', '교육·시험':'교육',
    '문구·사무용품':'교육',
}
ALIASES = {
    'date':['이용일자','거래일시','거래일자','거래일','사용일자','승인일자','날짜','date'],
    'merchant':['이용가맹점','가맹점명','가맹점','사용처','적요','거래내용','내용','merchant'],
    'amount':['이용금액','승인금액','사용금액','출금액','찾으신금액','지출금액','금액','amount'],
    'industry':['업종','업종명','카테고리','category'],
    'refund':['취소금액','환불금액','refund'],
    'refund_date':['취소일자','취소일','환불일자','환불일','refund_date'],
    'cancel':['취소여부','취소구분'],
    'kind':['거래구분','입출금구분','거래유형'],
    'method':['이용구분','결제방법','결제구분'],
}
CANONICAL = ['id','date','category','detail','gross','refund','refund_date','kind',
             'included','fixed','duplicate_candidate','review']

class ImportProblem(ValueError):
    pass

class PasswordRequired(ImportProblem):
    """파일 열기 비밀번호가 필요한 Excel입니다."""

class WrongPassword(ImportProblem):
    """입력된 비밀번호로 파일을 열 수 없습니다."""

MAX_FILE_BYTES=20*1024*1024
OLE_MAGIC=bytes.fromhex('D0CF11E0A1B11AE1')

def _office_file(content:bytes):
    try:
        import msoffcrypto
    except ModuleNotFoundError:
        raise ImportProblem('암호화 Excel 지원 패키지가 필요합니다. 앱을 종료한 뒤 START_WINDOWS.bat를 다시 실행해 주세요.') from None
    return msoffcrypto.OfficeFile(BytesIO(content))

def excel_is_encrypted(content:bytes)->bool:
    """일반 OOXML은 ZIP, 암호화 OOXML과 구형 XLS는 OLE 컨테이너입니다."""
    if len(content)>MAX_FILE_BYTES:
        raise ImportProblem('파일당 20 MB 이하로 업로드해 주세요.')
    if not content.startswith(OLE_MAGIC):
        return False
    try:
        return bool(_office_file(content).is_encrypted())
    except ImportProblem:
        raise
    except Exception:
        # 오래된 비암호화 XLS는 기존 xlrd 파서가 판단하도록 넘깁니다.
        return False

def unlock_excel(content:bytes,password:str|None=None)->bytes:
    """복호화 결과는 메모리 바이트로만 반환합니다. 비밀번호를 기록하지 않습니다."""
    if not excel_is_encrypted(content):
        return content
    if password is None or password=='':
        raise PasswordRequired('암호가 설정된 Excel입니다. 파일 비밀번호를 입력해 주세요.')
    if not isinstance(password,str):
        raise ImportProblem('비밀번호는 앞자리 0을 포함한 문자열로 입력해 주세요.')
    from msoffcrypto import exceptions
    from msoffcrypto.format.ooxml import OOXMLFile
    try:
        office=_office_file(content)
        if isinstance(office,OOXMLFile):
            office.load_key(password=password,verify_password=True)
        else:
            office.load_key(password=password)
    except exceptions.InvalidKeyError:
        raise WrongPassword('비밀번호가 맞지 않습니다. 앞자리 0과 대소문자까지 확인한 뒤 다시 입력해 주세요.') from None
    except Exception:
        raise ImportProblem('이 파일의 암호화 방식을 처리할 수 없습니다. Excel에서 열어 일반 .xlsx로 저장해 주세요.') from None
    try:
        with BytesIO() as plain:
            if isinstance(office,OOXMLFile):
                office.decrypt(plain,verify_integrity=True)
            else:
                office.decrypt(plain)
            result=plain.getvalue()
        if not result or len(result)>MAX_FILE_BYTES:
            raise ImportProblem('복호화한 파일이 비어 있거나 20 MB를 초과합니다.')
        return result
    except ImportProblem:
        raise
    except Exception:
        raise ImportProblem('비밀번호 확인 후 파일을 읽지 못했습니다. 파일 손상이나 지원되지 않는 암호화 방식일 수 있습니다.') from None

@dataclass
class RawTable:
    frame: pd.DataFrame
    header_row: int
    sheets: list[str]
    coverage: tuple[str,str] | None
    control_total: int | None

@dataclass
class ImportResult:
    frame: pd.DataFrame
    report: dict

def norm(value) -> str:
    return re.sub(r'[\s_()·∙\-]', '', unicodedata.normalize('NFKC',str(value))).lower()

def money(value):
    if pd.isna(value) or str(value).strip() in ('', '-', '--', 'nan', 'None'):
        return None
    if isinstance(value, bool):
        return None
    s=str(value).strip().replace(',','').replace('원','').replace('₩','').replace('￦','')
    if s.startswith('(') and s.endswith(')'):
        s='-'+s[1:-1]
    if not re.fullmatch(r'[+-]?\d+(?:\.0+)?',s):
        return None
    n=int(float(s))
    return n if abs(n) <= 10**12 else None

def day(value):
    if pd.isna(value) or str(value).strip() in ('','-','nan','None'):
        return pd.NaT
    try:
        if isinstance(value, (int,float)):
            n=int(value)
            if 20000101 <= n <= 21001231:
                return pd.to_datetime(str(n),format='%Y%m%d',errors='coerce')
            if 30000 <= value <= 80000:
                return (pd.Timestamp('1899-12-30')+pd.Timedelta(days=float(value))).normalize()
            return pd.NaT
        text=str(value).strip()
        if re.fullmatch(r'\d{8}',text):
            return pd.to_datetime(text,format='%Y%m%d',errors='coerce')
        parsed=pd.to_datetime(text,errors='coerce')
        if pd.isna(parsed) or not 2000 <= parsed.year <= 2100:
            return pd.NaT
        return parsed.tz_localize(None).normalize() if parsed.tzinfo else parsed.normalize()
    except (ValueError,TypeError,OverflowError):
        return pd.NaT

def guess_mapping(columns) -> dict:
    lookup={norm(c):c for c in columns}
    return {field:next((lookup[norm(a)] for a in aliases if norm(a) in lookup),None)
            for field,aliases in ALIASES.items()}

def read_source(content: bytes, filename: str, sheet=None, header_row=None, password=None) -> RawTable:
    if len(content)>MAX_FILE_BYTES:
        raise ImportProblem('파일당 20 MB 이하로 업로드해 주세요.')
    ext=filename.rsplit('.',1)[-1].lower()
    try:
        if ext=='csv':
            raw=None
            for encoding in ['utf-8-sig','cp949','utf-16']:
                try:
                    decoded=content.decode(encoding)
                    raw=pd.read_csv(StringIO(decoded),header=None,sep=None,engine='python',dtype=object)
                    break
                except (UnicodeError,pd.errors.ParserError,csv_error):
                    continue
            if raw is None:
                raise ImportProblem('CSV를 읽지 못했습니다. UTF-8 CSV로 저장해 주세요.')
            sheets=[]
        elif ext in ('xlsx','xls'):
            content=unlock_excel(content,password)
            book=pd.ExcelFile(BytesIO(content),engine='openpyxl' if content[:2]==b'PK' else 'xlrd')
            sheets=book.sheet_names
            raw=pd.read_excel(book,sheet_name=sheet or sheets[0],header=None,dtype=object)
        else:
            raise ImportProblem('xlsx, xls, csv 파일을 선택해 주세요.')
    except ImportProblem:
        raise
    except Exception:
        raise ImportProblem('파일을 읽을 수 없습니다. 지원되지 않는 형식이거나 손상된 파일일 수 있습니다. Excel에서 .xlsx로 다시 저장해 주세요.') from None
    if len(raw)>50000 or raw.shape[1]>150:
        raise ImportProblem('현재 버전은 파일당 50,000행, 150열까지 지원합니다.')
    if raw.empty:
        raise ImportProblem('파일에 데이터가 없습니다.')
    if header_row is None:
        candidates=[]
        for i,row in raw.head(100).iterrows():
            m=guess_mapping(row.dropna().astype(str).tolist())
            score=5*bool(m['date'])+5*bool(m['amount'])+bool(m['merchant'])+bool(m['refund'])
            candidates.append((score,int(i)))
        score,header_row=max(candidates,key=lambda x:(x[0],-x[1]))
        if score<10:
            raise ImportProblem('표의 제목 행을 찾지 못했습니다. 아래에서 제목 행 번호를 지정해 주세요.')
    if not 0 <= header_row < len(raw):
        raise ImportProblem('제목 행 번호가 파일 범위를 벗어났습니다.')
    columns=[]
    seen={}
    for i,v in enumerate(raw.iloc[header_row]):
        c=str(v).strip() if not pd.isna(v) else f'빈열{i+1}'
        seen[c]=seen.get(c,0)+1
        columns.append(c if seen[c]==1 else f'{c}_{seen[c]}')
    frame=raw.iloc[header_row+1:].copy().reset_index(drop=True)
    frame.columns=columns
    frame=frame.dropna(how='all').reset_index(drop=True)
    coverage=None
    control=None
    # 조회기간/공식 합계는 본문 거래와 분리해 검산에만 사용합니다.
    for i,row in raw.iloc[:header_row].iterrows():
        for value in row.dropna():
            match=re.search(r'(20\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2})\s*[~～]\s*(20\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2})',str(value))
            if match:
                a,b=day(match[1]),day(match[2])
                if not pd.isna(a) and not pd.isna(b):
                    coverage=(a.date().isoformat(),b.date().isoformat())
            if norm(value) in ['금액합계원','금액합계'] and i+1<header_row:
                j=next((j for j,v in enumerate(row) if str(v)==str(value)),None)
                if j is not None: control=money(raw.iloc[i+1,j])
    return RawTable(frame,int(header_row),sheets,coverage,control)

# csv.Error를 넓은 예외 메시지에 노출하지 않습니다.
import csv
csv_error=csv.Error

def classify(merchant, industry=''):
    label='' if pd.isna(merchant) else str(merchant).strip()
    if label in SAFE_DETAILS:
        return SAFE_DETAILS[label],label
    if label in CATEGORIES:
        return label,label
    text=unicodedata.normalize('NFKC',label+' '+str(industry)).lower()
    rules=[
        ('편의점',['편의점','세븐일레븐','gs25','씨유','cu ']),
        ('카페·간식',['커피','카페','스타벅스','투썸','빽다방','메가커피','자동판매기','베이커리']),
        ('교통',['택시','교통','철도','버스','지하철','기차','주유']),
        ('교육',['교육','학원','독서실','시험','문구','인쇄','도서','서점']),
        ('의료·건강',['병원','의원','약국','치과','의료']),
        ('자기관리',['미용','스포츠센터','헬스','운동']),
        ('문화·여가',['노래방','pc방','볼링','영화','공연','놀이','주점','호프','소주','게임']),
        ('장보기',['마트','슈퍼마켓','할인점']),
        ('식비',['음식','한식','중식','일식','양식','식당','패스트푸드','식품','배달']),
        ('주거·공과금',['관리비','전기요금','도시가스','월세']),
        ('통신·구독',['통신','넷플릭스','유튜브','구독','spotify']),
        ('쇼핑',['쇼핑','백화점','쿠팡','의류']),
    ]
    detail_rules = {
        '교통': [('교통·택시', ('택시',)), ('교통·대중교통', ('버스', '지하철', '철도', '기차'))],
        '카페·간식': [('자동판매기', ('자동판매기',)), ('카페·음료', ('커피', '카페', '스타벅스', '투썸', '빽다방'))],
        '장보기': [('장보기·마트', ('마트', '슈퍼마켓', '할인점'))],
        '식비': [('식비·외식', ('식당', '한식', '중식', '일식', '양식'))],
        '자기관리': [('미용', ('미용',)), ('운동', ('스포츠센터', '헬스', '운동'))],
    }
    for cat,words in rules:
        if any(w in text for w in words):
            for detail, terms in detail_rules.get(cat, ()):
                if any(term in text for term in terms):
                    return cat, detail
            return cat, cat
    return '미분류','미분류'

def clean_table(raw:RawTable, mapping=None, source_index=0) -> ImportResult:
    mapping=mapping or guess_mapping(raw.frame.columns)
    if not mapping.get('date') or not mapping.get('amount'):
        raise ImportProblem('날짜 열과 금액 열을 선택해 주세요.')
    rows=[]; errors=[]; installment_count=0
    for i,row in raw.frame.iterrows():
        def get(key):
            col=mapping.get(key)
            return row[col] if col in row.index else None
        d=day(get('date')); amount=money(get('amount'))
        if pd.isna(d) or amount is None:
            errors.append({'행':int(i)+raw.header_row+2,'사유':'날짜 또는 금액 확인 필요'})
            continue
        r=money(get('refund')); rd=day(get('refund_date'))
        flag=str(get('cancel')).strip().lower() in ['y','yes','취소','부분취소','전액취소','true']
        review=[]
        included=True
        kind_text=str(get('kind') or '')
        merchant_text=str(get('merchant') or '')
        kind='지출'
        gross=max(amount,0); refund=0
        if '입금' in kind_text or '수입' in kind_text:
            kind='입금';gross=0;included=False
        elif any(t in kind_text+merchant_text for t in ['이체','카드대금','카드결제대금']):
            kind='이체·대금';included=False;review.append('소비 여부 확인')
        elif amount<0:
            gross=0;refund=abs(amount);rd=d;kind='환불'
        elif r is not None and r!=0:
            refund=abs(r)
            if refund>gross:
                included=False;review.append('취소금액이 결제금액보다 큼')
            if pd.isna(rd):
                included=False;review.append('취소일 누락: 확인 후 다시 업로드')
            elif rd<d:
                included=False;review.append('취소일이 이용일보다 빠름')
        elif flag:
            included=False;review.append('취소금액 확인 필요')
        if str(get('method')).strip()=='할부': installment_count+=1
        cat,detail=classify(get('merchant'),get('industry'))
        if cat=='미분류':review.append('카테고리 확인')
        rows.append(dict(id=f's{source_index}-r{i+1}',date=d,category=cat,detail=detail,gross=gross,
                         refund=refund,refund_date=rd,kind=kind,included=included,fixed=False,
                         duplicate_candidate=False,review=' / '.join(review)))
    if not rows: raise ImportProblem('분석 가능한 거래가 없습니다. 열 연결과 제목 행을 확인해 주세요.')
    frame=pd.DataFrame(rows,columns=CANONICAL)
    # 범주화된 가맹점은 원래 가맹점이 다를 수 있어 후보로만 표시합니다.
    frame['duplicate_candidate']=frame.duplicated(['date','gross','refund','category','detail'],keep=False)
    gross=int(frame.gross.sum());refund=int(frame.refund.sum())
    used={v for v in mapping.values() if v is not None}
    report=dict(valid_rows=len(frame),invalid_rows=len(errors),errors=errors[:100],
                header_row=raw.header_row+1,coverage=raw.coverage,control_total=raw.control_total,
                gross=gross,refund=refund,net=gross-refund,
                control_matches=(gross-refund==raw.control_total) if raw.control_total is not None else None,
                dropped_column_count=len([c for c in raw.frame.columns if c not in used]),
                original_columns=len(raw.frame.columns),installment_count=installment_count,
                duplicate_candidates=int(frame.duplicate_candidate.sum()),
                unclassified=int(frame.category.eq('미분류').sum()))
    return ImportResult(frame,report)

def read_clean_csv(content:bytes) -> pd.DataFrame:
    try:
        frame=pd.read_csv(BytesIO(content))
        if not set(CANONICAL)<=set(frame.columns): raise ValueError()
        frame=frame[CANONICAL].copy()
        frame['date']=pd.to_datetime(frame.date,errors='coerce').dt.normalize()
        frame['refund_date']=pd.to_datetime(frame.refund_date,errors='coerce').dt.normalize()
        for c in ['gross','refund']:
            frame[c]=pd.to_numeric(frame[c],errors='raise')
            if (frame[c]<0).any() or (frame[c]>10**12).any() or (frame[c]%1!=0).any(): raise ValueError()
            frame[c]=frame[c].astype('int64')
        for c in ['included','fixed','duplicate_candidate']:
            if not frame[c].astype(str).str.lower().isin(['true','false']).all():raise ValueError()
            frame[c]=frame[c].astype(str).str.lower().eq('true')
        if frame.date.isna().any() or (frame.refund.gt(0)&frame.refund_date.isna()).any():raise ValueError()
        if not frame.category.isin(CATEGORIES).all():raise ValueError()
        # 알려지지 않은 자유문은 가져오지 않고 허용된 범주만 유지합니다.
        frame['detail']=frame.apply(lambda r:r.detail if r.detail in SAFE_DETAILS or r.detail in CATEGORIES else r.category,axis=1)
        safe_notes={'소비 여부 확인','취소금액이 결제금액보다 큼','취소일 누락: 확인 후 다시 업로드',
                    '취소일이 이용일보다 빠름','취소금액 확인 필요','카테고리 확인'}
        frame['review']=frame.review.fillna('').map(lambda s:' / '.join(x for x in str(s).split(' / ') if x in safe_notes))
        frame['kind']=frame.kind.where(frame.kind.isin(['지출','환불','입금','이체·대금']),'지출')
        frame['id']=[f's0-r{i+1}' for i in range(len(frame))]
        return frame
    except Exception:
        raise ImportProblem('정제 CSV 형식이 올바르지 않습니다.') from None

def export_clean(frame:pd.DataFrame)->bytes:
    safe=frame[CANONICAL].copy()
    for c in ['date','refund_date']:
        safe[c]=pd.to_datetime(safe[c]).dt.strftime('%Y-%m-%d').fillna('')
    return safe.to_csv(index=False).encode('utf-8-sig')
