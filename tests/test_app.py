from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_start_screen_and_synthetic_demo():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
    app.run()
    assert not app.exception
    assert any("SpendWise AI" in title.value for title in app.title)
    buttons = [button for button in app.button if button.label == "가상 데이터로 시작"]
    assert len(buttons) == 1
    buttons[0].click().run()
    assert not app.exception
    assert app.session_state["transactions"] is not None
    assert len(app.session_state["transactions"]) >= 120
    assert app.session_state["source_label"] == "가상 카카오뱅크 데이터"
    assert app.session_state["nav_page"] == "__internal_preprocess__"
    assert any("정규화된 공통 스키마" in heading.value for heading in app.markdown)


def test_stage007_home_information_architecture_and_all_navigation():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    assert not app.exception

    rendered = "\n".join(item.value for item in app.markdown)
    assert "가상 데이터로 체험하기" in rendered
    assert "내 거래내역 분석하기" in rendered
    assert "추천 사용 흐름 · 5단계" in rendered
    assert "단일 서비스의 거래 분석" in rendered
    assert rendered.index("가상 데이터로 체험하기") < rendered.index("추천 사용 흐름 · 5단계")

    navigation = [button for button in app.button if button.key and button.key.startswith("nav_btn_")]
    assert len(navigation) == 7
    assert {button.key for button in navigation} == {f"nav_btn_{index}" for index in range(7)}

    preprocess = [button for button in app.button if button.label == "전처리 확인 시작"]
    assert len(preprocess) == 1 and preprocess[0].disabled


def test_toss_demo_navigation_reset_and_session_isolation():
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")
    first = AppTest.from_file(app_path, default_timeout=20).run()
    first.selectbox(key="demo_bank").set_value("토스뱅크")
    [button for button in first.button if button.label == "가상 데이터로 시작"][0].click().run()
    assert first.session_state["source_label"] == "가상 토스뱅크 데이터"
    first.button(key="nav_btn_3").click().run()
    assert not first.exception and any("SpendWise Decision Lab" in heading.value for heading in first.subheader)
    second = AppTest.from_file(app_path, default_timeout=20).run()
    assert second.session_state["transactions"] is None
    reset = [button for button in first.button if button.label == "현재 분석 데이터 삭제"]
    assert len(reset) == 1
    reset[0].click().run()
    assert first.session_state["transactions"] is None


def test_stage004_pages_render_and_reset_private_state():
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")
    app = AppTest.from_file(app_path, default_timeout=20).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_3").click().run()
    assert not app.exception and any("SpendWise Decision Lab" in heading.value for heading in app.subheader)
    assert any(item.label == "소비 실험 Markdown 보고서" for item in app.download_button)
    assert app.session_state["multiverse_summary"] is not None
    app.button(key="nav_btn_1").click().run()
    assert not app.exception and any(tab.label == "소비 가치 연구소" for tab in app.tabs)
    app.button(key="nav_btn_4").click().run()
    assert not app.exception and any("소비 선택 게임" in heading.value for heading in app.title)
    app.session_state["value_records"] = "synthetic-private-state"
    app.session_state["game_state"] = {"synthetic": True}
    [button for button in app.button if button.label == "현재 분석 데이터 삭제"][0].click().run()
    assert app.session_state["transactions"] is None
    assert app.session_state["value_records"] is None and app.session_state["game_state"] is None


def test_seven_integrated_pages_share_budget_and_render_without_key_collisions():
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")
    app = AppTest.from_file(app_path, default_timeout=30).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    for index in range(1, 7):
        app.button(key=f"nav_btn_{index}").click().run()
        assert not app.exception
    app.session_state["nav_page"] = "2. 소비 분석 및 예산 관리"
    app.run()
    app.number_input(key="integrated_monthly_budget").set_value(820_000).run()
    app.button(key="nav_btn_3").click().run()
    assert app.number_input(key="integrated_monthly_budget").value == 820_000


def test_standalone_terra_game_builds_from_synthetic_aggregates():
    app_path = str(Path(__file__).resolve().parents[1] / "app.py")
    app = AppTest.from_file(app_path, default_timeout=20).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_4").click().run()
    app.button(key="team_start_game").click().run()
    assert not app.exception
    assert app.session_state["team_terra_state"] is not None
    assert any("가상 남은 예산" in metric.label for metric in app.metric)

