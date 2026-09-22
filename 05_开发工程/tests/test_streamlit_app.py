import importlib
import warnings
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
WEB_APP = ROOT / "src" / "machine_sow" / "web_app.py"


def test_web_app_exposes_main_and_one_based_preview():
    module = importlib.import_module("machine_sow.web_app")

    preview = module._matrix_preview([["A", "B"], ["C", "D"]])

    assert callable(module.main)
    assert list(preview.index) == [1, 2]
    assert list(preview.columns) == [1, 2]
    assert preview.loc[1, 1] == "A"


def test_web_app_apptest_shows_version_without_exceptions_or_deprecated_width():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        app = AppTest.from_file(str(WEB_APP), default_timeout=30).run()

    assert not app.exception
    heading_text = "\n".join(element.value for element in [*app.title, *app.caption])
    from machine_sow import __version__
    assert f"V{__version__}" in heading_text
    assert not any("use_container_width" in str(item.message) for item in caught)
    assert "use_container_width" not in WEB_APP.read_text(encoding="utf-8")
