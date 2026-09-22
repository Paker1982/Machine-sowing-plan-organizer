"""Build the editable manual from the reviewed Markdown and real EXE captures.

Use the document workspace runtime (python-docx). Rendering/visual QA is separate.
"""
from pathlib import Path
import argparse
import re
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from PIL import Image


def runs(paragraph,text):
    for part in re.split(r'(\*\*.*?\*\*|`[^`]+`)',text):
        if not part:continue
        run=paragraph.add_run(part[2:-2] if part.startswith('**') else part.strip('`'))
        if part.startswith('**'):run.bold=True


def build(source,output,max_image_height=5.0):
    doc=Document();section=doc.sections[0]
    section.page_width=Inches(8.27);section.page_height=Inches(11.69)
    section.left_margin=section.right_margin=Inches(.65)
    section.top_margin=section.bottom_margin=Inches(.6)
    section.header_distance=section.footer_distance=Inches(.25)
    for name,size in [('Normal',11),('Title',24),('Heading 1',17),('Heading 2',13),('Caption',9)]:
        style=doc.styles[name];style.font.name='Arial';style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
        style._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
        style.paragraph_format.space_after=Pt(7);style.paragraph_format.line_spacing=1.18
        for border in list(style._element.xpath('.//w:pBdr')):border.getparent().remove(border)
    header=section.header.paragraphs[0];header.text='田间机播规划软件  V0.3.1';header.style='Caption'
    footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('V0.3.1  |  第 ')
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field);footer.add_run(' 页')
    for run in footer.runs:run.font.size=Pt(9)
    lines=source.read_text(encoding='utf-8').splitlines();i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:i+=1;continue
        if line.startswith('# '):doc.add_paragraph(line[2:],'Title')
        elif line.startswith('## '):
            para=doc.add_heading(line[3:],1)
            para.paragraph_format.keep_with_next=True
            para.paragraph_format.space_before=Pt(16)
        elif line.startswith('### '):doc.add_heading(line[4:],2)
        elif line.startswith('!['):
            alt,path=re.match(r'!\[(.*?)\]\((.*?)\)',line).groups();path=source.parent/path
            with Image.open(path) as image:width,height=image.size
            display_width=min(6.97,max_image_height*width/height)
            p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=True;p.paragraph_format.space_after=Pt(3)
            p.add_run().add_picture(str(path),width=Inches(display_width))
            caption=doc.add_paragraph(alt,'Caption');caption.alignment=WD_ALIGN_PARAGRAPH.CENTER
        elif line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                parts=[v.strip() for v in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',v) for v in parts):rows.append(parts)
                i+=1
            table=doc.add_table(rows=0,cols=len(rows[0]));table.autofit=False
            weights=([.26,.74] if len(rows[0])==2 else [.32,.34,.34] if len(rows[0])==3 else [1/len(rows[0])]*len(rows[0]))
            for col,fraction in zip(table.columns,weights):col.width=Inches(6.97*fraction)
            for ri,values in enumerate(rows):
                cells=table.add_row().cells
                for ci,(cell,value) in enumerate(zip(cells,values)):
                    cell.width=Inches(6.97*weights[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(3);p.paragraph_format.space_before=Pt(3);p.paragraph_format.line_spacing=1.1
                    if len(rows)<=6 and ri<len(rows)-1:p.paragraph_format.keep_with_next=True
                    runs(p,value)
                    for run in p.runs:run.font.size=Pt(10);run.bold=ri==0
                    pr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
                    for edge in ('top','left','bottom','right'):
                        el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
                    pr.append(borders)
                    if ri==0:
                        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E7EFF2');pr.append(shade)
                rowpr=table.rows[-1]._tr.get_or_add_trPr();rowpr.append(OxmlElement('w:cantSplit'))
                if ri==0:rowpr.append(OxmlElement('w:tblHeader'))
            doc.add_paragraph().paragraph_format.space_after=Pt(0)
            continue
        else:
            p=doc.add_paragraph();runs(p,line)
        i+=1
    doc.core_properties.title=next((line[2:] for line in lines if line.startswith('# ')),'田间机播规划软件')
    doc.core_properties.subject='V0.3.1 原生桌面操作说明'
    output.parent.mkdir(parents=True,exist_ok=True);doc.save(output)
    print(f'Created {output}')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--max-image-height',type=float,default=5.0)
    args=parser.parse_args();build(args.source,args.output,args.max_image_height)
