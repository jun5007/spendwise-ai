from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest


BASE_URL = os.environ.get("SPENDWISE_BASE_URL", "http://127.0.0.1:8502")


pytestmark = pytest.mark.skipif(
    os.environ.get("SPENDWISE_RUN_BROWSER_TESTS") != "1",
    reason="실제 브라우저 테스트는 실행 중인 로컬 서버에서 명시적으로 수행합니다.",
)


def find_edge() -> Path:
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    return next((path for path in candidates if path.is_file()), Path("msedge.exe"))


def wait_for_server(timeout_seconds: float = 15.0) -> None:
    health_url = f"{BASE_URL.rstrip('/')}/_stcore/health"
    deadline = time.monotonic() + timeout_seconds
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urlopen(health_url, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, URLError) as exc:
            last_error = exc
        time.sleep(0.25)
    raise AssertionError(f"로컬 Streamlit 서버 준비 실패: {health_url} ({last_error})")


@contextmanager
def managed_edge(diagnostic_name: str):
    from playwright.sync_api import sync_playwright

    wait_for_server()
    use_chromium = os.environ.get("SPENDWISE_BROWSER") == "chromium"
    edge = None if use_chromium else find_edge()
    if edge is not None:
        assert edge.exists(), f"Microsoft Edge 실행 파일을 찾지 못했습니다: {edge}"
    diagnostic_dir = Path(__file__).resolve().parents[1] / "results" / "stage-014"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**({"executable_path": str(edge)} if edge is not None else {}), headless=True, timeout=30_000)
        try:
            yield browser
        except BaseException:
            diagnostic_dir.mkdir(parents=True, exist_ok=True)
            details = []
            for context_index, context in enumerate(browser.contexts):
                for page_index, page in enumerate(context.pages):
                    if page.is_closed():
                        continue
                    details.append(f"context={context_index} page={page_index} url={page.url}")
                    try:
                        page.screenshot(
                            path=str(diagnostic_dir / f"{diagnostic_name}-{context_index}-{page_index}.png"),
                            full_page=True,
                            timeout=5_000,
                        )
                    except Exception as exc:
                        details.append(f"screenshot_error={exc}")
            (diagnostic_dir / f"{diagnostic_name}.txt").write_text("\n".join(details) + "\n", encoding="utf-8")
            raise
        finally:
            try:
                remaining_contexts = list(browser.contexts)
            except Exception:
                remaining_contexts = []
            for context in remaining_contexts:
                try:
                    context.close()
                except Exception:
                    pass
            try:
                browser.close()
            except Exception:
                pass


def test_real_browser_synthetic_user_flow():
    from playwright.sync_api import expect

    root = Path(__file__).resolve().parents[1]
    result_dir = root / "results" / "stage-007"
    result_dir.mkdir(parents=True, exist_ok=True)
    stage008_dir = root / "results" / "stage-008"
    stage008_dir.mkdir(parents=True, exist_ok=True)
    stage009_dir = root / "results" / "stage-009"
    stage009_dir.mkdir(parents=True, exist_ok=True)
    stage012_dir = root / "results" / "stage-012"
    stage012_dir.mkdir(parents=True, exist_ok=True)
    stage016_dir = root / "results" / "stage-016"
    stage016_dir.mkdir(parents=True, exist_ok=True)
    home_screenshot = result_dir / "after-home-desktop.png"
    feature_screenshot = result_dir / "after-multiverse-desktop.png"
    mobile_screenshot = result_dir / "after-home-mobile.png"
    with managed_edge("synthetic-user-flow") as browser:
        context = browser.new_context(viewport={"width": 1365, "height": 900}, locale="ko-KR")
        context.set_default_timeout(20_000)
        context.set_default_navigation_timeout(30_000)
        page = context.new_page()
        page.goto(BASE_URL, wait_until="networkidle")

        expect(page.get_by_test_id("stMainBlockContainer").get_by_role("heading", name="SpendWise AI")).to_be_visible(timeout=20_000)
        expect(page.get_by_text("내 소비를 이해하고, 다음 선택을 비교하세요")).to_be_visible()
        expect(page.get_by_text("가상 데이터로 체험하기")).to_be_visible()
        expect(page.get_by_text("내 거래내역 분석하기")).to_be_visible()
        expect(page.get_by_text("파일과 비밀번호는 현재 세션 메모리에서만 처리하며 복호화 파일을 저장하지 않습니다.")).to_be_visible()
        expect(page.get_by_text("추천 사용 흐름 · 5단계", exact=True)).to_be_visible()
        page.screenshot(path=str(home_screenshot), full_page=True)

        page.get_by_role("button", name="가상 데이터로 시작").click()
        expect(page.get_by_text("정규화된 공통 스키마")).to_be_visible(timeout=20_000)
        expect(page.get_by_text("가상 데이터", exact=True)).to_be_visible()

        expect(page.get_by_text("현재 기능 · 전처리 결과 확인", exact=True)).to_be_visible()
        assert "__internal" not in page.locator("body").inner_text()

        page.get_by_text("2. 소비 분석 및 예산 관리", exact=True).click()
        expect(page.get_by_role("heading", name="SpendWise AI · 소비 분석 및 예산 관리")).to_be_visible()
        expect(page.get_by_text("관측 소비", exact=True).first).to_be_visible()
        expect(page.get_by_text("계산 범위와 품질 근거", exact=True)).to_be_visible()
        page.get_by_role("tab", name="카테고리별 소비 분석").click()
        expect(page.get_by_role("button", name="카테고리 CSV 다운로드")).to_be_visible()
        expect(page.locator(".js-plotly-plot").first).to_be_visible(timeout=20_000)
        page.get_by_role("tab", name="소비 가치 연구소").click()
        page.get_by_role("slider", name="소비 만족도").fill("5")
        page.get_by_role("button", name="가치 평가 기록").click()
        expect(page.get_by_text("현재 세션에 기록했습니다.")).to_be_visible()
        expect(page.get_by_text("1건", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="비식별 소비 분석 보고서")).to_be_visible()

        page.get_by_text("3. 물가와 소비 변화", exact=True).click()
        expect(page.get_by_role("heading", name="SpendWise AI · 물가와 소비 변화")).to_be_visible()
        expect(page.get_by_role("button", name="Price Insight 보고서")).to_be_visible(timeout=20_000)
        page.screenshot(path=str(stage012_dir / "price-insight-desktop.png"), full_page=True)
        with page.expect_download() as price_download_info:
            page.get_by_role("button", name="Price Insight 보고서").click()
        price_download = price_download_info.value
        assert price_download.suggested_filename == "spendwise-price-insight.md"
        price_report = Path(price_download.path()).read_text(encoding="utf-8")
        assert "price-insight-1.0" in price_report
        assert "합성 거래" not in price_report and "거래내용" not in price_report
        # A file-only download must leave the current view intact.
        expect(page.get_by_role("tab", name="소비자물가지수 및 물가 현황")).to_have_attribute("aria-selected", "true")
        details_tab = page.get_by_role("tab", name="카테고리별 상세 분석")
        details_tab.click()
        expect(details_tab).to_have_attribute("aria-selected", "true")
        page.get_by_role("button", name="이 카테고리로 Decision Lab 열기").click()
        expect(page.get_by_role("heading", name="SpendWise Decision Lab · 소비 선택 실험실")).to_be_visible()
        expect(page.get_by_text("동일 기준선에서 선택 조건 비교", exact=True)).to_be_visible()
        expect(page.get_by_text("A/B/C 지출과 잔액 비교", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="소비 실험 Markdown 보고서")).to_be_visible()
        assert page.locator(".js-plotly-plot").count() >= 1
        page.screenshot(path=str(stage008_dir / "decision-lab-desktop.png"), full_page=True)
        with page.expect_download() as decision_download_info:
            page.get_by_role("button", name="소비 실험 Markdown 보고서").click()
        decision_download = decision_download_info.value
        assert decision_download.suggested_filename == "spendwise-decision-lab.md"
        decision_report = Path(decision_download.path()).read_text(encoding="utf-8")
        assert "decision-lab-1.0" in decision_report
        assert "원본 거래명" in decision_report and "거래내용" not in decision_report
        page.get_by_role("button", name="81개 가정 조합 검증").click()
        expect(page.get_by_text("검증한 가정 범위에서는", exact=False)).to_be_visible(timeout=30_000)
        expect(page.get_by_text("Evidence Passport · 입력 근거와 한계", exact=True)).to_be_visible()
        page.screenshot(path=str(stage016_dir / "decision-reliability-map.png"), full_page=True)
        with page.expect_download() as evidence_download_info:
            page.get_by_role("button", name="Decision Evidence Passport 다운로드").click()
        evidence_download = evidence_download_info.value
        assert evidence_download.suggested_filename == "spendwise-decision-evidence-passport.md"
        evidence_report = Path(evidence_download.path()).read_text(encoding="utf-8")
        assert "decision-reliability-1.0" in evidence_report
        assert "거래내용" not in evidence_report and "원본행번호" not in evidence_report
        page.get_by_role("tab", name="기존 세계").click()
        expect(page.get_by_text("날짜별 예상 생활비 변화", exact=True)).to_be_visible()
        page.screenshot(path=str(feature_screenshot), full_page=True)
        page.get_by_role("tab", name="구매 비교").click()
        expect(page.get_by_text("32,000원", exact=True)).to_be_visible()

        page.get_by_text("7. AI 코칭 및 종합 보고서", exact=True).click()
        expect(page.get_by_role("heading", name="SpendWise AI · AI 코칭 및 종합 보고서")).to_be_visible()
        expect(page.get_by_text("로컬 규칙 기반 · 외부 전송 없음", exact=True)).to_be_visible(timeout=20_000)
        page.get_by_role("tab", name="종합 보고서").click()
        expect(page.get_by_role("button", name="종합 비식별 Markdown 보고서")).to_be_visible()

        page.get_by_text("5. 소비 선택 게임", exact=True).click()
        expect(page.get_by_role("heading", name="SpendWise AI · 소비 선택 게임")).to_be_visible()
        page.get_by_role("button", name="내 소비 패턴으로 한 달 살림 시작").click()
        expect(page.get_by_text("원본 Canvas 도트 마을", exact=False)).to_be_visible(timeout=20_000)
        expect(page.get_by_role("button", name="현재 게임 저장하기 · JSON")).to_be_visible()
        page.screenshot(path=str(stage009_dir / "terra-choice-game-desktop.png"), full_page=True)

        isolated_context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR")
        isolated_context.set_default_timeout(20_000)
        isolated_context.set_default_navigation_timeout(30_000)
        isolated_page = isolated_context.new_page()
        isolated_page.goto(BASE_URL, wait_until="networkidle")
        isolated_page.get_by_text("3. 물가와 소비 변화", exact=True).click()
        expect(isolated_page.get_by_text("1단계에서 가상 데이터 체험 또는 실제 파일 업로드를 먼저 진행해 주세요.")).to_be_visible()
        isolated_page.get_by_text("1. 데이터 불러오기 및 설정", exact=True).click()
        isolated_page.get_by_label("체험할 가상 은행").click()
        isolated_page.keyboard.press("ArrowDown")
        isolated_page.keyboard.press("Enter")
        isolated_page.get_by_role("button", name="가상 데이터로 시작").click()
        expect(isolated_page.get_by_text("정규화된 공통 스키마")).to_be_visible(timeout=20_000)
        expect(isolated_page.get_by_text("토스뱅크", exact=True).first).to_be_visible()

        mobile_context = browser.new_context(viewport={"width": 430, "height": 932}, locale="ko-KR")
        mobile_context.set_default_timeout(20_000)
        mobile_context.set_default_navigation_timeout(30_000)
        mobile_page = mobile_context.new_page()
        mobile_page.goto(BASE_URL, wait_until="networkidle")
        expect(mobile_page.get_by_text("내 소비를 이해하고, 다음 선택을 비교하세요")).to_be_visible()
        expect(mobile_page.get_by_text("가상 데이터로 체험하기")).to_be_visible()
        expect(mobile_page.get_by_role("button", name="가상 데이터로 시작")).to_be_visible()
        assert mobile_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        mobile_page.screenshot(path=str(mobile_screenshot), full_page=True)

        mobile_page.get_by_role("button", name="가상 데이터로 시작").click()
        expect(mobile_page.get_by_text("정규화된 공통 스키마")).to_be_visible(timeout=20_000)
        mobile_diagnosis_nav = mobile_page.get_by_text("3. 물가와 소비 변화", exact=True)
        if not mobile_diagnosis_nav.is_visible():
            mobile_page.get_by_test_id("stExpandSidebarButton").click()
        mobile_diagnosis_nav.click()
        expect(mobile_page.get_by_role("heading", name="SpendWise AI · 물가와 소비 변화")).to_be_visible(timeout=20_000)
        collapse_sidebar = mobile_page.get_by_test_id("stSidebarCollapseButton")
        if collapse_sidebar.is_visible():
            collapse_sidebar.click()
        else:
            # Some Streamlit mobile builds close the drawer with Escape and do
            # not expose the desktop collapse control.
            mobile_page.keyboard.press("Escape")
        expect(mobile_page.get_by_test_id("stSidebar")).not_to_be_visible(timeout=5_000)
        assert mobile_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        mobile_page.screenshot(path=str(stage012_dir / "price-insight-mobile.png"), full_page=True)
        mobile_page.get_by_role("tab", name="카테고리별 상세 분석").click()
        mobile_page.get_by_role("button", name="이 카테고리로 Decision Lab 열기").click()
        expect(mobile_page.get_by_role("heading", name="SpendWise Decision Lab · 소비 선택 실험실")).to_be_visible(timeout=20_000)
        collapse_sidebar = mobile_page.get_by_test_id("stSidebarCollapseButton")
        if collapse_sidebar.is_visible():
            collapse_sidebar.click()
        else:
            mobile_page.keyboard.press("Escape")
        expect(mobile_page.get_by_test_id("stSidebar")).not_to_be_visible(timeout=5_000)
        expect(mobile_page.get_by_role("spinbutton", name="공통 월 소비 예산")).to_be_visible(timeout=20_000)
        expect(mobile_page.get_by_role("button", name="소비 실험 Markdown 보고서")).to_be_visible(timeout=20_000)
        mobile_page.locator(".js-plotly-plot").first.wait_for(state="visible", timeout=20_000)
        assert mobile_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        mobile_page.screenshot(path=str(stage008_dir / "decision-lab-mobile.png"), full_page=True)

        page.get_by_role("button", name="현재 분석 데이터 삭제").click()
        expect(page.get_by_text("현재 세션의 업로드, 거래, 목표, 예측과 시나리오를 삭제했습니다.")).to_be_visible()
        page.get_by_text("3. 물가와 소비 변화", exact=True).click()
        expect(page.get_by_text("1단계에서 가상 데이터 체험 또는 실제 파일 업로드를 먼저 진행해 주세요.")).to_be_visible()


def test_real_browser_encrypted_upload_and_retry(tmp_path):
    from playwright.sync_api import expect
    from spendwise.sample_data import create_sample_files, encrypt_sample_bytes

    plain = create_sample_files(tmp_path)[0].read_bytes()
    encrypted_path = tmp_path / "synthetic-encrypted.xlsx"
    encrypted_path.write_bytes(encrypt_sample_bytes(plain, "stage002-test-only"))
    with managed_edge("encrypted-upload-retry") as browser:
        context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
        context.set_default_timeout(20_000)
        context.set_default_navigation_timeout(30_000)
        page = context.new_page()
        page.goto(BASE_URL, wait_until="networkidle")
        page.locator('input[type="file"]').set_input_files(str(encrypted_path))
        page.locator('input[aria-label="파일 비밀번호"]').fill("wrong-test-password")
        page.get_by_role("button", name="전처리 확인 시작").click()
        expect(page.get_by_text("파일을 열 수 없습니다.", exact=False)).to_be_visible(timeout=20_000)

        page.locator('input[aria-label="파일 비밀번호"]').fill("stage002-test-only")
        page.get_by_role("button", name="전처리 확인 시작").click()
        expect(page.get_by_text("전처리 마법사 · 2~5단계")).to_be_visible(timeout=20_000)
        page.get_by_role("button", name="4단계 · 정규화 미리보기 만들기").click()
        expect(page.get_by_text("공통 12개 열로", exact=False)).to_be_visible(timeout=20_000)
        page.get_by_role("button", name="5단계 · 이 결과로 분석 시작").click()
        expect(page.get_by_role("heading", name="SpendWise AI · 소비 분석 및 예산 관리")).to_be_visible(timeout=20_000)


def test_real_browser_multibank_csv_integration(tmp_path):
    from playwright.sync_api import expect

    first = tmp_path / "synthetic-kakao.csv"
    second = tmp_path / "synthetic-toss.csv"
    header = "거래일자,거래시간,적요,입금액,출금액,잔액,거래구분\n"
    first.write_text(
        header
        + "2026-01-01,09:00:00,합성 급여,2000000,0,2000000,입금\n"
        + "2026-01-08,12:30:00,합성 카페,0,5000,1995000,체크카드\n"
        + "2026-03-31,18:00:00,합성 교통,0,3000,1992000,체크카드\n",
        encoding="utf-8-sig",
    )
    second.write_text(
        header
        + "2026-01-02,09:00:00,합성 용돈,100000,0,100000,입금\n"
        + "2026-02-10,18:10:00,합성 식당,0,15000,85000,체크카드\n"
        + "2026-03-30,20:00:00,합성 쇼핑,0,20000,65000,체크카드\n",
        encoding="utf-8-sig",
    )
    with managed_edge("multibank-csv-flow") as browser:
        context = browser.new_context(viewport={"width": 1365, "height": 900}, locale="ko-KR")
        context.set_default_timeout(25_000)
        page = context.new_page()
        page.goto(BASE_URL, wait_until="networkidle")
        page.locator('input[type="file"]').set_input_files([str(first), str(second)])
        page.get_by_role("checkbox", name="선택한 모든 파일은 동일한 사용자의 거래내역입니다.").check()
        page.get_by_role("button", name="전처리 확인 시작").click()
        expect(page.get_by_text("다중 은행 파일별 검증", exact=True)).to_be_visible(timeout=20_000)
        normalize_buttons = page.get_by_role("button", name="이 파일 정규화")
        normalize_buttons.nth(0).click()
        expect(page.get_by_text("3건 정규화", exact=False).first).to_be_visible(timeout=20_000)
        page.get_by_text("2. synthetic-toss.csv", exact=True).click()
        normalize_buttons = page.get_by_role("button", name="이 파일 정규화")
        normalize_buttons.last.click()
        expect(page.get_by_text("파일별 정규화 2/2개 완료", exact=False)).to_be_visible(timeout=20_000)
        period_label = "선택 파일의 조회 기간을 확인했으며 해당 기간 누락 가능성을 이해했습니다."
        page.get_by_text(period_label, exact=True).click()
        expect(page.get_by_role("checkbox", name=period_label)).to_be_checked()
        page.get_by_role("button", name="선택한 정상 파일 통합 분석").click()
        expect(page.get_by_role("heading", name="SpendWise AI · 소비 분석 및 예산 관리")).to_be_visible(timeout=20_000)
        expect(page.get_by_text("다중 은행 통합 품질", exact=True)).to_be_visible()
        expect(page.get_by_text("통합 파일", exact=True)).to_be_visible()
        expect(page.get_by_text("중복 검토 후보", exact=True)).to_be_visible()
        root = Path(__file__).resolve().parents[1]
        stage016_dir = root / "results" / "stage-016"
        stage016_dir.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(stage016_dir / "multibank-csv-diagnosis.png"), full_page=True)
