import pytest

from machine_sow.core import (
    generate_field_numbers,
    generate_machine_numbers,
    normalize_corner,
    parse_machine_id,
    pass_virtual_columns,
)
from machine_sow.layout import build_master_layout_table


@pytest.mark.parametrize("length,width", [(1, 1), (3, 5), (4, 6)])
@pytest.mark.parametrize("field_start", ["左上", "右上", "左下", "右下"])
@pytest.mark.parametrize("field_mode", ["serpentine", "row_restart"])
@pytest.mark.parametrize("machine_start", ["左上", "右上", "左下", "右下"])
@pytest.mark.parametrize("port_count", [2, 4])
def test_all_192_supported_layout_combinations_preserve_capacity_and_unique_ids(
    length, width, field_start, field_mode, machine_start, port_count
):
    field_matrix = generate_field_numbers(length, width, field_start, field_mode)
    machine_matrix = generate_machine_numbers(length, width, machine_start, port_count)

    field_ids = [value for row in field_matrix for value in row]
    machine_ids = [value for row in machine_matrix for value in row]
    assert sorted(field_ids) == list(range(1, length * width + 1))
    assert len(machine_ids) == length * width
    assert len(set(machine_ids)) == length * width
    assert all(1 <= parse_machine_id(value)[1] <= port_count for value in machine_ids)


def test_generate_field_numbers_serpentine_left_top():
    assert generate_field_numbers(3, 4, "左上", "serpentine") == [
        [1, 2, 3, 4],
        [8, 7, 6, 5],
        [9, 10, 11, 12],
    ]


def test_generate_field_numbers_row_restart_left_top():
    assert generate_field_numbers(3, 4, "左上", "row_restart") == [
        [1, 2, 3, 4],
        [5, 6, 7, 8],
        [9, 10, 11, 12],
    ]


def test_generate_field_numbers_serpentine_right_top():
    assert generate_field_numbers(3, 4, "右上", "serpentine") == [
        [4, 3, 2, 1],
        [5, 6, 7, 8],
        [12, 11, 10, 9],
    ]


def test_generate_field_numbers_row_restart_right_top():
    assert generate_field_numbers(3, 4, "右上", "row_restart") == [
        [4, 3, 2, 1],
        [8, 7, 6, 5],
        [12, 11, 10, 9],
    ]


@pytest.mark.parametrize("corner", ["左上", "右上", "左下", "右下"])
def test_generate_field_numbers_four_corners_cover_capacity(corner):
    matrix = generate_field_numbers(4, 5, corner, "serpentine")
    values = sorted(value for row in matrix for value in row)
    assert values == list(range(1, 21))


def test_pass_virtual_columns_left_side_four_ports():
    assert pass_virtual_columns(10, "left", 3, 4) == [8, 9, 10, 11]


def test_pass_virtual_columns_right_side_four_ports():
    assert pass_virtual_columns(10, "right", 3, 4) == [1, 0, -1, -2]


def test_generate_machine_numbers_two_ports_even_width_left_top():
    assert generate_machine_numbers(3, 4, "左上", 2) == [
        ["1-2-1", "1-1-1", "2-1-3", "2-2-3"],
        ["1-2-2", "1-1-2", "2-1-2", "2-2-2"],
        ["1-2-3", "1-1-3", "2-1-1", "2-2-1"],
    ]


def test_generate_machine_numbers_two_ports_odd_width_uses_virtual_column():
    matrix = generate_machine_numbers(3, 5, "左上", 2)
    assert all(cell for row in matrix for cell in row)
    assert [row[4] for row in matrix] == ["3-2-1", "3-2-2", "3-2-3"]


def test_generate_machine_numbers_four_ports_non_divisible_width():
    matrix = generate_machine_numbers(3, 10, "左上", 4)
    assert all(cell for row in matrix for cell in row)
    assert matrix[0][8] == "3-4-1"
    assert matrix[0][9] == "3-3-1"
    ports = [parse_machine_id(cell)[1] for row in matrix for cell in row]
    assert set(ports) <= {1, 2, 3, 4}


def test_generate_machine_numbers_rejects_invalid_port_count():
    with pytest.raises(ValueError, match="port_count"):
        generate_machine_numbers(3, 4, "左上", 3)


def test_build_master_layout_table_has_required_fields_and_parsed_machine_id():
    field_matrix = generate_field_numbers(2, 3, normalize_corner("左上"), "serpentine")
    machine_matrix = generate_machine_numbers(2, 3, normalize_corner("左上"), 2)

    table = build_master_layout_table(field_matrix, machine_matrix)

    assert list(table.columns) == [
        "row_index",
        "col_index",
        "excel_row",
        "excel_col",
        "field_id",
        "pass_id",
        "port_id",
        "within_pass_id",
        "machine_id",
        "material_original_index",
        "material_id",
        "material_name",
        "material_group",
        "tester",
        "status",
        "note",
    ]
    assert len(table) == 6
    first = table.iloc[0].to_dict()
    assert first["row_index"] == 0
    assert first["col_index"] == 0
    assert first["excel_row"] == 1
    assert first["excel_col"] == 1
    assert first["field_id"] == 1
    assert first["machine_id"] == "1-2-1"
    assert first["pass_id"] == 1
    assert first["port_id"] == 2
    assert first["within_pass_id"] == 1
    assert first["status"] == "normal"
