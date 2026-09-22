from __future__ import annotations

import math
from shapely import from_wkt

from ..core import generate_machine_numbers, parse_machine_id, pass_virtual_columns, normalize_corner, row_sequence
from .geometry import validate_regions
from .models import Project


def validate_for_export(project: Project) -> None:
    if not project.scale_ready:
        raise ValueError("请先完成尺度标定。")
    validate_regions(project)
    if project.import_state=="failed":
        raise ValueError("材料导入失败尚未处理：请重新导入，或明确撤回本次失败导入。")
    if not project.all_plots():
        raise ValueError("尚未生成小区。")
    for r in project.regions:
        if r.stale: raise ValueError(f"分区 {r.name} 参数已修改，请先重算。")
        if r.port_count not in (2,4): raise ValueError("仅支持双口和四口。")
        if not math.isfinite(r.machine_spacing) or not math.isclose(r.machine_spacing,r.parameters.row_spacing,abs_tol=1e-6):
            raise ValueError(f"分区 {r.name} 的机具行距必须与种植行距一致。")
        if r.parameters.side_gap and r.plots:
            # Blocks with lateral aisles are handled independently by each plot column.
            pass


def generate_plan_from_layout(project: Project) -> list[dict]:
    validate_for_export(project)
    events=[]
    for region in project.regions:
        n=region.parameters.rows_per_plot
        groups={}
        for plot in region.plots:
            key=(plot.block,plot.grid_col if region.parameters.side_gap else None)
            groups.setdefault(key,[]).append(plot)
        for group,plots in sorted(groups.items()):
            block=group[0]
            block_name=f"{block}"+(f".列{group[1]+1}" if group[1] is not None else "")
            rmin,rmax=min(p.grid_row for p in plots),max(p.grid_row for p in plots)
            cmin,cmax=min(p.grid_col for p in plots),max(p.grid_col for p in plots)
            length,width=rmax-rmin+1,(cmax-cmin+1)*n
            matrix=generate_machine_numbers(length,width,region.block_starts.get(block_name,region.machine_start),region.port_count)
            by_cell={(p.grid_row-rmin,(p.grid_col-cmin)*n+k):(p,k) for p in plots for k in range(n)}
            start=normalize_corner(region.block_starts.get(block_name,region.machine_start))
            passes=math.ceil(width/region.port_count)
            for pass_id in range(1,passes+1):
                virtual=pass_virtual_columns(width,start[1],pass_id,region.port_count)
                forward=(start[0]=="top") == ((pass_id-1)%2==0)
                port_map={col:i+1 for i,col in enumerate(sorted(virtual,reverse=forward))}
                for within,row in enumerate(row_sequence(length,start[0],pass_id-1),start=1):
                    for col in virtual:
                        found=by_cell.get((row,col))
                        p,k=found if found else (None,None)
                        material=p.material if p else None
                        status="播种" if material else ("缺种/预留" if p else "空口")
                        line=p.row_lines[k] if p else None
                        if line and not forward: line=list(reversed(line))
                        center=from_wkt(p.geometry).centroid if p else None
                        port=port_map[col]
                        events.append({"项目ID":project.uid,"布局版本":project.revision,"分区ID":region.uid,"分区":region.name,
                                       "作业块":block_name,"小区ID":p.uid if p else "","小区编号":p.number if p else "",
                                       "小区内行号":k+1 if p else "","趟数":pass_id,"投种口":port,"本趟序号":within,
                                       "机播编号":f"{region.name}/{block_name}/{pass_id}-{port}-{within}",
                                       "材料":material["name"] if material else "","材料ID":material.get("material_id","") if material else "",
                                       "条目ID":material["entry_uid"] if material else "","状态":status,
                                       "起点X_m":line[0][0] if line else None,"起点Y_m":line[0][1] if line else None,
                                       "终点X_m":line[1][0] if line else None,"终点Y_m":line[1][1] if line else None,
                                       "中心X_m":center.x if center else None,"中心Y_m":center.y if center else None})
    return sorted(events,key=lambda e:(next(i for i,r in enumerate(project.regions) if r.uid==e["分区ID"]),e["作业块"],e["趟数"],e["本趟序号"],e["投种口"]))
