"""Recheck a saved real-map baseline without modifying historical evidence.

Run with the project Python, --baseline <sqlite> --output <new directory>.
The raw image remains local and is never embedded in this source repository.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import time

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtGui import QFontDatabase
from shapely import from_wkt, affinity
from shapely.geometry import box
from openpyxl import load_workbook

from machine_sow import __version__
from machine_sow.planning.models import Project
from machine_sow.planning.geometry import generate_layout,apply_layout,validate_regions
from machine_sow.planning.sowing import generate_plan_from_layout
from machine_sow.planning.store import ProjectStore,checksum,_asset_path
from machine_sow.planning.export import export_workbook,export_coordinates
from machine_sow.planning.app import MainWindow
from machine_sow.planning.platform_ui import ui_font


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    checks=[];timings={}
    def check(name,condition,details=None):
        checks.append({'name':name,'passed':bool(condition),'details':details})
        if not condition:raise AssertionError(name)
    def timed(name,fn):
        start=time.perf_counter();result=fn();timings[name]=round(time.perf_counter()-start,3);return result
    baseline=args.baseline.resolve();before=checksum(baseline)
    with closing(sqlite3.connect(f'{baseline.as_uri()}?mode=ro',uri=True)) as db:
        data=json.loads(db.execute('SELECT data FROM project WHERE id=1').fetchone()[0])
    for ref in ([data['image']] if data.get('image') else [])+data['sources']:
        resolved = _asset_path(ref['path'], baseline.parent)
        if resolved is not None:
            ref['path'] = str(resolved)
    p=Project.from_dict(data);original=p.clone();events=generate_plan_from_layout(p)
    check('基线数量',len(p.all_plots())==514 and sum(len(x.row_lines) for x in p.all_plots())==1271 and len(events)==1514)
    check('缺种空口守恒',Counter(e['状态'] for e in events)=={'播种':1265,'缺种/预留':6,'空口':243})
    check('材料守恒',sum(x.material is not None for x in p.all_plots())==512 and len(p.unassigned)==2)
    for region in list(p.regions):
        result,changes=timed('recalculate_'+region.name,lambda:generate_layout(p,region.uid))
        check('重算保持小区身份 '+region.name,changes['added']==changes['removed']==0)
        check('重算保持几何材料 '+region.name,[x.__dict__ for x in result.plots]==[x.__dict__ for x in region.plots])
        apply_layout(p,result,changes)
    def without_revision(rows):
        return [{k:v for k,v in row.items() if k!='布局版本'} for row in rows]
    check('重算保持全部装种事件',without_revision(events)==without_revision(generate_plan_from_layout(p)))
    check('冻结后重算建立新版本',p.revision==original.revision+(1 if original.published else 0))
    locked=p.clone();locked.regions[1].locked=True;b_before=locked.regions[1].__dict__.copy()
    locked.regions[0].parameters.row_length=6
    a,delta=generate_layout(locked,locked.regions[0].uid);apply_layout(locked,a,delta)
    check('A变更不影响锁定B',locked.regions[1].__dict__==b_before)
    def rotated(x0,y0,x1,y1):
        return affinity.translate(affinity.rotate(box(x0,y0,x1,y1),27,origin=(0,0)),341420,4589700)
    road=rotated(-1,-28,1,28);shared=original.clone();shared.exclusions[0]['geometry']=road.wkt
    validate_regions(shared)
    check('原共边道路不内缩即通过',0<road.difference(from_wkt(shared.boundary)).area<1e-8)
    app=QApplication.instance() or QApplication([])
    for font in ['C:/Windows/Fonts/msyh.ttc','C:/Windows/Fonts/arial.ttf']:
        if Path(font).exists():QFontDatabase.addApplicationFont(font)
    app.setFont(ui_font(10));app.setStyle("Fusion")
    w=MainWindow();w.project=p;w.selected_uid=p.regions[0].uid
    w.sync_image();w.refresh(True)
    for section in (w.workflow.step_field, w.workflow.step_params, w.workflow.step_material, w.workflow.step_export):
        section.expand(True)
    for width,height in [(1440,920),(1280,800)]:
        w.resize(width,height);w.show();app.processEvents()
        scroll=w.parameter_scroll
        check(f'{width}x{height} 面板宽度',scroll.widget().width()<=scroll.viewport().width(),{'viewport':scroll.viewport().width(),'content':scroll.widget().width()})
        buttons=[b for b in scroll.findChildren(QPushButton) if b.isVisibleTo(scroll)]
        check(f'{width}x{height} 所有按钮水平可见',bool(buttons) and scroll.horizontalScrollBar().maximum()==0 and
              all(0<=b.mapTo(scroll.widget(),b.rect().center()).x()<scroll.viewport().width() for b in buttons))
        w.grab().save(str(out/f'source-window-{width}x{height}.png'))
    check('计算CRS不被显示摘要改变',p.crs==original.crs)
    timed('render_map',lambda:w.render_map(out/'规划图.png',out/'规划图.pdf'))
    timed('export_workbook',lambda:export_workbook(p,out/'分区_机播方案.xlsx'))
    export_coordinates(p,out/'小区坐标.csv')
    wb=load_workbook(out/'分区_机播方案.xlsx',read_only=True,data_only=True)
    check('九张工作表',len(wb.sheetnames)==9)
    check('装种表记录数',wb['机播装种顺序'].max_row==1515)
    check('完整CRS导出',next(wb['项目说明'].iter_rows(min_row=2,values_only=True))[4]==original.crs)
    wb.close()
    project_path=out/'真实地图修复验收.sqlite'
    with ProjectStore(project_path) as store:
        timed('save_with_attachments',lambda:store.save(p))
        restored=store.load()
        check('保存回读身份材料坐标',[x.__dict__ for x in restored.all_plots()]==[x.__dict__ for x in p.all_plots()])
        check('保存回读CRS',restored.crs==original.crs)
    check('历史工程未修改',checksum(baseline)==before)
    check('底图校验一致',timed('image_checksum',lambda:checksum(Path(original.image['path'])))==original.image['sha256'])
    w.dirty=False;w.pending=False;w.close();app.processEvents()
    report={'result':'PASS','version':__version__,'baseline':str(baseline),'checks':checks,'timings_s':timings,'counts':{'plots':514,'rows':1271,'events':1514},'project':str(project_path),'source_crs':original.crs,'screenshot_kind':'source Qt, not packaged EXE'}
    (out/'acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'result':'PASS','checks':len(checks),'timings_s':timings,'output':str(out)},ensure_ascii=False))


if __name__=='__main__':main()
