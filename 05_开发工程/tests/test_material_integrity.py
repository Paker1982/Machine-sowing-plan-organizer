from zipfile import ZipFile

import pandas as pd
import pytest
from openpyxl import Workbook

from machine_sow.materials import (
    attach_materials_by_field_id,
    attach_materials_sequential,
    read_material_file,
)
from machine_sow.planning.materials import allocate, apply_allocation, read_source
from machine_sow.planning.models import Plot, Project, Region


def _project():
    region = Region("A", "", stale=False)
    region.plots = [Plot(str(n), region.uid, "", 0, 0, [], number=n) for n in [5, 1]]
    region.plots[0].material = {"name": "旧材料"}
    return Project(regions=[region], published=True), region


def _csv(tmp_path, text="材料名称,编号\nA,1\n"):
    path = tmp_path / "材料.csv"
    path.write_text(text, encoding="utf-8-sig")
    _, rows, source = read_source(path)
    return rows, source


@pytest.mark.parametrize("number_column", ["材料名称", "不存在的列"])
def test_invalid_mapping_cannot_replace_a_published_assignment(tmp_path, number_column):
    project, region = _project()
    rows, source = _csv(tmp_path)
    before = project.to_dict()
    with pytest.raises(ValueError, match="同一列|缺少必要列"):
        allocate(project, region.uid, rows, source, "材料名称", number_column=number_column)
    assert project.to_dict() == before
    with pytest.raises(ValueError, match="同一列|缺少必要列"):
        attach_materials_by_field_id(
            pd.DataFrame({"field_id": [1]}), pd.DataFrame([rows[0]["fields"]]), number_column, "材料名称"
        )


def test_no_matching_rows_cannot_erase_an_existing_region(tmp_path):
    project, region = _project()
    rows, source = _csv(tmp_path, "材料名称,编号\nA,999\nB,0_1\n")
    before = project.to_dict()
    with pytest.raises(ValueError, match="没有匹配"):
        allocate(project, region.uid, rows, source, "材料名称", number_column="编号")
    assert project.to_dict() == before


@pytest.mark.parametrize("change", ["uid", "number", "stale", "other_region"])
def test_preview_invalidated_before_begin_edit(tmp_path, change):
    project, region = _project()
    rows, source = _csv(tmp_path)
    candidate = allocate(project, region.uid, rows, source, "材料名称")
    if change == "uid":
        region.plots[0].uid = "新小区"
    elif change == "number":
        region.plots[0].number = 7
    elif change == "stale":
        region.stale = True
    else:
        _, region = _project()
        project.regions.append(region)
    before = project.to_dict()
    with pytest.raises(ValueError, match="分区"):
        apply_allocation(project, region.uid, candidate)
    assert project.to_dict() == before


def test_duplicate_layout_numbers_are_ambiguous_even_for_sequential_allocation(tmp_path):
    project, region = _project()
    region.plots[1].number = region.plots[0].number
    rows, source = _csv(tmp_path)
    with pytest.raises(ValueError, match="编号重复"):
        allocate(project, region.uid, rows, source, "材料名称")
    with pytest.raises(ValueError, match="编号重复"):
        attach_materials_sequential(pd.DataFrame({"field_id": [1, 1]}), pd.DataFrame({"名": ["A"]}), "名")


def test_entry_identity_survives_duplicate_names_and_unassigned_history(tmp_path):
    project, region = _project()
    rows, source = _csv(tmp_path, "材料名称,编号,ID\nA,005,08\nA,01,07\nB,5,09\nX,3,06\nY,0_1,02\n")
    project.unassigned.append({"reason": "既有未安排"})
    preview = allocate(project, region.uid, rows, source, "材料名称", "ID", "编号")
    apply_allocation(project, region.uid, preview)
    assert project.revision == 2 and not project.published
    assert [plot.material["material_id"] for plot in region.plots] == ["08", "07"]
    assert [item["reason"] for item in project.unassigned] == [
        "既有未安排",
        "重复小区编号",
        "小区编号不在当前分区",
        "非法或缺失小区编号",
    ]
    assert project.history[-1]["previous_assignments"] == {"5": {"name": "旧材料"}}
    rows[0]["fields"]["材料名称"] = "预览已改"
    assert region.plots[0].material["fields"]["材料名称"] == "A"
    region.plots[0].material["fields"]["材料名称"] = "已改"
    assert project.sources[0]["rows"][0]["fields"]["材料名称"] == "A"


def test_rectangular_matching_uses_exact_numbers_and_keeps_text_ids():
    data = pd.DataFrame(
        {
            "编号": ["1.00000000000000000001", "0_1", True, "001.0", "1", "1e9999999999", pd.NA],
            "材料名称": list("ABCDEFG"),
            "材料编号": ["0001"] * 7,
        }
    )
    layout, unassigned, _ = attach_materials_by_field_id(
        pd.DataFrame({"field_id": [1]}), data, "编号", "材料名称"
    )
    assert layout.iloc[0]["material_name"] == "D"
    assert layout.iloc[0]["material_id"] == "0001"
    assert unassigned["reason"].tolist() == [
        "invalid_field_id",
        "invalid_field_id",
        "invalid_field_id",
        "duplicate_field_id",
        "field_id_out_of_range",
        "missing_field_id",
    ]


@pytest.mark.parametrize("by_number", [True, False])
def test_legacy_blank_name_does_not_count_as_assigned(by_number):
    data = pd.DataFrame({"材料名称": ["A", " "], "编号": [1, 2]})
    layout = pd.DataFrame({"field_id": [1, 2]})
    with pytest.raises(ValueError, match="第 2 条材料缺少材料名称"):
        if by_number:
            attach_materials_by_field_id(layout, data, "编号", "材料名称")
        else:
            attach_materials_sequential(layout, data, "材料名称")


def test_replacing_rectangular_materials_clears_old_details_with_duplicate_index_labels():
    layout = pd.DataFrame({"field_id": [2, 1]}, index=[7, 7])
    data = pd.DataFrame({"材料名称": ["甲", "乙"], "材料编号": ["A", "B"], "备注": ["1", "2"]})
    first, _, _ = attach_materials_sequential(layout, data, "材料名称")
    assert first["material_id"].tolist() == ["B", "A"]
    result, _, _ = attach_materials_sequential(first, data.iloc[:1], "材料名称")
    assert result.index.tolist() == [7, 7]
    assert result["material_name"].tolist() == ["空位", "甲"]
    assert result.iloc[0][["material_id", "material_original_index", "note"]].isna().all()
    assert first.iloc[0]["material_id"] == "B"


def test_large_material_number_not_coerced_by_an_unrelated_decimal_column():
    data = pd.DataFrame({"编号": [1], "材料名称": [2**53 + 1], "其他": [2.1]})
    result, _, _ = attach_materials_by_field_id(pd.DataFrame({"field_id": [1]}), data, "编号", "材料名称")
    assert result.iloc[0]["material_name"] == 2**53 + 1


def test_sheet_used_range_cannot_truncate_rows_or_zero_padded_codes(tmp_path):
    path = tmp_path / "材料.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["名称", "编号"])
    ws.append(["A", "001"])
    ws.append(["B", 2])
    ws["B3"].number_format = "000"
    ws.append(["C", True])
    ws["B4"].number_format = "000"
    wb.save(path)
    short = tmp_path / "范围错误.xlsx"
    with ZipFile(path) as original, ZipFile(short, "w") as modified:
        for name in original.namelist():
            payload = original.read(name)
            if name == "xl/worksheets/sheet1.xml":
                assert b"A1:B4" in payload
                payload = payload.replace(b"A1:B4", b"A1:B2")
            modified.writestr(name, payload)
    assert read_material_file(short)["编号"].tolist() == ["001", "002", "True"]


@pytest.mark.parametrize("value", ["#REF!", "=1+1"])
def test_excel_error_or_formula_identifies_source_cell(tmp_path, value):
    path = tmp_path / "错误.xlsx"
    wb = Workbook()
    wb.active.append(["材料名称", "编号"])
    wb.active.append(["A", value])
    wb.save(path)
    with pytest.raises(ValueError, match="Sheet!B2"):
        read_source(path)


def test_unclosed_csv_quote_cannot_merge_several_materials(tmp_path):
    with pytest.raises(ValueError, match="CSV"):
        _csv(tmp_path, '名称,编号\n"甲,1\n乙,2\n')


def test_file_change_during_read_is_rejected(tmp_path, monkeypatch):
    digests = iter(["初始", "已换"])
    monkeypatch.setattr("machine_sow.planning.materials.checksum", lambda path: next(digests))
    with pytest.raises(ValueError, match="读取期间"):
        _csv(tmp_path)
