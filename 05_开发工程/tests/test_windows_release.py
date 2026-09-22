from pathlib import Path
import tomllib

ROOT=Path(__file__).resolve().parents[1]


def test_native_release_excludes_web_runtime_and_console():
    spec=(ROOT/"packaging/windows/machine_sow.spec").read_text(encoding="utf-8")
    assert "console=False" in spec
    assert '"machine_sow.web_app"' in spec and "excludes=" in spec
    assert '"machine_sow.planning.app"' in spec
    assert "QtWebEngine" in spec
    assert '"proj_data/**/*"' in spec
    assert "native_runtime_hook.py" in spec


def test_release_runs_frozen_domain_and_native_window_acceptance():
    script=(ROOT/"packaging/windows/build_release.ps1").read_text(encoding="utf-8-sig")
    for term in ["--self-test","-WindowStyle Hidden","self-test.json","Compress-Archive","Get-FileHash"]:
        assert term in script
    assert "Remove-Item -Recurse" not in script


def test_streamlit_is_optional_and_native_dependencies_are_pinned():
    project=tomllib.loads((ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert all("==" in x for x in project["dependencies"])
    assert not any(x.startswith("streamlit") for x in project["dependencies"])
    assert project["optional-dependencies"]["legacy-web"]==["streamlit==1.58.0"]
