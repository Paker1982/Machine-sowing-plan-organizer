import importlib
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _launcher():
    return importlib.import_module("machine_sow.desktop_launcher")


def test_streamlit_options_are_loopback_only_and_disable_side_effects():
    options = _launcher()._streamlit_options(8612)

    assert options == {
        "global.developmentMode": False,
        "server.address": "127.0.0.1",
        "server.port": 8612,
        "server.headless": True,
        "browser.gatherUsageStats": False,
        "server.fileWatcherType": "none",
    }


def test_available_port_prefers_free_port_and_falls_back_on_collision():
    launcher = _launcher()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    assert launcher._available_port(free_port) == free_port

    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        occupied_port = occupied.getsockname()[1]
        fallback = launcher._available_port(occupied_port)
    assert fallback != occupied_port
    assert 0 < fallback < 65536


def test_health_check_reaches_real_loopback_server_despite_bad_proxy(monkeypatch):
    class ReadyHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), ReadyHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    try:
        url = f"http://127.0.0.1:{server.server_port}/health"
        assert _launcher()._wait_for_health(url, timeout=2, interval=0.01)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_app_path_supports_source_and_pyinstaller_layout(monkeypatch, tmp_path):
    launcher = _launcher()
    assert launcher._app_path() == ROOT / "src" / "machine_sow" / "web_app.py"

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert launcher._app_path() == tmp_path / "machine_sow" / "web_app.py"


def test_no_browser_mode_runs_streamlit_in_the_current_process(monkeypatch):
    launcher = _launcher()
    calls = []
    opened = []
    monkeypatch.setenv("MACHINE_SOW_NO_BROWSER", "1")
    monkeypatch.setattr(sys, "argv", ["machine-sow-desktop"])
    monkeypatch.setattr(launcher, "_available_port", lambda: 8501)
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    monkeypatch.setattr(
        launcher.bootstrap,
        "load_config_options",
        lambda flag_options: calls.append(("load", flag_options)),
    )
    monkeypatch.setattr(launcher.bootstrap, "run", lambda *args: calls.append(("run", *args)))

    launcher.main()

    assert opened == []
    assert calls == [
        ("load", launcher._streamlit_options(8501)),
        (
            "run",
            str(ROOT / "src" / "machine_sow" / "web_app.py"),
            False,
            [],
            launcher._streamlit_options(8501),
        )
    ]
    assert calls[0][1] is calls[1][4]


def test_startup_failure_prints_chinese_error_and_exits_without_traceback(monkeypatch, capsys):
    launcher = _launcher()

    def fail_startup(*args):
        raise RuntimeError("端口绑定失败")

    monkeypatch.setenv("MACHINE_SOW_NO_BROWSER", "1")
    monkeypatch.setattr(sys, "argv", ["machine-sow-desktop"])
    monkeypatch.setattr(launcher, "_available_port", lambda: 8501)
    monkeypatch.setattr(launcher.bootstrap, "run", fail_startup)

    with pytest.raises(SystemExit) as caught:
        launcher.main()

    captured = capsys.readouterr()
    assert caught.value.code == 1
    assert "软件启动失败：端口绑定失败" in captured.err
    assert "Traceback" not in captured.err
