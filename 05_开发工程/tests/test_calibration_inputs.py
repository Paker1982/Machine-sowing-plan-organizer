"""Input handling for local distance and control-point calibration."""

from pathlib import Path

import pytest

from machine_sow.planning.imagery import (
    calibrate_control_points,
    calibrate_distance,
    parse_control_points,
)


def test_calibration_replacement_clears_residuals_and_distance():
    ref = {"path": "base.png"}
    points = [[0, 0, 0, 20], [100, 0, 20, 20], [0, 100, 0, 0]]
    control = calibrate_control_points(ref, points, None)
    local = calibrate_distance(control, (0, 0), (10, 0), 5, 0)
    assert not {"control_crs", "rmse_m", "residuals_m"}.intersection(local)
    updated = calibrate_control_points(local, points, None)
    assert not {"distance_m", "direction_deg"}.intersection(updated)
    assert updated == control and ref == {"path": "base.png"}


def test_example_points_and_headerless_table():
    fixture = Path(__file__).resolve().parents[1] / "docs/user-guide/示例文件/控制点_练习图.csv"
    text = fixture.read_text(encoding="utf-8-sig")
    points = parse_control_points(text)
    assert len(points) == 4
    assert parse_control_points(text.split("\n", 1)[1]) == points
    assert calibrate_control_points({}, points, None)["rmse_m"] < 1e-8


@pytest.mark.parametrize("bad", ["x,0,10,10", ",0,10,10", "0,0,10", "0,1,2,3,4"])
def test_corrupt_first_point_cannot_be_treated_as_header(bad):
    with pytest.raises(ValueError, match="第 1 行"):
        parse_control_points(bad + "\n0,0,0,12\n1000,0,20,12\n0,600,0,0")


def test_invalid_latitude_after_projection_is_reported():
    points = [[0, 0, 110, 30], [100, 0, 111, 30], [0, 100, 110, 91]]
    with pytest.raises(ValueError, match="坐标无效"):
        calibrate_control_points({}, points, "EPSG:4326")
