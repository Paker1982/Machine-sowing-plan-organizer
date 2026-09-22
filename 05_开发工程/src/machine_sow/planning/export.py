from __future__ import annotations

import csv
from dataclasses import asdict
import json
import os
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from shapely import from_wkt

from .models import Project
from .geometry import statistics
from .sowing import generate_plan_from_layout


def safe_cell(value):
    # Explicit text cells prevent spreadsheet formula interpretation.
    return json.dumps(value,ensure_ascii=False) if isinstance(value,(dict,list)) else value


def export_workbook(project: Project, path: str | Path, cancelled=lambda:False) -> Path:
    events=generate_plan_from_layout(project)
    wb=Workbook(); wb.remove(wb.active)
    params=[{"分区":r.name,**asdict(r.parameters),"投种口数":r.port_count,"机具行距":r.machine_spacing,"编号起点":r.field_start,"编号方式":r.field_mode,"机播起点":r.machine_start,"分块起点":r.block_starts} for r in project.regions]
    metadata=[{"项目":project.name,"项目ID":project.uid,"布局版本":project.revision,"坐标来源":project.coordinate_source,"坐标系":project.crs or "局部米制","单位":"米", "说明":"转场、地头掉头与障碍跨越须现场核对；此文件不是农机导航指令"}]
    plots=[]
    for region in project.regions:
        for p in region.plots:
            center=from_wkt(p.geometry).centroid
            plots.append({"小区ID":p.uid,"分区":region.name,"作业块":p.block,"小区编号":p.number,"空间行":p.grid_row,"空间列":p.grid_col,
                          "中心X_m":center.x,"中心Y_m":center.y,"几何WKT":p.geometry,"材料":p.material.get("name","") if p.material else "",
                          "完整材料记录":p.material,"坐标来源":project.coordinate_source,"坐标系":project.crs or "局部米制","布局版本":project.revision})
    reports=[{"项目":"空口数","值":sum(e["状态"]=="空口" for e in events)},
             {"项目":"缺种/预留行数","值":sum(e["状态"]=="缺种/预留" for e in events)},
             {"项目":"未安排材料记录","值":len(project.unassigned)}]
    raw=[{"来源文件":s["path"],"工作表":s.get("sheet",""),**row} for s in project.sources for row in s.get("rows",[])]
    tables=[("项目说明",metadata),("分区参数",params),("分区统计",statistics(project)["regions"]),("小区坐标与材料",plots),
            ("机播装种顺序",events),("分口装种清单",sorted(events,key=lambda e:(e["分区"],e["作业块"],e["趟数"],e["投种口"],e["本趟序号"]))),
            ("检查报告",reports),("未安排材料",project.unassigned),("原始材料记录",raw)]
    for title,rows in tables:
        ws=wb.create_sheet(title)
        columns=list(dict.fromkeys(k for row in rows for k in row)) or ["无记录"]
        ws.append(columns)
        for index,row in enumerate(rows):
            if index%100==0 and cancelled():
                from .geometry import Cancelled
                raise Cancelled("导出已取消。")
            ws.append([safe_cell(row.get(k)) for k in columns])
            for cell in next(ws.iter_rows(min_row=index+2,max_row=index+2,max_col=len(columns))):
                if isinstance(cell.value,str): cell.data_type="s"
        for cell in ws[1]:
            cell.font=Font(bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="175B58")
        ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
        for cell in ws[1]: ws.column_dimensions[cell.column_letter].width=22
    path=Path(path); pending=path.with_suffix(".partial.xlsx")
    wb.save(pending); os.replace(pending,path)
    return path


def export_coordinates(project: Project,path: str | Path) -> None:
    from .sowing import validate_for_export
    validate_for_export(project)
    rows=[]
    for p in project.all_plots():
        point=from_wkt(p.geometry).centroid
        rows.append({"project_uid":project.uid,"layout_revision":project.revision,"plot_uid":p.uid,"plot_no":p.number,
                     "region_uid":p.region_uid,"x_m":point.x,"y_m":point.y,"geometry_wkt":p.geometry,
                     "crs":project.crs or "LOCAL_METRE","coordinate_source":project.coordinate_source,"unit":"m"})
    with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
