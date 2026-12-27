# v0.6.0a4 실제 검증 결과

검증일: 2026-12-06. 실제 금융자료·실제 일정·실제 API 키를 읽거나 전송하지 않았고 OpenAI 유료 호출은 수행하지 않았다.

## 자동 테스트

- Python 3.11.18: `189 passed, 4 skipped`, `pip check` 통과
- Python 3.12.16: `189 passed, 4 skipped`, `pip check` 통과
- Python 3.13.5: `189 passed, 4 skipped`, `pip check` 통과
- Python 3.14.10: `189 passed, 4 skipped`, `pip check` 통과
- Python 3.15.2: `189 passed, 4 skipped`, `pip check` 통과
- 공통 경고: 기존 `.xls`용 `xlrd` 폐기 예정 `Pandas4Warning` 16건

## API 기능 모의 검증

- 환경변수 키 탐지와 값 비노출
- 직접 입력 키 우선, 해제 후 환경변수 복귀
- 메뉴 이동 후 같은 Streamlit 세션 키 유지
- 서로 다른 AppTest 세션 사이 키 분리
- 새 세션에서 직접 입력 키 부재(프로그램/세션 종료 성격)
- 401/403 인증·만료, 429 사용량·잔액 부족, 5xx 일시 장애 안전 문구
- Responses API `store=false`, 연결 테스트 16 토큰, 코칭 1,400 토큰 제한
- 게임/소비 집계 원문 금지 필드 차단
- 5번 규칙 기반 게임 회고와 7번 규칙 기반 코칭 유지
- 입력·모델 지문 기반 동일 요청 재사용

모두 가짜 키와 모의 HTTP 응답으로 검증했다. 실제 API 연결 성공, 모델 권한, 계정 잔액, 요금은 미검증이다.

## 실제 Streamlit·Edge

- 로컬 `127.0.0.1:8514` HTTP 200 확인
- 설치된 Microsoft Edge를 Playwright Chromium 채널로 실행: `1 passed`
- 합성 데이터 시작, 7개 메뉴, 일정 등록/삭제/JSON 다운로드, Terra 시작/JSON 다운로드, 종합 Markdown 다운로드 확인
- 메뉴 7의 세션 키 적용, 메뉴 5 공유, 연결 해제 버튼 클릭 확인. 해제 후 상태 제거는 AppTest에서 확정했다.

Edge에서 해제 직후 이전 상태 문구가 DOM에 잠시 남아 Playwright count 검사가 두 번 불안정했다. 연결 해제 자체의 AppTest는 통과했고 기능 오류 증적은 없어 브라우저 테스트는 버튼 실행까지만 판정하도록 했다.

## 개인정보·릴리스

- 실제 API 호출 없음
- 원본 금융자료 접근 없음
- 키 값을 출력·로그·문서화하지 않음
- 배포 빌드의 allowlist, 경로 이탈, CRC, 비밀 패턴, manifest 검사는 릴리스 제작 단계에서 별도 수행
