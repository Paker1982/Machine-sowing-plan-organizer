"""One view of active trial positions for the desktop and the optional workbook sheet."""

from __future__ import annotations

from .models import Project
from .trial_design import active_sites, iter_trial_records


def _labels(trial):
    return {
        "地点": trial["site"],
        "重复": trial["replicate"],
        "区组内位置": trial["position"],
        "对照": "是" if trial["is_control"] else "否",
        "安排状态": "缺种预留" if trial["missing"] else "已分配",
    }


def plot_trial_labels(project: Project) -> tuple[dict, dict]:
    """Show the planned name for a missing entry without marking it as loaded."""
    labels = {}
    for record in iter_trial_records(project):
        trial = record["material"]["trial"]
        row = _labels(trial)
        row["计划材料"] = record["material"]["name"]
        row["计划材料编号"] = record["material"].get("material_id", "")
        labels[record["plot"].uid] = row
    # RecordTable derives its columns from row one, even in mixed projects.
    empty = dict.fromkeys(next(iter(labels.values()), ()), "")
    return labels, empty


def trial_rows(project: Project):
    """Keep stable source identity separate from location and local plot number."""
    for record in iter_trial_records(project):
        region, plot, material = record["region"], record["plot"], record["material"]
        trial = material["trial"]
        yield {
            "分区": region.name,
            "小区编号": plot.number,
            **_labels(trial),
            "计划材料编号": material.get("material_id", ""),
            "计划材料": material["name"],
            "原表行号": material["source_row"],
            "随机种子": trial["seed"],
            "重复总数": trial["replicates"],
            "试验条目ID": trial["source_entry_uid"],
            "装种条目ID": "" if trial["missing"] else material["entry_uid"],
            "小区ID": plot.uid,
            "分区ID": region.uid,
            "设计ID": trial["design_uid"],
            "设计方法": trial["method"],
            "随机算法": trial["algorithm"],
            "布局版本": project.revision,
        }


def trial_checks(project: Project, rows: list[dict]):
    """Count each planned replicate, including those lost entirely during a re-layout."""
    from collections import Counter, defaultdict

    counts = defaultdict(Counter)
    for row in rows:
        key = (row["分区ID"], row["设计ID"], row["重复"])
        count = counts[key]
        count["positions"] += 1
        count["controls"] += row["对照"] == "是"
        count["missing"] += row["安排状态"] == "缺种预留"

    for region, event, site in active_sites(project):
        for rep in range(1, event["replicates"] + 1):
            count = counts[region.uid, event["design_uid"], rep]
            expected = event["treatment_count"]
            note = "，位置不全，请重新设计" if count["positions"] != expected else ""
            yield {
                "项目": f"{region.name} / {site['site']} / 重复 {rep}",
                "值": (
                    f"位置 {count['positions']}/{expected}，其中固定对照 {count['controls']}，"
                    f"缺种预留 {count['missing']}{note}"
                ),
            }


def incomplete_sites(project: Project) -> list[str]:
    """Warn before freezing when a layout no longer covers all design positions."""
    result = []
    for region, event, site in active_sites(project):
        expected = event["replicates"] * event["treatment_count"]
        actual = 0
        for plot in region.plots:
            material = plot.material or site["reserved"].get(plot.uid)
            if material and material.get("trial", {}).get("design_uid") == event["design_uid"]:
                actual += 1
        if actual != expected:
            result.append(f"{site['site']}（{actual}/{expected}）")
    return result
