from __future__ import annotations

import json
import locale
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


def _windows_command_path(fake_bin: Path) -> str:
    windows = Path(os.environ["SystemRoot"])
    return os.pathsep.join(
        [
            str(fake_bin),
            str(windows / "System32"),
            str(windows / "System32" / "WindowsPowerShell" / "v1.0"),
        ]
    )


def _run_installer(project: Path, env: dict[str, str], timeout: int = 45) -> subprocess.CompletedProcess[str]:
    command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "설치.bat < nul"]
    return subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        encoding=locale.getpreferredencoding(False),
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _runtime_executable(output: str) -> Path:
    payload = json.loads(output[output.index("{"):])
    return Path(payload["runtime"]["executable"])


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe 설치 스크립트 전용 테스트")
def test_inactive_conda_json_discovers_supported_python_with_space_and_korean_path(tmp_path):
    conda_python = tmp_path / "Conda 한글 환경 with space"
    subprocess.run([sys.executable, "-m", "venv", str(conda_python)], check=True, timeout=120)

    fake_bin = tmp_path / "fake-conda-bin"
    fake_bin.mkdir()
    fake_conda = fake_bin / "conda.bat"
    fake_conda.write_bytes(
        (
            "@echo off\r\n"
            "if /i \"%~1 %~2 %~3\"==\"env list --json\" (\r\n"
            "  type \"%FAKE_CONDA_JSON%\"\r\n"
            "  exit /b 0\r\n"
            ")\r\n"
            "echo unexpected fake conda arguments 1^>^&2\r\n"
            "exit /b 9\r\n"
        ).encode("utf-8")
    )
    conda_json = tmp_path / "conda-envs.json"
    conda_json.write_text(
        json.dumps({"envs": [str(tmp_path / "missing-env"), str(conda_python / "Scripts")]}, ensure_ascii=False),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env.pop("CONDA_PREFIX", None)
    env.pop("SPENDWISE_PYTHON", None)
    store_alias_dir = tmp_path / "Microsoft" / "WindowsApps"
    store_alias_dir.mkdir(parents=True)
    (store_alias_dir / "python.exe").write_bytes(b"")
    env["PATH"] = os.pathsep.join([str(store_alias_dir), _windows_command_path(fake_bin)])
    env["FAKE_CONDA_JSON"] = str(conda_json)
    env["SPENDWISE_TEST_DISCOVERY_ONLY"] = "1"

    success = _run_installer(ROOT, env)
    combined = success.stdout + success.stderr
    assert success.returncode == 0, combined
    assert "Checking Python 3.11-3.15 executables reported by Conda" in combined
    assert _runtime_executable(combined) == conda_python / "Scripts" / "python.exe"
    assert f"{sys.version_info.major}.{sys.version_info.minor}." in combined
    assert "ParserError" not in combined

    path_env = env.copy()
    path_env.pop("FAKE_CONDA_JSON", None)
    path_env["PATH"] = _windows_command_path(conda_python / "Scripts")
    path_result = _run_installer(ROOT, path_env)
    assert path_result.returncode == 0, path_result.stdout + path_result.stderr
    assert _runtime_executable(path_result.stdout) == conda_python / "Scripts" / "python.exe"

    active_conda_env = env.copy()
    active_conda_env.pop("FAKE_CONDA_JSON", None)
    active_conda_env["CONDA_PREFIX"] = str(conda_python / "Scripts")
    active_conda_env["PATH"] = _windows_command_path(tmp_path / "empty-bin")
    active_result = _run_installer(ROOT, active_conda_env)
    assert active_result.returncode == 0, active_result.stdout + active_result.stderr
    assert _runtime_executable(active_result.stdout) == conda_python / "Scripts" / "python.exe"

    conda_json.write_text(json.dumps({"envs": [str(tmp_path / "missing-env")]}), encoding="utf-8")
    failure = _run_installer(ROOT, env)
    failed_output = failure.stdout + failure.stderr
    assert failure.returncode == 1
    assert "Conda did not report a supported 64-bit CPython 3.11-3.15 environment" in failed_output
    assert "A supported 64-bit CPython 3.11-3.15 runtime was not found" in failed_output


@pytest.mark.skipif(os.name != "nt", reason="Windows cmd.exe 설치 스크립트 전용 테스트")
def test_installer_retries_pip_once_and_keeps_safe_file_lock_guidance(tmp_path):
    project = tmp_path / "installer-retry"
    project.mkdir()
    shutil.copy2(ROOT / "설치.bat", project / "설치.bat")
    (project / "tools").mkdir()
    shutil.copy2(ROOT / "tools" / "check_compat.py", project / "tools" / "check_compat.py")
    (project / "requirements.txt").write_text("synthetic-package==0\n", encoding="utf-8")
    subprocess.run([sys.executable, "-m", "venv", str(project / ".venv")], check=True, timeout=120)

    pip_log = tmp_path / "pip-calls.txt"
    (project / "pip.py").write_text(
        "import os, sys\n"
        "with open(os.environ['SW_TEST_PIP_LOG'], 'a', encoding='utf-8') as handle:\n"
        "    handle.write(' '.join(sys.argv[1:]) + '\\n')\n"
        "print('ERROR: simulated WinError 32 file lock', file=sys.stderr)\n"
        "raise SystemExit(1)\n",
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["SPENDWISE_PYTHON"] = sys.executable
    env["SW_TEST_PIP_LOG"] = str(pip_log)
    result = _run_installer(project, env, timeout=60)
    combined = result.stdout + result.stderr
    calls = pip_log.read_text(encoding="utf-8").splitlines()

    assert result.returncode == 1
    assert len(calls) == 2
    assert "--no-cache-dir" not in calls[0]
    assert "--no-cache-dir" in calls[1]
    assert "retrying once" in combined
    assert "WinError 32" in combined
    assert "Do not disable antivirus protection" in combined
    assert "administrator rights are not required" in combined


def test_schedule_budget_applies_once_without_overwriting_manual_value_or_other_session():
    app_path = str(ROOT / "app.py")
    app = AppTest.from_file(app_path, default_timeout=30).run()
    [button for button in app.button if button.label == "가상 데이터로 시작"][0].click().run()
    app.button(key="nav_btn_3").click().run()

    app.text_input(key="schedule_title").set_value("발표 준비").run()
    app.number_input(key="schedule_amount").set_value(25_000).run()
    app.button(key="schedule_add").click().run()
    app.button(key="schedule_apply").click().run()

    assert not app.exception
    assert app.session_state["lab_c_extra"] == 25_000
    assert app.number_input(key="lab_c_extra").value == 25_000
    c_spend_with_schedule = app.session_state["decision_lab_result"]["summary"].iloc[2]["예상시뮬레이션지출"]
    assert "추가 일정 25,000원" in app.session_state["decision_lab_result"]["summary"].iloc[2]["적용조건"]

    app.number_input(key="lab_c_extra").set_value(40_000).run()
    app.run()
    assert app.session_state["lab_c_extra"] == 40_000
    assert app.session_state["decision_lab_result"]["summary"].iloc[2]["예상시뮬레이션지출"] == c_spend_with_schedule + 15_000

    isolated = AppTest.from_file(app_path, default_timeout=30).run()
    assert isolated.session_state["lab_c_extra"] == 0
    assert isolated.session_state["schedule_budget_items"] == []
