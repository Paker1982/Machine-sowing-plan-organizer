"""Reproducible multi-site trial plans on existing, numbered field plots."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass

from .material_matching import validate_mapping
from .materials import allocate, apply_allocation
from .models import Project, uid

ALGORITHM = "sha256-order-v1"


@dataclass
class TrialPreview:
    project: Project
    event: dict


def _digest(*values) -> str:
    data = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _treatments(source, name_column, id_column):
    validate_mapping(source["columns"], name_column, id_column)
    treatments = {}
    identifiers = {}
    for row in source["rows"]:
        number = row["source_row"]
        if number in treatments or row["source_uid"] != source["uid"]:
            raise ValueError("材料来源或原表行号有误，请重新选择材料表。")
        fields = row["fields"]
        key = fields[id_column or name_column].strip()
        if not key:
            raise ValueError(f"原表第 {number} 行的“{id_column or name_column}”为空，请补齐。")
        if key in identifiers:
            raise ValueError(
                f"原表第 {identifiers[key]}、{number} 行的“{id_column or name_column}”重复。"
                "每种材料只列一次，重名材料请选择唯一的 ID 列。"
            )
        identifiers[key] = number
        # Import UUIDs and absolute file paths change on a second computer.
        # Keep the original record link as well as a stable, file-independent key.
        stable_id = _digest(source["sheet"], number, fields)
        treatments[number] = (row, stable_id)
    if len(treatments) < 2:
        raise ValueError("田间试验设计至少需要两份不同的材料。")
    return treatments


def _validate_sites(project, sites, required, missing_by_site, treatments):
    if not sites:
        raise ValueError("请至少选择一个试验地点。")
    if not project.scale_ready:
        raise ValueError("请先标定尺度并排列小区。")
    if missing_by_site.keys() - sites.keys():
        raise ValueError("缺种记录包含未选择的分区。")
    regions = {region.uid: region for region in project.regions}
    selected = {}
    # A site name is part of the randomization key even across separate edits.
    seen = {site["site"].casefold() for region, _, site in active_sites(project) if region.uid not in sites}
    for key, label in sites.items():
        region = regions.get(key)
        if region is None:
            raise ValueError("所选分区不存在，请重新选择。")
        if region.locked:
            raise ValueError(f"分区 {region.name} 已锁定，请先解锁。")
        if region.stale or not region.plots:
            raise ValueError(f"请先排列分区 {region.name}，再进行试验设计。")
        site = unicodedata.normalize("NFC", label.strip())
        if not site or site.casefold() in seen:
            raise ValueError("地点名称不能为空或重复，请同时核对其他分区已经使用的地点名。")
        if len(region.plots) < required:
            raise ValueError(
                f"{site} 需要 {required} 个小区，现有 {len(region.plots)} 个。缺种也保留位置。"
            )
        missing = set(missing_by_site.get(key, ()))
        if missing - treatments.keys() or len(missing) == len(treatments):
            raise ValueError(f"{site} 缺种行号无效或全部缺种，请核对材料。")
        seen.add(site.casefold())
        selected[key] = (region, site, missing)
    return selected


def _arrange(treatments, controls, site, replicate, seed):
    fixed = {position: number for number, position in controls.items()}
    # A separate deterministic permutation per site and replicate. Neither a
    # missing treatment nor the order of selecting sites changes the draw.
    free = iter(
        sorted(
            treatments.keys() - controls.keys(),
            key=lambda n: (_digest(ALGORITHM, seed, site, replicate, treatments[n][1]), n),
        )
    )
    for position in range(1, len(treatments) + 1):
        yield position, fixed[position] if position in fixed else next(free)


def preview_trial_design(
    project: Project,
    source: dict,
    *,
    sites: dict[str, str],
    name_column: str,
    id_column: str = "",
    replicates: int = 2,
    seed: int = 2026,
    controls: dict[int, int] | None = None,
    missing_by_site: dict[str, set[int]] | None = None,
) -> TrialPreview:
    """Return a complete candidate. No edits occur on cancellation or failed validation.

    Controls map source row numbers to fixed one-based positions in every
    replicate. Missing treatments retain those same positions as unplanted plots.
    """
    if type(replicates) is not int or replicates < 1:
        raise ValueError("重复数必须为正整数。")
    if type(seed) is not int or not 0 <= seed <= 2_147_483_647:
        raise ValueError("随机种子必须是 0 至 2147483647 的整数。")
    controls = controls or {}
    treatments = _treatments(source, name_column, id_column)
    size = len(treatments)
    if controls.keys() - treatments.keys() or any(
        type(pos) is not int or not 1 <= pos <= size for pos in controls.values()
    ):
        raise ValueError(f"对照须来自原表，固定位置必须是 1 至 {size} 的整数。")
    if len(set(controls.values())) != len(controls):
        raise ValueError("各固定对照的位置不能重复。")
    if len(controls) == size:
        raise ValueError("不能把全部材料设为固定对照。")
    required = size * replicates
    selected = _validate_sites(project, sites, required, missing_by_site or {}, treatments)
    design = {
        "design_uid": uid(),
        "method": "区组随机排列（固定对照）" if controls else "随机完全区组",
        "algorithm": ALGORITHM,
        "seed": seed,
        "replicates": replicates,
        "treatment_count": size,
    }
    event = {
        "event": "trial_design",
        **design,
        "source_uid": source["uid"],
        "controls": {str(n): pos for n, pos in controls.items()},
        "sites": [],
    }
    candidate = project.clone()
    for region_uid, (region, site, missing) in selected.items():
        ordered = []
        for replicate in range(1, replicates + 1):
            for position, number in _arrange(treatments, controls, site, replicate, seed):
                row, stable_id = treatments[number]
                trial = {
                    **design,
                    "site": site,
                    "replicate": replicate,
                    "position": position,
                    "is_control": number in controls,
                    "missing": number in missing,
                    "source_entry_uid": stable_id,
                    "raw_entry_uid": row["entry_uid"],
                }
                ordered.append({**row, "entry_uid": uid(), "trial": trial})

        allocation = allocate(candidate, region_uid, ordered, source, name_column, id_column)
        if allocation["unassigned"] or len(allocation["assignments"]) != required:
            raise ValueError(f"{site} 未能完整分配试验材料，请核对小区编号。")
        reserved = {}
        prior = {p.uid for p in region.plots if p.material}
        for plot_id, material in list(allocation["assignments"].items()):
            if material["trial"]["missing"]:
                # A reservation is not a seed lot. Sowing, maps and all earlier
                # readers must see an empty plot, not a material named "缺种".
                reserved[plot_id] = allocation["assignments"].pop(plot_id)
        event["sites"].append(
            {
                "region_uid": region_uid,
                "site": site,
                "capacity": len(region.plots),
                "missing_rows": sorted(missing),
                "reserved": deepcopy(reserved),
                "replaced": len(prior.intersection(allocation["assignments"])),
                "cleared": len(prior.difference(allocation["assignments"])),
            }
        )
        apply_allocation(candidate, region_uid, allocation)
        # All selected sites use one physical source and one original-record
        # table. Retain one copy, independent from the expanded plot records.
        batch_source = candidate.sources.pop()

    batch_source.pop("target_region_uid")
    batch_source["target_region_uids"] = list(selected)
    batch_source["trial_design_uid"] = design["design_uid"]
    candidate.sources.append(batch_source)
    candidate.history.append(event)
    return TrialPreview(candidate, event)


def latest_designs(project: Project) -> dict[str, str]:
    """Map each currently designed region to its most recent design ID."""
    latest = {}
    for source in project.sources:
        design = source.get("trial_design_uid")
        for region_uid in source.get("target_region_uids", [source.get("target_region_uid")]):
            if design:
                latest[region_uid] = design
            else:
                latest.pop(region_uid, None)
    return latest


def active_sites(project: Project):
    """Latest design per existing region, including sites with no surviving positions."""
    latest = latest_designs(project)
    if not latest:
        return
    current = {}
    for event in project.history:
        if event.get("event") == "trial_design":
            for site in event["sites"]:
                key = site["region_uid"]
                if latest.get(key) == event["design_uid"]:
                    current[key] = (event, site)
    for region in project.regions:
        if region.uid in current:
            yield region, *current[region.uid]


def iter_trial_records(project: Project) -> Iterator[dict]:
    """Yield active plot records, including explicitly reserved missing treatments.

    A later whole-region replacement retires the old reservations in that
    region only. Removed plots remain in history, never in the current table.
    """
    for region, event, site in active_sites(project):
        reserved = site["reserved"]
        for plot in sorted(region.plots, key=lambda p: p.number):
            material = plot.material or reserved.get(plot.uid)
            if material and material.get("trial", {}).get("design_uid") == event["design_uid"]:
                yield {"region": region, "plot": plot, "material": material}
