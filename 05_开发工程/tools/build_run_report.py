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
SHOTS=OUT/'截图'
qa=json.loads((OUT/'测试记录/原生界面自动验收.json').read_text(encoding='utf-8'))
perf=json.loads((OUT/'测试记录/发布EXE自检/self-test.json').read_text(encoding='utf-8'))
export=ROOT/qa['export_directory']
doc=Document();sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.65);sec.bottom_margin=Inches(.65)
sec.left_margin=Inches(.65);sec.right_margin=Inches(.65)
sec.header_distance=Inches(.28);sec.footer_distance=Inches(.28)
for name,size in [('Normal',11),('Title',23),('Subtitle',11),('Heading 1',17),('Heading 2',13),('Caption',9)]:
    s=doc.styles[name];s.font.name='Microsoft YaHei';s.font.size=Pt(size);s.font.color.rgb=RGBColor(0,0,0)
    s._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'微软雅黑')
    s.paragraph_format.space_after=Pt(7);s.paragraph_format.line_spacing=1.16
    s.font.underline=False
    if name=='Subtitle':s.font.italic=False
for style in doc.styles:
    for border in list(style._element.xpath('.//w:pBdr')):border.getparent().remove(border)
doc.styles['Title'].paragraph_format.space_after=Pt(10)
for n in ('Heading 1','Heading 2'):doc.styles[n].paragraph_format.space_before=Pt(10)
head=sec.header.paragraphs[0];head.text='Machine_sow  原生桌面试运行与目录整理';head.style='Caption'
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
foot.add_run('2026-09-16   |   第 ')
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');foot._p.append(field);foot.add_run(' 页')
for r in foot.runs:r.font.size=Pt(9)

def p(text,style=None):return doc.add_paragraph(text,style)
def title(text):doc.add_heading(text,1)
def page(text):
    heading=doc.add_heading(text,1)
    heading.paragraph_format.page_break_before=True
def pic(name,caption,width=7.15):
    para=doc.add_paragraph();para.paragraph_format.space_after=Pt(3)
    para.add_run().add_picture(str(SHOTS/name if not isinstance(name,Path) else name),width=Inches(width))
    para.paragraph_format.keep_with_next=True
    p(caption,'Caption')
def table(headers,rows,widths):
    t=doc.add_table(rows=1, cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for i,w in enumerate(widths):t.columns[i].width=Inches(w)
    for c,text in zip(t.rows[0].cells,headers):c.text=text
    repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for c,text in zip(cells,row):c.text=str(text)
    for ri,row in enumerate(t.rows):
        for ci,c in enumerate(row.cells):
            c.width=Inches(widths[ci]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=c._tc.get_or_add_tcPr();b=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');b.append(e)
            pr.append(b);m=OxmlElement('w:tcMar')
            for edge,val in [('top','80'),('bottom','80'),('left','100'),('right','100')]:
                el=OxmlElement('w:'+edge);el.set(qn('w:w'),val);el.set(qn('w:type'),'dxa');m.append(el)
            pr.append(m)
            if ri==0:
                shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E9EFF2');pr.append(shade)
            for para in c.paragraphs:
                para.paragraph_format.space_after=Pt(1);para.paragraph_format.line_spacing=1.08
                for run in para.runs:run.font.size=Pt(10);run.bold=ri==0
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t

doc.add_paragraph('V0.3.0试运行图文报告','Title')
p('目录整理后的软件状态与操作示例   2026年9月16日','Subtitle')
p('文件夹已按用途集中整理。搬迁后的发布 EXE 自动验收通过，完整测试 304 项通过；本报告展示本次运行生成的界面和输出，便于你远程了解软件现状。')
pic('01_发布EXE自动验收窗口.png','图 1  实际发布 EXE 本次自检抓取的原生窗口。A/B 合成田块共 64 小区。',6.9)
p('证据说明：图 1 来自发布 EXE 的内置自动验收；后续 Qt 界面图来自当前源码的原生控件自动测试。Windows 窗口操作授权超时，逐项模拟鼠标点击验收未完成。截图未伪造，不能据此写成已完成人工全流程验收。')
table(['本次结果','数值或状态'],[
    ['文件迁移校验','12,590 个可读取文件一致；3 个旧测试目录无法读取'],
    ['程序与数据','EXE 自检 PASS；64 小区；176 种植行；2 条材料待安排'],
    ['远程查看','优先看本 PDF；同名 DOCX 可编辑']],[1.5,5.65])

page('分区参数与小区排列')
p('本次使用合成 A/B 工程。先锁定 B 区，再重算 A 区；校验确认 B 区小区身份、几何和材料均保持一致。两区参数分别保存。')
pic('02_Qt分区排布.png','图 2  原生 Qt 自动测试界面。A 区排列 40 个双行小区，B 区排列 24 个四行小区。')
table(['参数','A 双行区','B 四行区'],[
    ['行长 / 行距','5 m / 0.5 m','4 m / 0.6 m'],
    ['每小区行数 / 占地宽度','2 行 / 1 m','4 行 / 2.4 m'],
    ['行端走道 / 横向附加走道','0 m / 0 m','1 m / 0.5 m'],
    ['小区数 / 实际种植行','40 / 80','24 / 96'],
    ['机具投种口','双口','四口']],[2.55,2.3,2.3])
p('A 区采用 20×10 米边界，结果与手算的 40 小区、80 种植行一致。图中留白是田块中未分区或未容纳完整小区的部分。此结果属于固定参数下的规则排布，不是全局最大容量证明。')

page('材料文件读取与列映射')
p('通过原生导入流程读取合成 CSV，指定材料名称列与材料 ID 列，按清单顺序分配。A 区输入 42 条材料，B 区输入 24 条。')
pic('03_Qt材料导入.png','图 3  原生 Qt 材料预览对话框。可见 000001 等文本编号与自定义字段。')
table(['检查内容','实际结果'],[
    ['前导零','000001 等编号保持文本形式'],
    ['自定义字段','试验组、备注随原始记录保留'],
    ['来源记录','来源文件、原始行号与列映射写入工程'],
    ['材料数量','66 条导入记录，64 个位置完成分配']],[1.5,5.65])
p('这里的材料全部为“演示材料”，不是你的真实播种清单。真实样表没有参与改写或覆盖。使用自己的数据时，可以先另存工程，再导入对应分区的材料。')

page('小区与材料对应关系')
p('一个小区使用一份材料，表格保留分区、小区编号、作业块、材料、种植行数和永久身份。材料位置不会因数量超出容量而向前挤占。')
pic('04_Qt小区材料.png','图 4  原生 Qt 小区材料页。底部明确显示 2 条未安排材料。')
table(['分配结果','数量'],[['A 区已安排','40'],['B 区已安排','24'],['超量保留待安排','2'],['合计已安排','64']],[4.7,2.45])
p('本次检查确认全部 64 个小区均有材料，A 区多出的 2 条保留在“未安排材料”中。分区旧分配保留在替换历史内。屏幕表格是预览，原始材料与自定义字段可在导出工作簿中查看。')

page('实际种植行与装种顺序')
p('软件把每小区材料展开到实际种植行，再计算作业块、趟次、投种口和趟内顺序。A 区 80 行、B 区 96 行，本次共生成 176 条种植行事件。')
pic('05_Qt装种顺序.png','图 5  原生 Qt 装种预览。表格较宽，需要横向滚动查看投种口、顺序和材料等后续列。')
table(['关系','本次核对'],[
    ['小区与种植行','单个 A 小区对应 2 行，单个 B 小区对应 4 行'],
    ['机具与规划行距','A 为 0.5 m，B 为 0.6 m'],
    ['作业块与间隔','B 区横向附加走道按独立作业组编排'],
    ['导出关联','保留分区、小区和种植行对应关系']],[1.6,5.55])
p('地图方向不决定机具物理口编号。本版提供规划和装种顺序，不提供跨障碍行驶、自动转场或地头转弯控制；现场仍需核对机具实际操作。')

page('工程保存与重新打开')
p('完成材料分配后保存工程，关闭 SQLite 存储连接，再通过软件打开同一工程。逐项比较小区永久身份、几何与材料，结果一致。随后完成正式导出并冻结布局。')
pic('06_Qt保存重开.png','图 6  原生 Qt 重新打开工程的画面。分区、材料待安排数量及参数保留。')
table(['交付内容','使用方式'],[
    ['A双行_B四行_试运行2.sqlite','在软件“项目 → 打开工程”中选择'],
    ['同名附件文件夹','与工程一起保留，含材料来源副本'],
    ['试运行便携工程.zip','换电脑时完整解压后打开工程'],
    ['原始材料 CSV','可查看文本编号、自定义字段与超量记录']],[3.0,4.15])
p('演示工程位于本报告旁的“演示工程”文件夹。建议先另存再试改参数；不要把工程与附件拆开。此次“关闭重开”是关闭存储连接后重新加载，独立应用进程重启后的人工点击复验尚未完成。')

page('规划图与导出文件')
p('正式导出流程完成后生成“导出完成.txt”，同时保存冻结快照。本页插入本次真实生成的规划 PNG；同目录还有 PDF 版。')
pic(export/'规划图.png','图 7  本次导出的规划图。编号、分区、实际种植行细线和比例尺均保留。')
table(['文件','用途'],[
    ['分区_机播方案.xlsx','9 张表，包含分区参数、材料、装种顺序与待安排记录'],
    ['小区坐标.csv','小区坐标与布局版本；本例为局部米制'],
    ['规划图.png / 规划图.pdf','查看和打印布局'],
    ['项目快照.json / 导出完成.txt','冻结结果与完成标记']],[2.8,4.35])
p('本例没有真实航拍底图。带坐标 GeoTIFF 的读取由 EXE 合成影像自检覆盖；这不等于真实航拍精度合格，也不承诺厘米级放样。')

page('原矩形机播功能')
p('原机播模块仍使用原生窗口。此次选择 3 行、5 列、双口、蛇形编号，生成 15 个位置，再导出旧模式工作簿；工作表数量为 9，末趟虚拟列沿用原规则。')
pic('07_Qt原机播模块.png','图 8  原生 Qt 旧矩形模块自动测试。无需底图也可运行。')
p('旧模式示例文件为“导出样例/原矩形_机播方案.xlsx”。原始核心算法未因本轮目录整理而修改；完整测试仍为 304 项通过。')
table(['2,000 小区性能测试','本机实测'],[
    ['规则排布',f"{perf['layout_seconds']:.2f} 秒"],
    ['原生窗口刷新',f"{perf['native_refresh_seconds']:.2f} 秒"],
    ['Excel 导出',f"{perf['export_seconds']:.2f} 秒"]],[4.5,2.65])
p('以上是搬迁后发布 EXE 的本机单次结果，其他设备和数据规模可能不同。未把本机结果当作另一台干净 Windows 的验证。')

page('整理后的入口与尚未完成项')
table(['目录','内容'],[
    ['01_当前软件_V0.3.0','完整运行目录、ZIP、使用说明与合成示例'],
    ['02_软著申请材料_可编辑','9月7日正式 Word、PDF、申请信息与配套材料'],
    ['03_试运行报告','本报告、截图、演示、输出与验收记录'],
    ['04_项目资料','重构指导与真实样表'],
    ['05_开发工程','当前源码、测试、打包配置及开发文档'],
    ['99_历史归档','旧版软件、历史文档、构建与测试中间文件']],[2.6,4.55])
p('文件核对：12,590 个可读取文件共约 2.60 GB，经 54 次迁移后 SHA256 全部一致。没有去重删除。随后对当前导航、构建路径和测试引用进行了必要修订，记录与迁移清单分开保存。')
p('软著编辑入口已放在外层。其原申请名称为“田间精播机播种计划整理软件”，版本标识为 V1.0；本次没有将它改写成 V0.3.0 桌面软件申请。旧的配套表格保留原版本信息，不能混用代码和手册。')
doc.add_heading('明确保留的例外',2)
for txt in [
    '三个旧测试目录读取被拒绝，保留在原 local/legal/software-copyright 下；准确路径在整理记录的“读取例外.json”，未强改权限。',
    '隐藏 Git、虚拟环境、已注册工作树和工具目录保留必要位置。源码集中到开发工程后已重新安装并测试。',
    'Windows 窗口操作授权超时，交互工具逐项点击没有完成。已完成发布 EXE 自检和原生 Qt 自动化流程，但证据层级在本报告中分别标注。',
    '尚未完成真实航拍定位精度、实际机具田间作业，以及另一台没有 Python 的干净 Windows 验收。']:
    p(txt)
p('发布 ZIP SHA256','Caption')
p('6751a49ffa2706b53a99409b649cebd587e369638ce1dde402b5a4da9d46e766','Caption')
p('建议先阅读报告，再用演示工程体验；投入实际播种前，使用自己的影像、控制点、材料清单和机具参数完成现场核对。')
doc.core_properties.title='V0.3.0试运行图文报告'
doc.core_properties.subject='Machine_sow目录整理与原生桌面自动验收'
doc.core_properties.author='项目工作记录'
target=OUT/'V0.3.0试运行图文报告.docx'
doc.save(target)
print(target)
