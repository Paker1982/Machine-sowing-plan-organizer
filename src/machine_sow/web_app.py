from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from machine_sow import __version__
from machine_sow.excel_io import save_workbook
from machine_sow.plan import generate_plan

FIELD_MODE_OPTIONS = {
    "蛇形编号": "serpentine",
    "单向逐行编号": "row_restart",
}
MATERIAL_MODE_OPTIONS = {
    "按清单顺序填入": "sequential",
    "按田间编号匹配": "by_field_id",
}


def main() -> None:
    st.set_page_config(page_title="机播方案整理软件", layout="wide")
    st.title("机播方案整理软件")
    st.caption(f"V{__version__} · 根据田间编号规则、机播规则和可选材料清单生成机播地图与装种顺序表")

    with st.sidebar:
        st.header("地块参数")
        length = st.number_input("地块行数：沿机播方向的材料数", min_value=1, value=55, step=1)
        width = st.number_input("地块列数：垂直机播方向的材料数", min_value=1, value=99, step=1)
        out_prefix = st.text_input("输出文件名前缀", value="机播计划")

        st.header("田间编号")
        field_start = st.selectbox("田间编号起点", ["左上", "右上", "左下", "右下"])
        field_mode_label = st.radio("田间编号方式", list(FIELD_MODE_OPTIONS.keys()), horizontal=True)

        st.header("机播设置")
        machine_start = st.selectbox("机播起点", ["左上", "右上", "左下", "右下"])
        port_count = st.radio("投种口数量", [2, 4], horizontal=True)
        st.info("最后一趟不足 2/4 列材料时，只使用实际落在地块内的播种口，软件自动判断投种口编号。")

    st.subheader("材料清单")
    use_material = st.checkbox("导入材料清单", value=False)
    material_df = None
    material_mode = None
    material_name_col = None
    field_id_col = None
    empty_label = st.text_input("空位显示文本", value="空位")

    if use_material:
        uploaded_file = st.file_uploader("上传材料清单", type=["xlsx", "csv"])
        material_mode_label = st.radio("导入模式", list(MATERIAL_MODE_OPTIONS.keys()), horizontal=True)
        material_mode = MATERIAL_MODE_OPTIONS[material_mode_label]

        if uploaded_file is not None:
            try:
                material_df = _read_uploaded_material(uploaded_file)
                columns = list(material_df.columns)
                material_name_col = st.selectbox("材料名称列", columns)
                if material_mode == "by_field_id":
                    field_id_col = st.selectbox("田间编号列", columns)
                st.dataframe(material_df.head(20), width="stretch")
            except Exception as exc:  # pragma: no cover - UI path
                st.error(f"材料清单读取失败：{exc}")
                material_df = None

    try:
        preview_result = generate_plan(
            length=int(length),
            width=int(width),
            field_start=field_start,
            field_traversal_mode=FIELD_MODE_OPTIONS[field_mode_label],
            machine_start=machine_start,
            port_count=int(port_count),
            material_df=material_df,
            material_mode=material_mode,
            field_id_col=field_id_col,
            material_name_col=material_name_col,
            empty_label=empty_label,
        )
    except Exception as exc:
        st.error(f"参数或材料存在问题：{exc}")
        return

    st.subheader("预览")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**田间编号地图**")
        st.dataframe(_matrix_preview(preview_result.field_matrix), width="stretch", height=260)
    with col_b:
        st.markdown("**机播编号地图**")
        st.dataframe(_matrix_preview(preview_result.machine_matrix), width="stretch", height=260)

    st.markdown("**检查摘要**")
    summary = {
        "地块容量": preview_result.parameters["capacity"],
        "材料总数": preview_result.material_total if preview_result.material_imported else "未导入",
        "未安排材料": len(preview_result.unassigned_df),
        "空位": int((preview_result.layout_df["status"] == "empty_no_material").sum()),
    }
    st.dataframe(pd.DataFrame([summary]), width="stretch")

    if st.button("生成机播方案", type="primary"):
        workbook_bytes = _build_workbook_bytes(preview_result, out_prefix)
        file_name = f"{Path(out_prefix).name}_机播方案.xlsx"
        st.download_button(
            "下载 Excel 文件",
            data=workbook_bytes,
            file_name=file_name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def _read_uploaded_material(uploaded_file) -> pd.DataFrame:
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(uploaded_file)
    return pd.read_excel(uploaded_file)


def _matrix_preview(matrix: list[list[object]]) -> pd.DataFrame:
    preview = pd.DataFrame(matrix).iloc[:20, :20]
    preview.index = range(1, len(preview.index) + 1)
    preview.columns = range(1, len(preview.columns) + 1)
    return preview


def _build_workbook_bytes(result, out_prefix: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp_dir:
        path = save_workbook(result, Path(tmp_dir) / Path(out_prefix).name)
        return path.read_bytes()


if __name__ == "__main__":
    main()
