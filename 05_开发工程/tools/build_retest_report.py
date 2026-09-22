"""Build the illustrated report from verified real-EXE evidence."""
from pathlib import Path
import json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'03_试运行报告'
PROOF=OUT/'完整复测_20260916'
SHOTS=PROOF/'截图'
perf=json.loads((PROOF/'最终发布EXE自检/self-test.json').read_text(encoding='utf-8'))
audit=json.loads((PROOF/'交互产物核验.json').read_text(encoding='utf-8'))
release=json.loads((PROOF/'最终发布目录核对.json').read_text(encoding='utf-8'))
assert perf['result']==audit['result']==release['result']=='PASS'
assert '308 passed' in (PROOF/'最终修复_完整测试.txt').read_text(encoding='utf-8-sig')

doc=Document();sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=Inches(.65)
sec.left_margin=sec.right_margin=Inches(.65)
sec.header_distance=sec.footer_distance=Inches(.28)
for name,size in [('Normal',11),('Title',23),('Subtitle',11),('Heading 1',17),('Heading 2',13),('Caption',9)]:
    s=doc.styles[name];s.font.name='Microsoft YaHei';s.font.size=Pt(size)
    s.font.color.rgb=RGBColor(0,0,0);s.font.underline=False
    s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'微软雅黑')
    s.paragraph_format.space_after=Pt(7);s.paragraph_format.line_spacing=1.15
    if name=='Subtitle':s.font.italic=False
for style in doc.styles:
    for b in list(style._element.xpath('.//w:pBdr')):b.getparent().remove(b)
sec.header.paragraphs[0].text='Machine_sow  原生桌面全量复测'
sec.header.paragraphs[0].style='Caption'
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
foot.add_run('2026-09-16   |   第 ')
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');foot._p.append(field);foot.add_run(' 页')
for run in foot.runs:run.font.size=Pt(9)

def p(text,style=None):return doc.add_paragraph(text,style)
def page(text):
    h=doc.add_heading(text,1);h.paragraph_format.page_break_before=True
def pic(name,caption,width=7.15):
    para=p('');para.paragraph_format.space_after=Pt(3);para.paragraph_format.keep_with_next=True
    para.add_run().add_picture(str(SHOTS/name),width=Inches(width));p(caption,'Caption')
def table(headers,rows,widths):
    t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for col,w in zip(t.columns,widths):col.width=Inches(w)
    for cell,text in zip(t.rows[0].cells,headers):cell.text=text
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        for cell,text in zip(t.add_row().cells,row):cell.text=str(text)
    for ri,row in enumerate(t.rows):
        for ci,cell in enumerate(row.cells):
            cell.width=Inches(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=cell._tc.get_or_add_tcPr();b=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');b.append(e)
            pr.append(b);m=OxmlElement('w:tcMar')
            for edge,val in [('top','90'),('bottom','90'),('left','100'),('right','100')]:
                e=OxmlElement('w:'+edge);e.set(qn('w:w'),val);e.set(qn('w:type'),'dxa');m.append(e)
            pr.append(m)
            if ri==0:
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E9EFF2');pr.append(shade)
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(2);para.paragraph_format.line_spacing=1.1
                for run in para.runs:run.font.size=Pt(10);run.bold=ri==0
    p('').paragraph_format.space_after=Pt(0)

doc.add_paragraph('原生桌面全量复测报告','Title')
p('V0.3.0 交互修复版   2026年9月16日','Subtitle')
p('本次已重新运行完整测试，并在真实 Windows EXE 中完成排布、材料导入、保存重开和导出操作。308 项测试全部通过。实际操作发现的导出卡住、滚轮误改参数两个问题已修复，并重新打包交付。')
pic('14_最终EXE工程重开.png','图 1  最终发布 EXE 打开已保存工程。标准场景为 40 小区、80 条种植行。',6.9)
table(['验证层次','本次结果'],[
    ['源码全量测试','308 项通过，114.57 秒；包含新增 4 项界面回归测试'],
    ['真实 EXE 操作','完成标准排布、材料、导出、A/B 重排、旧模块和影像读取'],
    ['发布包验证',f"冻结包自检通过；运行目录 {release['files']} 个文件与发布 ZIP 一致"]],[1.65,5.5])
p('本文截图均来自本次真实 EXE 的 Windows 窗口操作。测试材料、A/B 工程和影像为合成数据；本报告不将自动测试或合成坐标验证写成真实田间精度验收。')

page('标准排布与材料导入')
p('在 20×10 米矩形内，设置行长 5 米、行距 0.5 米、每小区 2 行且无额外间隔。软件得到 40 小区、80 种植行，与手算一致。随后读取 42 条合成材料记录。')
pic('02_EXE材料预览前导零.png','图 2  EXE 中的材料列映射预览。文本编号保留前导零，自定义列可见。')
table(['核对项','实际结果'],[
    ['已安排与超量','40 条分配到小区；2 条保留待安排'],
    ['文本编号','已安排编号为 000001 至 000040，未丢失前导零'],
    ['原始字段','批次、备注等字段保留；源文件和列映射随工程保存'],
    ['导出关联','小区身份、几何、种植行及材料与工程快照一致']],[1.6,5.55])
p('材料导入、关闭后重开以及发布版导出的文件均已读取核验。工程使用中文目录与中文文件名；测试未改写真实材料样表。')

page('实际操作发现的问题与修复')
p('第一次正式导出时，文件已生成，但完成提示导致界面无响应。定位发现后台任务的完成回调直接更新窗口。修复后由主线程接收结果，先结束进度框，再显示完成提示。最终 EXE 再次导出，提示可正常关闭。')
pic('16_最终EXE导出成功.png','图 3  最终 EXE 正式导出完成提示。随后关闭提示并恢复主窗口操作。')
p('第二个问题是鼠标在数值框上滚动时会修改参数。现已阻止主规划面板中的数值框与下拉框响应滚轮改值，滚轮用于面板滚动；输入和箭头调整继续可用。最终 EXE 已实测，行长保持 5.000，未出现待应用改动。')
table(['新增回归检查','结果'],[
    ['后台成功与错误回调','均回到主线程，且进度框已清理'],
    ['完成提示窗口','事件循环正常，可自动关闭'],
    ['滚轮经过参数框','偏移、行数、投种口均不被修改']],[2.2,4.95])

page('分区独立重排与材料保护')
p('打开 A 双行区与已锁定的 B 四行区工程。将 A 的沿行方向起排偏移改为 0.5 米并重排，确认变化提示后保存。A 从 40 小区变为 30，小区位置变化导致原 40 条材料转入待安排。')
pic('12_修复EXE重排后B区保持.png','图 4  真实 EXE 重排后的 A/B 工程。B 区仍为 24 小区并保持锁定。')
table(['检查对象','保存后核验'],[
    ['A 区','30 小区，60 种植行；新位置未擅自继承材料'],
    ['B 区','24 小区，96 种植行；整个分区数据与重排前完全一致'],
    ['全田与材料','54 小区、156 行；待安排 42 条，含原先超出的 2 条'],
    ['布局版本','当前 v2 草稿；此前 v1 冻结快照仍保留']],[1.65,5.5])
p('此处采用整段分区数据比较，包括永久身份、几何、参数、锁定状态和材料，并非只看屏幕数量。位置发生变化的材料需重新安排，软件不会向前挤占填充。')

page('旧矩形模块与输出兼容')
p('在真实 EXE 的“原机播模块”中设置 3 行、5 列、双口与蛇形编号，生成 15 个位置并导出旧模式工作簿。无需底图即可使用。')
pic('08_修复EXE原矩形模式.png','图 5  原矩形模块生成预览。后续已通过文件对话框导出九工作表。')
p('导出工作簿与原 generate_plan 核心算法结果逐项比较：九张表一致，511 个单元格一致，唯一排除项为生成时间。旧模式四角起点、编号方式、双口与四口、末趟虚拟列及材料匹配仍由完整测试覆盖。')
table(['文件','用途'],[
    ['原矩形_实机验收.xlsx','本次通过 EXE 导出的旧九工作表'],
    ['分区_机播方案.xlsx','新模式，关联分区、小区、种植行和材料'],
    ['规划图 PNG 和 PDF','查看与打印排布'],
    ['坐标 CSV 和项目快照','记录局部或地理坐标、来源和冻结布局']],[2.6,4.55])

page('带坐标影像与精度边界')
p('通过“载入底图”选择合成 GeoTIFF，EXE 成功读取影像并显示 EPSG:32650。该测试影像所有像元均为灰色，因此画布呈灰色矩形；这不是航拍照片，也不是加载失败。')
pic('13_修复EXE识别GeoTIFF坐标.png','图 6  真实 EXE 识别地理元数据，右侧明确提示绝对精度未核验。')
p('影像另存为中文路径工程并保留关联附件。自动测试覆盖缩略读取、米制变换、普通图片标定、仿射配准以及共线控制点拒绝。')
p('有些正射航拍成果包含坐标系和像素到地面的变换，GeoTIFF 是常见形式；单张照片的 GPS 标签不能代替准确正射坐标。三个控制点能够确定仿射变换，但不能独立证明定位精度。真正用于田间放样前，仍须用实际影像和独立检查点核验。')

page('全量测试覆盖与性能记录')
p('本轮完整执行现有测试集，结果为 308 passed，耗时 114.57 秒。构建完成后，最终发布目录中的 EXE 再执行内置验收，结果 PASS。以下列出主要覆盖范围，不表示所有组合都经过人工点击。')
table(['范围','已覆盖场景'],[
    ['空间排布','标准容量、凹形和孔洞、边界校验、方向旋转、取消不污染工程'],
    ['种植行与机播','单行及多行、双口及四口、四角起点、空口、独立作业组与行距不匹配'],
    ['工程保存','写锁、保存重开、目录搬移、附件校验、备份和冻结快照'],
    ['材料与错误','前导零、自定义字段、空身份、错误文件、超量材料及导入失败保护'],
    ['桌面与兼容','地图表格联动、撤销重做、底图方向、旧 CLI 与九表、发布入口']],[1.8,5.35])
doc.add_heading('2000 小区发布 EXE 实测',2)
table(['操作','本机单次耗时'],[
    ['规则排布',f"{perf['layout_seconds']:.3f} 秒"],
    ['原生界面刷新',f"{perf['native_refresh_seconds']:.3f} 秒"],
    ['工作簿导出',f"{perf['export_seconds']:.3f} 秒"]],[4.55,2.6])
p('性能取自最终发布目录复验，不采用多轮中的最快值。本机同期运行打包与文档任务，数值受负载影响；这些耗时不能直接外推到其他电脑。')
doc.add_heading('仍需真实环境补验',2)
p('尚未在另一台无 Python、完全断网的干净 Windows 上验收；真实航拍精度和播种机现场装种未核验。软件提供规划图与装种表，不输出自动导航、跨障碍行驶或地头转弯控制指令。')

page('当前文件入口与清理状态')
p('全部成果仍在原 Machine_sow 文件夹中。日常使用只需关注下列外层目录；软著可编辑文件已单独放置，旧版及旧文档集中归档。')
table(['目录','用途'],[
    ['01_当前软件_V0.3.0','最新运行目录、便携 ZIP、校验值和使用说明'],
    ['02_软著申请材料_可编辑','现有申请的 Word、PDF 和配套文件'],
    ['03_试运行报告','本报告及本次完整复测证据'],
    ['04_项目资料','真实样表和重构参考'],
    ['05_开发工程','当前源码、测试、构建脚本与开发记录'],
    ['99_历史归档','旧软件、旧文档和修复前版本']],[2.7,4.45])
p('当前软著仍对应原申请名称与 V1.0 标识，本次没有把旧申请改写成 V0.3.0 桌面版申请。旧报告保留，最新状态以本报告为准。')
p('已整理 6 项可删除的构建与临时目录，共约 966 MiB，并生成逐文件校验清单。截至本报告生成，删除确认尚未收到，未执行该批删除。真实数据、软著和已保留旧版不在候选范围。')
p('复测证据位于“完整复测_20260916”：完整测试日志、真实窗口截图、交互工程、导出结果、交互产物核验、最终发布 EXE 自检和目录核对记录均已单独保存。')
p('ZIP SHA256','Caption');p(release['zip_sha256'],'Caption')
p('使用时双击当前软件运行目录中的 EXE，并保留旁边的 _internal 文件夹。要换电脑，请复制整个运行目录或完整解压便携 ZIP。')

doc.core_properties.title='原生桌面全量复测报告'
doc.core_properties.subject='V0.3.0 Windows EXE实际操作与交互修复验证'
doc.core_properties.author='Machine_sow项目工作记录'
target=OUT/'V0.3.0全量复测与实机操作报告.docx'
doc.save(target)
print(target)
