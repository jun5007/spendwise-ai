# SpendWise AI v0.6.0a4 설치 안내

## 요구 환경

- Windows 10/11 64-bit
- CPython 3.11, 3.12, 3.13, 3.14 또는 3.15
- Microsoft Edge 권장

ZIP 내부에서 배치를 실행하지 말고 완전히 압축 해제한 `SpendWise_AI` 폴더에서 실행합니다.

```powershell
.\install.bat
.\run.bat
```

`install.bat`은 지원 Python을 찾아 프로젝트 내부 `.venv`를 만들고 의존성 설치와 `pip check`를 수행합니다. 기존 Python·Conda 환경을 삭제하거나 변경하지 않습니다. 기존 `.venv`의 Python이 다르면 자동 삭제하지 않고 안내 후 중단합니다.

여러 Python 중 하나를 명시할 때만 현재 터미널에 실행 파일 경로를 지정할 수 있습니다.

```powershell
$env:SPENDWISE_PYTHON='C:\Python313\python.exe'
.\install.bat
```

## 합성 데이터 시연

1. `가상 데이터로 시작`을 누릅니다.
2. 메뉴 2~4에서 분석·M-CHECK·Decision Lab을 확인합니다.
3. 메뉴 5에서 Terra 게임과 규칙 기반 회고를 확인합니다.
4. 메뉴 6에서 일정을 등록하고 JSON 저장·복원을 확인합니다.
5. 메뉴 7에서 규칙 기반 코칭과 비식별 Markdown을 확인합니다.

## OpenAI 선택 설정

API 키 없이도 모든 규칙 기반 기능을 사용할 수 있습니다. GPT를 선택할 경우 다음 중 하나를 사용합니다.

- 메뉴 7의 `OpenAI API 연결 설정`에서 직접 입력: 현재 Streamlit 세션에서만 유지
- Windows 사용자 환경변수 `OPENAI_API_KEY`: 앱 시작 시 자동 인식

직접 입력 키가 우선이며 `API 키 연결 해제`를 누르면 환경변수로 복귀합니다. 입력만으로 연결 성공이 아니며, 사용자가 누르는 연결 테스트는 최소 토큰의 실제 API 요청이라 비용이 생길 수 있습니다. 이번 배포 검증에서는 누르지 않았습니다. 자세한 내용은 `docs/OPENAI_API_SETUP.md`를 확인하세요.

## 개발자 검증과 종료

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

실행 터미널에서 `Ctrl+C`를 누르면 서버가 종료됩니다. 실제 금융자료, Excel 비밀번호, API 키, 개인 일정 JSON은 프로젝트나 GitHub에 넣지 마세요.
