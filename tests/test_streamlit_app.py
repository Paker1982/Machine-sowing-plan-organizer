import importlib


def test_streamlit_app_exposes_main_entrypoint():
    module = importlib.import_module("app_streamlit")

    assert callable(module.main)


def test_matrix_preview_uses_one_based_row_and_column_labels():
    module = importlib.import_module("app_streamlit")

    preview = module._matrix_preview([["A", "B"], ["C", "D"]])

    assert list(preview.index) == [1, 2]
    assert list(preview.columns) == [1, 2]
    assert preview.loc[1, 1] == "A"
