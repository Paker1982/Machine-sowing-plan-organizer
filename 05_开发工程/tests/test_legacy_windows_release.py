from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT.parent / "99_历史归档" / "旧版打包配置" / "legacy-v0.2"
SPEC = PACKAGING / "machine_sow.spec"
BUILD_SCRIPT = PACKAGING / "build_release.ps1"
USER_GUIDE = PACKAGING / "普通用户使用说明.txt"
RELEASE_NAME = "机播方案整理软件_V0.2.0_Windows_x64"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_windows_release_has_only_the_minimum_tracked_packaging_files() -> None:
    assert PACKAGING.is_dir()
    assert {path.name for path in PACKAGING.iterdir() if path.is_file()} == {
        "machine_sow.spec",
        "build_release.ps1",
        "普通用户使用说明.txt",
    }


def test_pyinstaller_spec_is_onedir_console_and_collects_explicit_inputs() -> None:
    spec = _read(SPEC)

    assert 'copy_metadata("machine-sow")' in spec
    assert 'copy_metadata("streamlit")' in spec
    assert 'SRC / "machine_sow" / "web_app.py"' in spec
    assert '"machine_sow.web_app"' in spec
    assert 'name="机播方案整理软件"' in spec
    assert f'name="{RELEASE_NAME}"' in spec
    assert re.search(r"console\s*=\s*True", spec)
    assert len(re.findall(r"upx\s*=\s*False", spec)) >= 2
    assert "Tree(" not in spec
    assert "collect_all(" not in spec


def test_pyinstaller_spec_collects_streamlit_frontend_static_assets_explicitly() -> None:
    spec = _read(SPEC)

    assert "collect_data_files" in spec
    assert 'collect_data_files("streamlit", includes=["static/**/*"])' in spec


def test_pyinstaller_spec_includes_streamlit_ast_injected_magic_module() -> None:
    spec = _read(SPEC)

    assert '"streamlit.runtime.scriptrunner.magic_funcs"' in spec


def test_build_script_uses_root_venv_checks_pins_and_writes_locked_outputs() -> None:
    script = _read(BUILD_SCRIPT)

    assert "$RepoRoot" in script
    assert '.venv\\Scripts\\python.exe' in script
    assert '$InstallTarget = "${RepoRoot}[dev,build]"' in script
    assert 'pip", "install", "-e", $InstallTarget' in script
    assert "3.11" in script
    assert "Is64BitProcess" in script
    for package, version in {
        "machine-sow": "0.2.0",
        "streamlit": "1.58.0",
        "pandas": "2.3.2",
        "openpyxl": "3.1.5",
        "pytest": "9.1.1",
        "pyinstaller": "6.21.0",
    }.items():
        assert package in script
        assert version in script

    assert "direct_url.json" in script
    assert "Compress-Archive" in script
    assert "Get-FileHash" in script
    assert f'$ReleaseName = "{RELEASE_NAME}"' in script
    assert '$ZipPath = Join-Path $DistRoot "$ReleaseName.zip"' in script
    assert '$HashPath = Join-Path $DistRoot "${ReleaseName}_SHA256.txt"' in script
    assert "机播方案整理软件.exe" in script
    assert "_internal" in script
    assert "普通用户使用说明.txt" in script


def test_build_script_verifies_frozen_homepage_not_just_health() -> None:
    script = _read(BUILD_SCRIPT)

    for required_text in (
        "MACHINE_SOW_NO_BROWSER",
        "Start-Process",
        "/_stcore/health",
        "/index.html",
        '<div id="root"></div>',
        "text/html",
        "Stop-Process",
    ):
        assert required_text in script
    assert re.search(r"Path\s*=\s*['\"]\/['\"]", script)


def test_hash_record_uses_utf8_and_preserves_the_full_chinese_zip_name() -> None:
    script = _read(BUILD_SCRIPT)

    assert "-Encoding ascii" not in script
    assert re.search(r"Set-Content.*\$\(\$ReleaseName\)\.zip.*-Encoding utf8", script)


def test_build_script_is_utf8_bom_for_windows_powershell_51() -> None:
    assert BUILD_SCRIPT.read_bytes().startswith(b"\xef\xbb\xbf")


def test_inline_python_is_ascii_for_windows_powershell_native_arguments() -> None:
    script = _read(BUILD_SCRIPT)
    blocks = re.findall(r"\$\w+\s*=\s*@'\n(.*?)\n'@", script, flags=re.DOTALL)

    assert len(blocks) == 2
    assert all(block.isascii() for block in blocks)


def test_inline_python_is_passed_over_stdin_not_native_command_line() -> None:
    script = _read(BUILD_SCRIPT)

    assert "$RuntimeCheck | & $Python -" in script
    assert "$VersionCheck | & $Python -" in script
    assert "& $Python -c $RuntimeCheck" not in script
    assert "& $Python -c $VersionCheck" not in script


def test_build_script_does_not_broadly_copy_the_repository() -> None:
    script = _read(BUILD_SCRIPT)
    spec = _read(SPEC)

    assert "--add-data" not in script
    assert "Copy-Item -Recurse" not in script
    assert "Tree(" not in spec
    assert 'datas=[(".",' not in spec.replace(" ", "")


def test_user_guide_states_the_portable_unsigned_runtime_boundary() -> None:
    guide = _read(USER_GUIDE)

    for required_text in (
        "Windows 10/11 x64",
        "不需要安装 Python",
        "不需要联网",
        "不需要管理员权限",
        "机播方案整理软件.exe",
        "不要只复制 exe",
        "关闭控制台窗口",
        "127.0.0.1",
        "未进行数字签名",
        "更多信息",
        "仍要运行",
    ):
        assert required_text in guide
