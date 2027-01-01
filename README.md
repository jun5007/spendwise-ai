**한국어 / Original** · [English overview](README_EN.md)

# SpendWise AI

은행 거래 파일을 읽어 소비를 분석하고, 앞으로의 지출 선택을 비교해 보는 로컬 웹 앱입니다. 다섯 명이 각자 만든 기능을 하나의 Streamlit 앱으로 합친 수업 팀 프로젝트입니다. (2026.10~12, v0.6.0a4)

처음 켜면 가상 거래로 바로 체험할 수 있어 실제 금융자료가 필요하지 않습니다.

## 화면 구성

| 메뉴 | 하는 일 |
|---|---|
| 1. 데이터 불러오기 및 설정 | 은행 파일 읽기, 암호화 Excel 열기, 열 연결, 품질 점검 |
| 2. 소비 분석 및 예산 관리 | 기간·카테고리별 소비, 예산 소진율, 반복지출 |
| 3. 물가와 소비 변화 | 지출 변화를 물가·횟수·건당 금액으로 나눠 설명 |
| 4. 머니 멀티버스 | 세 가지 선택(A/B/C)에 따른 예상 잔액 비교 |
| 5. 소비 선택 게임 | 도트 마을에서 소비를 선택하고 결과 돌아보기 |
| 6. 일정 및 예산 플래너 | 일정별 비용 추정, 달력, 저장과 복원 |
| 7. AI 코칭 및 종합 보고서 | 규칙 기반 코칭(기본), GPT·로컬 LLM(선택), 보고서 |

| 소비 분석 | 소비 선택 게임 |
|---|---|
| ![카테고리별 소비 분석 화면](docs/images/analysis.png) | ![도트 마을 소비 선택 게임 화면](docs/images/game.png) |

화면의 거래와 금액은 모두 가상 데이터입니다.

## 구조

```mermaid
flowchart LR
  A["은행 파일<br/>또는 가상 거래"] --> B["열 연결과 정규화"]
  B --> C["공통 거래 데이터"]
  C --> D["소비 분석"]
  C --> E["물가 비교"]
  C --> F["선택 비교"]
  C --> H["AI 코칭과 보고서"]
  I["일정 플래너"] --> F
  G["소비 선택 게임"] --> H
```

- `app.py`: 앱 시작점
- `src/spendwise/`: 파일 읽기, 분류, 분석, 화면
- `src/spendwise/terra_engine/`, `terra_town_assets/`: 게임 계산과 도트 화면
- `tests/`: 자동 테스트

## 팀과 역할

| 팀원 | 원래 만든 것 | 통합본에서 쓰인 곳 |
|---|---|---|
| 이석준 | SpendWise: 은행 파일 읽기, 소비 분류, 선택 비교, 물가 분석, 개인정보 보호 | 앱의 공통 기반. 다섯 프로젝트 통합, 오류 수정, 설치와 테스트 담당 |
| 손채영 | M-CHECK: 물가·횟수·건당 금액 분해 | 메뉴 3 |
| 김민찬 | 소비노트: 게임 엔진, 도트 마을, 저장과 회고 | 메뉴 5 |
| 채태훈 | 소비내역분석: 소비 현황, 예산 소진율, 반복지출 전망 | 메뉴 2. 공통 데이터에 맞춰 다시 구현 |
| 김재현 | 일정 기반 예산 플래너: 일정 관리, 비용 추정, 달력 | 메뉴 6. 공통 데이터에 맞춰 다시 구현 |

Python 버전별 검증 환경과 호환성 검사 도구를 만들 때 Codex를 사용했습니다. 공개용 문서 정리에는 Claude를 사용했습니다.

## 사용 기술

Python, pandas, NumPy, scikit-learn(Isolation Forest), Plotly, Streamlit, openpyxl·xlrd·msoffcrypto-tool, JavaScript Canvas. OpenAI API와 Ollama는 선택 기능입니다.

## 데이터

- `data/samples/`의 은행 파일 3개는 모두 프로그램으로 만든 가상 거래입니다.
- 물가 비교의 기본값은 국가데이터처 「2026년 10월 소비자물가동향」입니다.
- 업로드한 파일과 비밀번호는 디스크에 저장하지 않고 메모리에서만 처리합니다.
- GPT 기능은 전송할 집계를 먼저 보여 주고, 사용자가 동의한 뒤 버튼을 눌렀을 때만 호출합니다. 거래 내용과 계좌 정보는 보내지 않습니다.

## 실행

Windows에 Python 3.11~3.15 중 하나를 설치한 뒤 실행합니다.

```powershell
.\install.bat
.\run.bat
```

자세한 방법은 [INSTALL.md](INSTALL.md), GPT 설정은 [OPENAI_API_SETUP.md](docs/OPENAI_API_SETUP.md)에 있습니다.

## 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

2026년 12월 6일 Windows에서 같은 테스트를 Python 3.11부터 3.15까지 다섯 버전으로 실행했고, 버전마다 189개 통과, 4개 건너뜀이었습니다. Edge 브라우저 테스트 4개는 앱을 먼저 켠 뒤 따로 실행합니다. 2026년 12월 27일에 현재 메뉴 이름에 맞춰 고쳤고 모두 통과했습니다.

```powershell
$env:SPENDWISE_RUN_BROWSER_TESTS = "1"
$env:SPENDWISE_BASE_URL = "http://127.0.0.1:8501"   # 앱 주소
.\.venv\Scripts\python.exe -m pytest -q tests/test_browser_e2e.py tests/test_browser_integrated_hub.py
```

GitHub Actions에서는 Linux Chromium으로 같은 네 가지 브라우저 테스트를 별도 실행합니다. 가상 데이터와 합성 키로만 검증하며 외부 서비스의 응답 정확도나 실제 모바일 기기 테스트를 뜻하지 않습니다.

자세한 기록은 [테스트 결과](docs/TEST_RESULTS_V060A4.md)에 있습니다.

## 한계

- 실제 은행이 발급한 파일의 여러 변형은 확인하지 못했습니다. 카카오뱅크·토스뱅크 형식도 가상 파일로만 검증했습니다.
- OpenAI와 한국은행 ECOS는 모의 응답으로만 테스트했습니다. 실제 호출은 확인하지 않았습니다.
- 로컬 LLM(Qwen3-4B)의 답변 품질은 평가하지 않았습니다.
- 선택 비교는 입력한 가정에 따른 계산이며 미래 예측이나 금융 조언이 아닙니다.

## 설계 문서

[분류 기준](docs/DATA_QUALITY_AND_CLASSIFICATION.md) · [여러 은행 지원](docs/MULTI_BANK_SUPPORT.md) · [물가 분석](docs/PRICE_INSIGHT_DESIGN.md) · [선택 비교](docs/DECISION_LAB_DESIGN.md) · [결과 민감도](docs/DECISION_RELIABILITY_MAP_DESIGN.md)

## 이용 조건

팀원들의 동의를 받아 공개했습니다. 프로젝트 전체에 적용되는 오픈소스 라이선스는 없으므로 코드를 다시 쓰려면 먼저 문의해 주세요. M-CHECK 계산식은 MIT 라이선스이며, 사용한 라이브러리와 출처는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 정리했습니다.
