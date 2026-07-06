from pathlib import Path

from machine_sow import __version__


ROOT = Path(__file__).resolve().parents[1]


def test_low_cost_release_files_are_present():
    expected_files = [
        "requirements-runtime.txt",
        "start_windows.bat",
        "start_mac.command",
        "发布包使用说明.txt",
    ]

    missing = [name for name in expected_files if not (ROOT / name).is_file()]

    assert missing == []


def test_runtime_requirements_do_not_include_test_dependencies():
    requirements = [
        line.strip()
        for line in (ROOT / "requirements-runtime.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]

    assert requirements == ["streamlit", "pandas", "openpyxl"]
    assert "pytest" not in requirements


def test_release_launchers_run_streamlit_with_runtime_requirements():
    windows = (ROOT / "start_windows.bat").read_text(encoding="utf-8")
    mac = (ROOT / "start_mac.command").read_text(encoding="utf-8")

    for script in (windows, mac):
        assert "requirements-runtime.txt" in script
        assert "streamlit run app_streamlit.py" in script

    assert "python " in windows
    assert "python3" in mac


def test_release_docs_and_version_are_updated():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    release_help = (ROOT / "发布包使用说明.txt").read_text(encoding="utf-8")

    assert __version__ == "0.1.2"
    assert "当前版本：`V0.1.2`。" in readme
    assert "低成本发布包" in readme
    assert "首次运行需要联网安装依赖" in release_help
