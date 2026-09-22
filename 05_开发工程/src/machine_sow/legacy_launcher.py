from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from streamlit.web import bootstrap


HOST = "127.0.0.1"
DEFAULT_PORT = 8501


def _streamlit_options(port: int) -> dict[str, object]:
    return {
        "global.developmentMode": False,
        "server.address": HOST,
        "server.port": port,
        "server.headless": True,
        "browser.gatherUsageStats": False,
        "server.fileWatcherType": "none",
    }


def _available_port(preferred: int = DEFAULT_PORT) -> int:
    with socket.socket() as probe:
        try:
            probe.bind((HOST, preferred))
        except OSError:
            pass
        else:
            return preferred

    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


def _wait_for_health(url: str, timeout: float = 30, interval: float = 0.1) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=min(1.0, max(deadline - time.monotonic(), 0.01))) as response:
                if response.status == 200:
                    return True
        except (OSError, urllib.error.URLError):
            time.sleep(interval)
    return False


def _app_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "machine_sow" / "web_app.py"
    return Path(__file__).resolve().with_name("web_app.py")


def _open_browser_when_ready(url: str) -> None:
    if _wait_for_health(f"{url}/_stcore/health"):
        print(f"软件已就绪，正在打开浏览器：{url}")
        webbrowser.open(url)
    else:
        print(f"软件启动超时，请稍后在浏览器中打开：{url}")


def main() -> None:
    argparse.ArgumentParser(description="启动机播方案整理软件桌面版。仅监听本机地址。").parse_args()
    port = _available_port()
    url = f"http://{HOST}:{port}"
    print(f"正在启动机播方案整理软件：{url}")
    if os.environ.get("MACHINE_SOW_NO_BROWSER") == "1":
        print("已按 MACHINE_SOW_NO_BROWSER=1 禁止自动打开浏览器。")
    else:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    try:
        options = _streamlit_options(port)
        bootstrap.load_config_options(options)
        bootstrap.run(str(_app_path()), False, [], options)
    except Exception as exc:
        print(f"软件启动失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
