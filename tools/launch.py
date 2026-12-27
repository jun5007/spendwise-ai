"""Launch the local Streamlit app on the first available loopback port."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def port_is_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
        candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            candidate.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_port() -> int:
    requested = os.environ.get("SPENDWISE_PORT")
    if requested:
        try:
            port = int(requested)
        except ValueError as exc:
            raise RuntimeError("SPENDWISE_PORT must be an integer.") from exc
        if not 1 <= port <= 65535 or not port_is_available(port):
            raise RuntimeError(f"Requested port {port} is not available on 127.0.0.1.")
        return port
    for port in range(8502, 8513):
        if port_is_available(port):
            return port
    raise RuntimeError("No free local port was found in the 8502-8512 range.")


def main() -> int:
    if not (ROOT / "app.py").is_file():
        print("[ERROR] app.py was not found next to the launcher.", file=sys.stderr)
        return 1
    try:
        port = choose_port()
    except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    headless = os.environ.get("SPENDWISE_HEADLESS", "false").lower() in {"1", "true", "yes"}
    url = f"http://127.0.0.1:{port}"
    if port != 8502:
        print(f"[INFO] Port 8502 is busy. Using {port} without stopping another process.")
    print(f"[INFO] SpendWise AI: {url}")
    print("[INFO] Press Ctrl+C in this window to stop the local server.")
    env = os.environ.copy()
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(ROOT / "app.py"),
        "--server.address",
        "127.0.0.1",
        "--server.port",
        str(port),
        "--server.headless",
        "true" if headless else "false",
        "--browser.gatherUsageStats",
        "false",
    ]
    try:
        return subprocess.call(command, cwd=ROOT, env=env)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

