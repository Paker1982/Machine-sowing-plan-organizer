import pandas as pd
import pytest

from machine_sow.core import generate_field_numbers, generate_machine_numbers
from machine_sow.layout import build_master_layout_table
from machine_sow.materials import (
    attach_materials_by_field_id,
    attach_materials_sequential,
    read_material_file,
)


def base_layout():
    field_matrix = generate_field_numbers(2, 3, "左上", "serpentine")
    machine_matrix = generate_machine_numbers(2, 3, "左上", 2)
    return build_master_layout_table(field_matrix, machine_matrix)


def issue_counts(issues):
    return {issue.issue_type: issue.count for issue in issues}


def test_read_material_file_reads_xlsx_first_sheet(tmp_path):
    path = tmp_path / "materials.xlsx"
    pd.DataFrame({"材料名称": ["A001", "A002"]}).to_excel(path, index=False)

    result = read_material_file(path)

    assert list(result.columns) == ["材料名称"]
    assert result["材料名称"].tolist() == ["A001", "A002"]


def test_attach_materials_sequential_exact_capacity():
    layout = base_layout()
    materials = pd.DataFrame({"材料名称": [f"A{i}" for i in range(1, 7)]})

    updated, unassigned, issues = attach_materials_sequential(layout, materials, "材料名称")

    by_field = updated.sort_values("field_id")
    assert by_field["material_name"].tolist() == ["A1", "A2", "A3", "A4", "A5", "A6"]
    assert by_field["status"].unique().tolist() == ["normal"]
    assert unassigned.empty
    assert issues == []


def test_attach_materials_sequential_short_materials_marks_empty_plots():
    layout = base_layout()
    materials = pd.DataFrame({"材料名称": ["A1", "A2", "A3", "A4"]})

    updated, unassigned, issues = attach_materials_sequential(layout, materials, "材料名称")

    by_field = updated.sort_values("field_id")
    assert by_field["material_name"].tolist() == ["A1", "A2", "A3", "A4", "空位", "空位"]
    assert by_field.tail(2)["status"].tolist() == ["empty_no_material", "empty_no_material"]
    assert unassigned.empty
    assert issue_counts(issues)["empty_no_material"] == 2


def test_attach_materials_sequential_extra_materials_are_unassigned():
    layout = base_layout()
    materials = pd.DataFrame({"材料名称": [f"A{i}" for i in range(1, 8)]})

    updated, unassigned, issues = attach_materials_sequential(layout, materials, "材料名称")

    assert updated.sort_values("field_id")["material_name"].tolist() == ["A1", "A2", "A3", "A4", "A5", "A6"]
    assert unassigned["material_name"].tolist() == ["A7"]
    assert unassigned["reason"].tolist() == ["unassigned_over_capacity"]
    assert issue_counts(issues)["unassigned_over_capacity"] == 1


def test_attach_materials_sequential_rejects_missing_name_column():
    with pytest.raises(ValueError, match="材料名称"):
        attach_materials_sequential(base_layout(), pd.DataFrame({"name": ["A1"]}), "材料名称")


def test_attach_materials_by_field_id_normal_with_empty_gaps():
    layout = base_layout()
    materials = pd.DataFrame({"田间编号": [1, 3, 6], "材料名称": ["A1", "A3", "A6"]})

    updated, unassigned, issues = attach_materials_by_field_id(layout, materials, "田间编号", "材料名称")

    by_field = updated.sort_values("field_id")
    assert by_field["material_name"].tolist() == ["A1", "空位", "A3", "空位", "空位", "A6"]
    assert by_field.loc[by_field["field_id"].isin([2, 4, 5]), "status"].tolist() == [
        "empty_no_material",
        "empty_no_material",
        "empty_no_material",
    ]
    assert unassigned.empty
    assert issue_counts(issues)["empty_no_material"] == 3


def test_attach_materials_by_field_id_reports_duplicate_missing_invalid_and_out_of_range():
    layout = base_layout()
    materials = pd.DataFrame(
        {
            "田间编号": [1, 1, 999, None, "abc", 3.5],
            "材料名称": ["A1", "DUP", "OUT", "MISS", "BAD", "FLOAT"],
        }
    )

    updated, unassigned, issues = attach_materials_by_field_id(layout, materials, "田间编号", "材料名称")

    assert updated.sort_values("field_id").iloc[0]["material_name"] == "A1"
    assert unassigned["material_name"].tolist() == ["DUP", "OUT", "MISS", "BAD", "FLOAT"]
    assert unassigned["reason"].tolist() == [
        "duplicate_field_id",
        "field_id_out_of_range",
        "missing_field_id",
        "invalid_field_id",
        "invalid_field_id",
    ]
    counts = issue_counts(issues)
    assert counts["duplicate_field_id"] == 1
    assert counts["field_id_out_of_range"] == 1
    assert counts["missing_field_id"] == 1
    assert counts["invalid_field_id"] == 2


def test_attach_materials_by_field_id_rejects_missing_required_columns():
    with pytest.raises(ValueError, match="田间编号"):
        attach_materials_by_field_id(base_layout(), pd.DataFrame({"材料名称": ["A1"]}), "田间编号", "材料名称")
    with pytest.raises(ValueError, match="材料名称"):
        attach_materials_by_field_id(base_layout(), pd.DataFrame({"田间编号": [1]}), "田间编号", "材料名称")
