from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "app.py")


def _demo_on_menu_seven(monkeypatch) -> AppTest:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = AppTest.from_file(APP, default_timeout=30).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_6").click().run()
    assert not app.exception
    return app


def test_direct_key_is_session_only_shared_with_menu_five_and_disconnects(monkeypatch):
    app = _demo_on_menu_seven(monkeypatch)
    assert any("API 키 미등록" in item.value for item in app.warning)

    app.text_input(key="openai_key_input").input("synthetic-session-key")
    app.button(key="openai_apply_key").click().run()
    assert app.session_state["openai_session_key"] == "synthetic-session-key"
    assert app.text_input(key="openai_key_input").value == ""
    assert any("직접 입력한 API 키 사용 중" in item.value for item in app.info)

    app.button(key="nav_btn_4").click().run()
    assert not app.exception
    assert app.session_state["openai_session_key"] == "synthetic-session-key"
    assert any("직접 입력한 API 키 사용 중" in item.value for item in app.info)

    app.button(key="nav_btn_6").click().run()
    app.button(key="openai_disconnect_key").click().run()
    assert "openai_session_key" not in app.session_state
    assert any("API 키 미등록" in item.value for item in app.warning)


def test_direct_key_is_not_shared_between_streamlit_sessions(monkeypatch):
    first = _demo_on_menu_seven(monkeypatch)
    first.text_input(key="openai_key_input").input("synthetic-first-session-key")
    first.button(key="openai_apply_key").click().run()
    assert first.session_state["openai_session_key"] == "synthetic-first-session-key"

    second = _demo_on_menu_seven(monkeypatch)
    assert "openai_session_key" not in second.session_state
    assert any("API 키 미등록" in item.value for item in second.warning)


def test_environment_key_returns_after_direct_key_disconnect(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-environment-key")
    app = AppTest.from_file(APP, default_timeout=30).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_6").click().run()
    assert any("환경변수 API 키 사용 중" in item.value for item in app.info)

    app.text_input(key="openai_key_input").input("synthetic-direct-key")
    app.button(key="openai_apply_key").click().run()
    assert any("직접 입력한 API 키 사용 중" in item.value for item in app.info)
    app.button(key="openai_disconnect_key").click().run()
    assert "openai_session_key" not in app.session_state
    assert any("환경변수 API 키 사용 중" in item.value for item in app.info)
