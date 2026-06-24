import subprocess
import sys

import pandas as pd
from openpyxl import load_workbook

from machine_sow.plan import generate_plan
from machine_sow.excel_io import save_workbook


def test_save_workbook_writes_complete_plan_without_materials(tmp_path):
    result = generate_plan(
        length=2,
        width=3,
        field_start="左上",
        field_traversal_mode="serpentine",
        machine_start="左上",
        port_count=2,
    )

    output_path = save_workbook(result, tmp_path / "S50")

    assert output_path.name == "S50_机播方案.xlsx"
    wb = load_workbook(output_path)
    assert wb.sheetnames == [
        "参数说明",
        "田间编号地图",
        "机播编号地图",
        "材料地图",
        "田间-机播对应表",
        "机播装种顺序表",
        "总表 master_layout",
        "检查报告",
        "未安排材料",
    ]
    assert wb["田间编号地图"]["A1"].value == 1
    assert wb["机播编号地图"]["A1"].value == "1-2-1"
    assert wb["机播编号地图"]["A1"].number_format == "@"
    assert wb["参数说明"]["A1"].value == "项目"


def test_save_workbook_writes_materials_and_unassigned_rows(tmp_path):
    materials = pd.DataFrame({"田间编号": [1, 1, 99], "材料名称": ["A1", "DUP", "OUT"]})
    result = generate_plan(
        length=2,
        width=2,
        field_start="左上",
        field_traversal_mode="row_restart",
        machine_start="左上",
        port_count=2,
        material_df=materials,
        material_mode="by_field_id",
        field_id_col="田间编号",
        material_name_col="材料名称",
    )

    output_path = save_workbook(result, tmp_path / "with_materials")

    wb = load_workbook(output_path)
    assert wb["材料地图"]["A1"].value == "A1"
    assert wb["未安排材料"]["D2"].value == "DUP"
    assert wb["未安排材料"]["G2"].value == "duplicate_field_id"
    assert wb["未安排材料"]["G3"].value == "field_id_out_of_range"


def test_cli_generates_complete_workbook(tmp_path):
    out_prefix = tmp_path / "cli_plan"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "machine_sow.cli",
            "--field-start",
            "左上",
            "--field-mode",
            "row_restart",
            "--machine-start",
            "左上",
            "--port-count",
            "4",
            "--length",
            "3",
            "--width",
            "5",
            "--out-prefix",
            str(out_prefix),
        ],
        cwd=".",
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert (tmp_path / "cli_plan_机播方案.xlsx").exists()
    assert "生成完成" in completed.stdout
