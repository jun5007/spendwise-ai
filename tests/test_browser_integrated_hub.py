from __future__ import annotations

import os
from pathlib import Path

import pytest


BASE_URL = os.environ.get("SPENDWISE_BASE_URL", "http://127.0.0.1:8502")

pytestmark = pytest.mark.skipif(
    os.environ.get("SPENDWISE_RUN_BROWSER_TESTS") != "1",
    reason="실제 Edge 통합 화면 테스트는 로컬 서버에서 명시적으로 수행합니다.",
)


def _edge() -> Path:
    candidates = [
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    return next(path for path in candidates if path.is_file())


def test_integrated_pages_schedule_checkbox_terra_and_report(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            **({} if os.environ.get("SPENDWISE_BROWSER") == "chromium" else {"executable_path": str(_edge())}),
            headless=True,
        )
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(30_000)
        page.goto(BASE_URL, wait_until="domcontentloaded")

        expect(page.get_by_role("heading", name="SpendWise AI", exact=True).last).to_be_visible(timeout=30_000)
        page.get_by_role("button", name="가상 데이터로 시작").click()
        expect(page.get_by_text("정규화된 공통 스키마")).to_be_visible()
        for label in (
            "1. 데이터 불러오기 및 설정", "2. 소비 분석 및 예산 관리", "3. 물가와 소비 변화",
            "4. 머니 멀티버스", "5. 소비 선택 게임", "6. 일정 및 예산 플래너",
            "7. AI 코칭 및 종합 보고서",
        ):
            expect(page.get_by_text(label, exact=True)).to_be_visible()

        page.get_by_text("6. 일정 및 예산 플래너", exact=True).click()
        expect(page.get_by_role("heading", name="일정·예산 계획")).to_be_visible()
        page.get_by_label("일정명").fill("회의용 영화")
        page.get_by_role("button", name="일정 등록하고 예산 다시 계산").click()
        expect(page.get_by_label("변경 일정명")).to_have_value("회의용 영화")

        schedule_path = tmp_path / "schedule.json"
        with page.expect_download() as info:
            page.get_by_role("button", name="현재 일정 목록 JSON 저장").click()
        info.value.save_as(schedule_path)
        assert schedule_path.is_file() and schedule_path.stat().st_size > 0

        page.get_by_role("button", name="선택 일정 삭제").click()

        page.get_by_text("5. 소비 선택 게임", exact=True).click()
        expect(page.get_by_role("heading", name="SpendWise AI · 소비 선택 게임")).to_be_visible()
        page.get_by_role("button", name="내 소비 패턴으로 한 달 살림 시작").click()
        expect(page.get_by_role("button", name="현재 게임 저장하기 · JSON")).to_be_visible()
        # 화면을 다시 그리는 중에 누르면 내려받기가 취소되므로 실행 표시가 사라질 때까지 기다린다.
        expect(page.get_by_test_id("stStatusWidget")).to_have_count(0)
        game_path = tmp_path / "game.json"
        with page.expect_download() as info:
            page.get_by_role("button", name="현재 게임 저장하기 · JSON").click()
        info.value.save_as(game_path)
        assert game_path.is_file() and game_path.stat().st_size > 0

        page.get_by_text("7. AI 코칭 및 종합 보고서", exact=True).click()
        expect(page.get_by_role("heading", name="AI 코칭 및 종합 보고서")).to_be_visible()
        expect(page.get_by_role("heading", name="OpenAI API 연결 설정")).to_be_visible()
        # 키가 없으면 설정 칸이 처음부터 열려 있어, 다시 누르면 닫힌다.
        expect(page.get_by_test_id("stStatusWidget")).to_have_count(0)
        if not page.get_by_label("OpenAI API 키", exact=True).is_visible():
            page.get_by_text("API 키와 모델 설정", exact=True).click()
        page.get_by_label("OpenAI API 키", exact=True).fill("synthetic-browser-session-key")
        page.get_by_role("button", name="API 키 적용").click()
        expect(page.get_by_text("직접 입력한 API 키 사용 중", exact=False).first).to_be_visible()

        page.get_by_text("5. 소비 선택 게임", exact=True).click()
        expect(page.get_by_text("직접 입력한 API 키 사용 중", exact=False).first).to_be_visible()
        page.get_by_text("7. AI 코칭 및 종합 보고서", exact=True).click()
        expect(page.get_by_role("heading", name="AI 코칭 및 종합 보고서")).to_be_visible()
        expect(page.get_by_test_id("stStatusWidget")).to_have_count(0)
        disconnect = page.get_by_role("button", name="API 키 연결 해제")
        page.wait_for_timeout(1_000)  # 설정 칸이 접히는 동작이 끝난 뒤 열림 여부를 본다.
        if not disconnect.is_visible():
            page.get_by_text("API 키와 모델 설정", exact=True).click()
        expect(disconnect).to_be_visible()
        disconnect.click()
        # Streamlit AppTest separately asserts that the key is removed. Edge can
        # retain the pre-rerun text node briefly, so do not treat that locator as
        # a product-state oracle after the disconnect click.

        page.get_by_role("tab", name="종합 보고서").click()
        report_path = tmp_path / "summary.md"
        with page.expect_download() as info:
            page.get_by_role("button", name="종합 비식별 Markdown 보고서").click()
        info.value.save_as(report_path)
        assert report_path.is_file() and report_path.stat().st_size > 0
        assert "Traceback" not in page.locator("body").inner_text()

        context.close()
        browser.close()
