"""Check files made through the real Windows EXE, without editing the project."""
from pathlib import Path
import hashlib
import json
import sqlite3
import tempfile
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / '03_试运行报告/完整复测_20260916'


def read_project(path):
    with sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        return json.loads(db.execute('SELECT data FROM project WHERE id=1').fetchone()[0])


def verify():
    path=OUT/'交互工程/矩形实机验收.sqlite'
    data=read_project(path)
    plots=[p for r in data['regions'] for p in r['plots']]
    assert len(plots)==40
    assert sum(len(p['row_lines']) for p in plots)==80
    assert len(data['unassigned'])==2
    assert {p['material']['material_id'] for p in plots}=={f'{i:06d}' for i in range(1,41)}
    assert all(p['material']['fields']['备注']=='保留自定义字段' for p in plots)
    checks=[]
    for folder in sorted((OUT/'导出结果').glob('机播结果_*')):
        if not (folder/'导出完成.txt').exists():continue
        snapshot=json.loads((folder/'项目快照.json').read_text(encoding='utf-8'))
        other=[p for r in snapshot['regions'] for p in r['plots']]
        assert [(p['uid'],p['material'],p['geometry'],p['row_lines']) for p in plots]==[(p['uid'],p['material'],p['geometry'],p['row_lines']) for p in other]
        wb=load_workbook(folder/'分区_机播方案.xlsx',read_only=True)
        assert len(wb.sheetnames)==9
        sheets={ws.title:ws.max_row-1 for ws in wb}
        wb.close()
        assert (folder/'规划图.png').stat().st_size>10000
        assert (folder/'规划图.pdf').read_bytes().startswith(b'%PDF')
        checks.append({'folder':str(folder.relative_to(ROOT)),'sheets':sheets})
    baseline=read_project(ROOT/'03_试运行报告/演示工程/A双行_B四行_试运行2.sqlite')
    changed_path=OUT/'AB交互工程/A双行_B四行_试运行2.sqlite'
    changed=read_project(changed_path)
    assert changed['regions'][1]==baseline['regions'][1], '锁定 B 区全部数据必须原样保留'
    assert len(changed['regions'][0]['plots'])==30
    assert len(changed['regions'][1]['plots'])==24
    assert len(changed['unassigned'])==42
    assert changed['revision']==2 and not changed['published']
    assert not any(p['material'] for p in changed['regions'][0]['plots'])
    with sqlite3.connect(f'{changed_path.as_uri()}?mode=ro',uri=True) as db:
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        snapshot_count=db.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0]
        assert snapshot_count>=1
    # Compare all legacy cells against the unchanged core contract, excluding
    # only the intentionally different generation timestamp.
    from machine_sow.plan import generate_plan
    from machine_sow.excel_io import save_workbook
    actual=load_workbook(OUT/'导出结果/原矩形_实机验收.xlsx',read_only=True)
    params=dict(actual['参数说明'].values)
    expected_result=generate_plan(length=3,width=5,field_start=params['田间编号起点'],
                                 machine_start=params['机播起点'],port_count=2)
    with tempfile.TemporaryDirectory() as temp:
        expected=load_workbook(save_workbook(expected_result,Path(temp)/'expected.xlsx'),read_only=True)
        assert actual.sheetnames==expected.sheetnames
        compared=0
        for name in actual.sheetnames:
            a=list(actual[name].values);b=list(expected[name].values)
            if name=='参数说明':
                a=[row for row in a if row[0]!='生成时间']
                b=[row for row in b if row[0]!='生成时间']
            assert a==b, f'旧模块输出不一致: {name}'
            compared+=sum(len(row) for row in a)
        expected.close()
    actual.close()
    report={'plots':40,'rows':80,'assigned':40,'unassigned':2,'leading_zero_and_custom_fields':True,
            'exports':checks,'ab':{'a_plots':30,'b_plots':24,'b_entire_region_unchanged':True,
            'unassigned':42,'revision':2,'frozen_snapshots_retained':snapshot_count},
            'legacy':{'sheets':9,'compared_cells':compared,'only_ignored_field':'生成时间'},'result':'PASS'}
    (OUT/'交互产物核验.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':verify()
