import importlib


def test_streamlit_app_exposes_main_entrypoint():
    module = importlib.import_module("app_streamlit")

    assert callable(module.main)
