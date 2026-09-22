"""Repeatable native-widget QA; screenshots are labelled as automated Qt evidence."""
from pathlib import Path
import csv
import json
import shutil
import time
import faulthandler
faulthandler.enable()
faulthandler.dump_traceback_later(20, repeat=True)
print('START', flush=True)

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QDialog
from openpyxl import load_workbook
from machine_sow.planning.app import MainWindow
from machine_sow.planning.dialogs import ImportDialog, LegacyDialog
from machine_sow.planning.store import ProjectStore
from machine_sow.excel_io import save_workbook

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / '03_试运行报告'
IMAGES = REPORT / '截图'
DEMO = REPORT / '演示工程'
EXPORTS = REPORT / '导出样例'
for folder in (IMAGES, DEMO, EXPORTS): folder.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setFont(QFont('Microsoft YaHei', 10)); app.setStyle('Fusion')
QMessageBox.question = lambda *a, **kw: QMessageBox.Yes
QMessageBox.information = lambda *a, **kw: QMessageBox.Ok
def fail(*args, **kwargs): raise RuntimeError(str(args[-1]))
QMessageBox.warning = fail
window = MainWindow()
window.setAttribute(Qt.WA_DontShowOnScreen)
window.show(); app.processEvents()
print('WINDOW_READY', flush=True)
shots = []
def capture(widget, name, context):
    app.processEvents(); QTest.qWait(120)
    path = IMAGES / name
    assert widget.grab().save(str(path))
    shots.append({'file': name, 'source': '源码原生Qt自动化界面测试', 'context': context})
def wait_worker():
    limit = time.monotonic()+45
    while window.thread is not None:
        app.processEvents(); QTest.qWait(20)
        assert time.monotonic()<limit, '后台操作超时'

source = REPORT / '测试记录/发布EXE自检/roundtrip.sqlite'
target = DEMO / 'A双行_B四行_试运行2.sqlite'
assert not target.exists(), '演示目标已存在，避免覆盖'
shutil.copy2(source, target)
window.open_path(str(target))
print('OPENED', flush=True)
assert len(window.project.all_plots()) == 64
window.project.regions[1].locked = True
b_before = [(p.uid, p.geometry, p.material) for p in window.project.regions[1].plots]
window.calculate(); wait_worker()
print('CALCULATED', flush=True)
assert len(window.project.regions[0].plots) == 40
assert b_before == [(p.uid, p.geometry, p.material) for p in window.project.regions[1].plots]
capture(window, '02_Qt分区排布.png', '重算A区40个双行小区，锁定B区身份与材料保持')
print('CAPTURED', flush=True)

original_exec = ImportDialog.exec
def accept_import(self):
    self.setAttribute(Qt.WA_DontShowOnScreen)
    self.show(); app.processEvents()
    if not any(s['file']=='03_Qt材料导入.png' for s in shots):
        capture(self, '03_Qt材料导入.png', '42条合成材料，文本编号前导零与自定义列')
    QTimer.singleShot(0, self.accept)
    return original_exec(self)
ImportDialog.exec = accept_import
for index, count in ((0,42),(1,24)):
    window.regions.setCurrentRow(index)
    file = DEMO / f'合成材料_{"A" if index==0 else "B"}.csv'
    with file.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['材料编号','材料名称','试验组','备注'])
        for n in range(1,count+1):writer.writerow([f'{index*100+n:06d}',f'演示材料{index+1}-{n:02d}', '合成示例', '非真实作业材料'])
    QFileDialog.getOpenFileName = lambda *args, p=str(file), **kwargs: (p,'CSV')
    window.import_material()
assert len(window.project.unassigned)==2
assert sum(bool(p.material) for p in window.project.all_plots())==64
assert window.project.regions[0].plots[0].material['material_id'].startswith('000')
window.tabs.setCurrentIndex(1);window.table.selectRow(0)
capture(window,'04_Qt小区材料.png','64小区均有材料，超出的2条保留在未安排列表')
window.preview_events()
assert window.events.rowCount()==176
capture(window,'05_Qt装种顺序.png','64小区展开176条实际种植行，预览机播装种顺序')
assert window.save()
before = [(p.uid,p.geometry,p.material) for p in window.project.all_plots()]
window.store.close();window.store=None
window.open_path(str(target))
assert before == [(p.uid,p.geometry,p.material) for p in window.project.all_plots()]
window.tabs.setCurrentIndex(0)
capture(window,'06_Qt保存重开.png','关闭存储连接后重新打开，身份坐标材料一致')
QFileDialog.getExistingDirectory = lambda *a, **kw: str(EXPORTS)
window.export_results();wait_worker()
completed=list(EXPORTS.glob('*/导出完成.txt'))
assert len(completed)==1
out=completed[0].parent
wb=load_workbook(out/'分区_机播方案.xlsx',read_only=True)
assert len(wb.sheetnames)==9
new_sheets=wb.sheetnames;wb.close()
assert window.project.published
window.store.portable(DEMO/'试运行便携工程.zip')

legacy=LegacyDialog(window);legacy.setAttribute(Qt.WA_DontShowOnScreen)
legacy.length.setValue(3);legacy.width.setValue(5);legacy.show()
assert legacy.generate()
capture(legacy,'07_Qt原机播模块.png','3行5列旧矩形模式，末趟虚拟列沿用原规则')
old=save_workbook(legacy.result,EXPORTS/'原矩形_机播方案.xlsx')
wb=load_workbook(old,read_only=True);assert len(wb.sheetnames)==9
old_sheets=wb.sheetnames;wb.close();legacy.close()
frozen=REPORT/'测试记录/发布EXE自检/native-window.png'
shutil.copy2(frozen,IMAGES/'01_发布EXE自动验收窗口.png')
shots.insert(0,{'file':'01_发布EXE自动验收窗口.png','source':'实际发布EXE内置自检','context':'隐藏原生窗口由EXE自身抓取，本次运行证据'})
record={'result':'PASS','plots':64,'planting_rows':176,'A_plots':40,'A_planting_rows':80,'B_plots':24,'B_planting_rows':96,
        'allocated':64,'unassigned':2,'locked_B_preserved':True,'save_reopen_identity_material_equal':True,
        'new_workbook_sheets':new_sheets,'legacy_workbook_sheets':old_sheets,'export_directory':str(out.relative_to(ROOT)),
        'published':True,'screenshots':shots,'interactive_windows_click_test':'NOT_COMPLETED_APP_APPROVAL_TIMEOUT'}
(REPORT/'测试记录/原生界面自动验收.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
window.dirty=False;window.pending=False;window.close()
print(json.dumps(record,ensure_ascii=False,indent=2))
