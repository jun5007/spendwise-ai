# Third-Party Open Source Notices

확인일: 2026-12-06  
확인 방법: 배포 검증 환경의 Python package metadata와 각 공식 프로젝트 저장소

이 ZIP은 아래 라이브러리의 소스·wheel·바이너리를 직접 포함하지 않습니다. `설치.bat`이 PyPI에서 패키지를 별도 설치하며, 설치된 각 distribution 안의 라이선스 파일과 고지가 적용됩니다. 이 문서는 사용 목적과 재배포 주의사항을 요약하며 라이선스 전문을 대체하지 않습니다.

| 패키지 | 검증 버전 | 라이선스 | 사용 목적 | 공식 출처 | 고지·재배포 요약 |
|---|---:|---|---|---|---|
| pandas | 3.1.1 | BSD-3-Clause | 거래 표 정규화·필터·집계 | https://github.com/pandas-dev/pandas | 소스/바이너리 재배포 시 저작권·조건·면책 고지 유지 |
| NumPy | 2.4.6 | BSD-3-Clause 중심, 배포물 구성요소에 0BSD·MIT·Zlib·CC0 포함 | 이상 후보 특징의 수치 배열 | https://github.com/numpy/numpy | 설치 distribution의 `LICENSE.txt`와 bundled component 고지 확인 |
| openpyxl | 3.1.5 | MIT | `.xlsx` 읽기·합성 샘플 생성 | https://foss.heptapod.net/openpyxl/openpyxl | 저작권 및 허가 고지 유지 |
| xlrd | 2.0.2 | BSD-3-Clause | 구형 BIFF `.xls` 읽기 | https://xlrd.readthedocs.io/ | 저작권·조건·면책 고지 유지. 암호화 XLS는 지원하지 않음 |
| msoffcrypto-tool | 5.4.2 | MIT | 암호화 Office 파일의 메모리 복호화 | https://github.com/nolze/msoffcrypto-tool | 저작권 및 허가 고지 유지 |
| scikit-learn | 1.9.1 | BSD-3-Clause | Isolation Forest 이상 소비 후보 | https://github.com/scikit-learn/scikit-learn | 저작권·조건·면책 고지 유지 |
| Plotly.py | 6.9.0 | MIT | 대화형 소비·시나리오 차트 | https://github.com/plotly/plotly.py | 저작권 및 허가 고지 유지 |
| Streamlit | 1.67.0 | Apache-2.0 | 로컬 웹 UI·세션·다운로드 | https://github.com/streamlit/streamlit | 라이선스 사본·저작권·변경 고지 및 NOTICE가 제공되면 유지 |
| pytest | 9.2.0 | MIT | 자동 회귀·AppTest | https://github.com/pytest-dev/pytest | 저작권 및 허가 고지 유지 |
| Requests | 2.34.2 | Apache-2.0 | 사용자가 명시적으로 실행한 OpenAI Responses API HTTPS 요청 | https://github.com/psf/requests | 라이선스·저작권·NOTICE 고지 유지 |
| Playwright for Python | 1.65.2 | Apache-2.0 | 선택적 실제 Edge 자동화 | https://github.com/microsoft/playwright-python | 개발 의존성. 재배포 시 Apache-2.0 고지 요구 확인 |

## 간접 의존성

pip는 위 패키지의 간접 의존성을 함께 설치합니다. 이 ZIP에는 해당 패키지 자체가 포함되지 않으며, 실제 설치 환경의 `pip licenses` 또는 각 distribution metadata에서 전체 간접 의존성 고지를 추가 확인할 수 있습니다. 완전한 오프라인 번들을 제작한다면 wheel별 라이선스 파일을 별도로 수집해야 합니다.

## 선택적 구성요소

- Ollama와 Qwen3-4B는 이 ZIP에 포함되지 않고 자동 설치되지 않습니다.
- Qwen 모델 가중치와 Ollama 실행기의 라이선스는 서로 별개입니다.
- 외부 OpenAI API는 기본 비활성 선택 기능이며 키·모델·집계 미리보기·명시적 동의가 모두 있을 때만 호출합니다. ZIP에는 키가 없고 이번 검증에서 실제 호출하지 않았습니다.

## 프로젝트 자체 라이선스

팀원들의 동의를 받아 소스를 공개하지만, 프로젝트 전체에 적용할 오픈소스 라이선스는 정하지 않았습니다. 그래서 전체용 `LICENSE` 파일이 없습니다. 코드나 자산을 다시 쓰거나 배포하려면 먼저 팀의 허락을 받아야 합니다. M-CHECK에서 가져온 계산식은 아래에 적은 MIT 라이선스를 따릅니다.

## 팀 프로젝트 통합 소스 (v0.6.0a1)

- **손채영 · M-CHECK:** MIT 라이선스의 `core/decompose.py` 계산식을 `src/spendwise/mcheck_decompose.py`로 가져와 공통 카테고리 `주거/통신` 별칭을 추가했다. 원본 `LICENSE` 전문은 `third_party/M_CHECK_LICENSE.txt`에 동봉한다. 저작권 표기는 원본 내용 그대로 유지한다.
- **김민찬 · 소비노트:** 게임 엔진과 장면 모듈을 `src/spendwise/terra_engine/`에 보존하고, 원본 자체 작성 Canvas/CSS/JavaScript 도트 UI를 `terra_town_assets/`로 연결했다. 원본 고지는 외부 이미지·폰트·CDN이 없고 그래픽 코드를 프로젝트에서 작성했다고 설명한다. 공개 열람과 별개로 재사용·재배포에는 작성자의 허락이 필요하다.
- **김재현 · 일정 플래너:** v0.4.0a1의 자체 구현 비용·예산 배분을 유지하고, 일정명 로컬 의도 분류·명시 비용 인식·매주 반복 등록을 추가했다. 일정명 분류 도구는 위 소비노트 원본 일부를 사용한다. 원본 독립 플래너 전체 소스나 API 키는 번들하지 않는다.
- **채태훈 · 소비내역분석:** 예산 소진율·일일 가이드와 원본 막대/도넛/일별 추이를 현재 공통 데이터에 재구현했다. 원본 단순 월말 외삽은 경고가 있는 선택 비교로, 보수적 전망은 별도로 유지한다.
- **이석준 · SpendWise:** 은행 파일 파서·보수적 분류·Decision Lab·Price Insight·코치·개인정보 보호를 공통 기반으로 제공한다.

원본 금융자료와 API 키는 포함하지 않는다. 본 프로젝트 전체 소스가 MIT로 전환된 것은 아니다.

Price Insight의 국가데이터처 통계 출처와 한국은행 ECOS 이용 조건은 데이터 출처이며 Python 패키지 라이선스와 구분한다. ECOS가 수록한 타 기관 작성 통계는 해당 기관의 이용 조건도 확인해야 한다.

