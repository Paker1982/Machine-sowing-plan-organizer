from __future__ import annotations

import csv
import math
import warnings
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from pyproj import CRS, Transformer
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window


def crs_label(definition: str | None) -> str:
    """Bounded display only: never replace the stored computational definition."""
    if not definition:
        return "局部米制坐标"
    try:
        crs = CRS.from_user_input(definition)
    except (ValueError, RuntimeError):
        return "自定义坐标系（完整定义见详情）"
    base = crs.source_crs if crs.is_bound else crs
    authority = base.to_authority(min_confidence=100)
    code = ":".join(authority) if authority else "自定义坐标系"
    name = base.name if base.name and base.name != "unknown" else ""
    if len(name) > 80:
        name = name[:77] + "…"
    label = code + (" · " + name if name else "")
    if crs.is_bound:
        label += "（含基准转换）"
    return label


def metric_crs(source_crs, x: float, y: float) -> str:
    crs = CRS.from_user_input(source_crs)
    if crs.is_projected and all(abs(a.unit_conversion_factor - 1) < 1e-10 for a in crs.axis_info[:2]):
        return crs.to_string()
    lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(x, y)
    if not (-80 <= lat <= 84 and -180 <= lon <= 180):
        raise ValueError("此底图不适用自动 UTM 米制投影，请先转换为当地米制投影影像。")
    zone = min(60, max(1, int((lon + 180) / 6) + 1))
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def inspect_image(path: str) -> dict:
    from .store import checksum

    digest = checksum(Path(path))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(path) as ds:
            result = {
                "path": str(Path(path).resolve()),
                "sha256": digest,
                "width": ds.width,
                "height": ds.height,
                "transform": [1, 0, 0, 0, -1, 0],
                "source_crs": None,
                "working_crs": None,
                "control_points": [],
                "calibration": None,
            }
            if ds.crs:
                working = metric_crs(
                    ds.crs, (ds.bounds.left + ds.bounds.right) / 2, (ds.bounds.bottom + ds.bounds.top) / 2
                )
                result.update(
                    source_crs=ds.crs.to_string(),
                    working_crs=working,
                    calibration="GeoTIFF 地理元数据（绝对精度未核验）",
                )
                with WarpedVRT(ds, crs=working) as vrt:
                    result.update(width=vrt.width, height=vrt.height, transform=list(vrt.transform)[:6])
            return result


def read_preview(
    reference: dict, bounds: tuple | None = None, max_size: int = 2048
) -> tuple[np.ndarray, list[float]]:
    """Return a bounded-size RGB/RGBA window plus pixel-to-project affine, never a full-resolution image."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(reference["path"]) as source:
            if reference.get("source_crs"):
                with WarpedVRT(source, crs=reference["working_crs"]) as ds:
                    return _read(ds, Affine(*reference["transform"]), bounds, max_size)
            return _read(source, Affine(*reference["transform"]), bounds, max_size)


def _read(ds, transform: Affine, bounds, max_size):
    window = Window(0, 0, ds.width, ds.height)
    if bounds:
        inverse = ~transform
        pts = [inverse * (x, y) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        left, top = max(0, math.floor(min(p[0] for p in pts))), max(0, math.floor(min(p[1] for p in pts)))
        right, bottom = (
            min(ds.width, math.ceil(max(p[0] for p in pts))),
            min(ds.height, math.ceil(max(p[1] for p in pts))),
        )
        if right <= left or bottom <= top:
            raise ValueError("当前视图不在影像范围内。")
        window = Window(left, top, right - left, bottom - top)
    ratio = min(1, max_size / max(window.width, window.height))
    width, height = max(1, int(window.width * ratio)), max(1, int(window.height * ratio))
    bands = [1, 2, 3] if ds.count >= 3 else [1]
    arr = ds.read(
        bands,
        window=window,
        out_shape=(len(bands), height, width),
        resampling=Resampling.bilinear,
        masked=True,
    )
    mask = np.any(np.ma.getmaskarray(arr), axis=0)
    raw = arr.filled(0)
    if raw.dtype != np.uint8:
        raw = raw.astype(float)
        # Fixed dataset dtype range avoids per-window colour jumps.
        if np.issubdtype(np.dtype(ds.dtypes[0]), np.integer):
            info = np.iinfo(ds.dtypes[0])
            raw = (raw - info.min) / (info.max - info.min) * 255
        else:
            raw = np.clip(raw, 0, 1) * 255
        raw = np.nan_to_num(raw).clip(0, 255).astype(np.uint8)
    if len(bands) == 1:
        raw = np.repeat(raw, 3, axis=0)
    rgba = np.dstack([np.moveaxis(raw, 0, -1), np.where(mask, 0, 255).astype(np.uint8)])
    affine = (
        transform
        * Affine.translation(window.col_off, window.row_off)
        * Affine.scale(window.width / width, window.height / height)
    )
    return np.ascontiguousarray(rgba), list(affine)[:6]


def image_polygon(reference: dict):
    from shapely.geometry import Polygon

    t = Affine(*reference["transform"])
    w, h = reference["width"], reference["height"]
    return Polygon([t * (0, 0), t * (w, 0), t * (w, h), t * (0, h)])


def _reset_calibration(reference: dict) -> dict:
    # Both methods replace the transform. Old quality metrics no longer apply.
    stale = {"distance_m", "direction_deg", "control_crs", "residuals_m", "rmse_m"}
    return {key: value for key, value in reference.items() if key not in stale}


def calibrate_distance(reference: dict, first: tuple, second: tuple, distance: float, angle: float) -> dict:
    """Image pixel point pair mapped to length and direction in a local metre frame."""
    if not all(math.isfinite(v) for v in (*first, *second, distance, angle)) or distance <= 0:
        raise ValueError("距离必须为大于 0 的有限数值。")
    dx, dy = second[0] - first[0], second[1] - first[1]
    pixels = math.hypot(dx, dy)
    if pixels < 1e-9:
        raise ValueError("两个标定点不能重合。")
    scale = distance / pixels
    theta = math.radians(angle) - math.atan2(-dy, dx)
    a, b = scale * math.cos(theta), scale * math.sin(theta)
    d, e = scale * math.sin(theta), -scale * math.cos(theta)
    return {
        **_reset_calibration(reference),
        "transform": [a, b, -a * first[0] - b * first[1], d, e, -d * first[0] - e * first[1]],
        "source_crs": None,
        "working_crs": None,
        "calibration": "两点局部尺度估算；全图畸变未核验",
        "control_points": [list(first), list(second)],
        "distance_m": distance,
        "direction_deg": angle,
    }


def parse_control_points(text: str) -> list[list[float]]:
    """Permit a header, but never silently discard a partially numeric first point."""
    points = []
    first = True
    for line, fields in enumerate(csv.reader(text.splitlines(), strict=True), 1):
        if not any(item.strip() for item in fields):
            continue
        if len(fields) != 4:
            raise ValueError(f"控制点第 {line} 行应有 4 列。")
        numbers = []
        for item in fields:
            try:
                numbers.append(float(item))
            except ValueError:
                pass
        if len(numbers) == 4:
            points.append(numbers)
        elif not first or numbers or not all(item.strip() for item in fields):
            raise ValueError(f"控制点第 {line} 行含有无效数字。")
        first = False
    return points


def calibrate_control_points(reference: dict, points: list, target_crs: str | None) -> dict:
    data = np.asarray(points, dtype=float)
    if data.ndim != 2 or data.shape[1] != 4 or data.shape[0] < 3 or not np.isfinite(data).all():
        raise ValueError("至少提供三组像素 x,y 和目标 X,Y，所有值须为有限数值。")
    targets = data[:, 2:].copy()
    working = None
    if target_crs:
        working = metric_crs(target_crs, *targets.mean(axis=0))
        transform = Transformer.from_crs(target_crs, working, always_xy=True)
        targets = np.array(transform.transform(targets[:, 0], targets[:, 1])).T
        if not np.isfinite(targets).all():
            raise ValueError("控制点转换后坐标无效，请检查经纬度顺序和目标坐标系。")
    design = np.column_stack([data[:, :2], np.ones(len(data))])
    if (
        np.linalg.matrix_rank(design) < 3
        or np.linalg.matrix_rank(np.column_stack([targets, np.ones(len(data))])) < 3
    ):
        raise ValueError("控制点不能共线。")
    coeff = np.linalg.lstsq(design, targets, rcond=None)[0]
    residual = np.sqrt(np.sum((design @ coeff - targets) ** 2, axis=1))
    affine = [coeff[0, 0], coeff[1, 0], coeff[2, 0], coeff[0, 1], coeff[1, 1], coeff[2, 1]]
    if abs(affine[0] * affine[4] - affine[1] * affine[3]) < 1e-15:
        raise ValueError("控制点导致不可逆变换。")
    return {
        **_reset_calibration(reference),
        "transform": affine,
        "source_crs": None,
        "working_crs": working,
        "control_points": points,
        "control_crs": target_crs,
        "residuals_m": residual.tolist(),
        "rmse_m": float(np.sqrt(np.mean(residual**2))),
        "calibration": "控制点仿射配准；拟合残差不等于独立精度"
        + ("；仅三个点，缺少独立检核" if len(data) == 3 else ""),
    }
