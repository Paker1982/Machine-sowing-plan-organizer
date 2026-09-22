"""Run the canonical DOCX renderer with inherited Windows temp ACLs."""
from pathlib import Path
import os
import runpy
import sys
import tempfile
import uuid

root=Path(__file__).resolve().parents[2]
arguments=sys.argv[1:]
temp=root/'05_开发工程/qa/retest-report-temp' if arguments else root/'05_开发工程/qa/report-temp'
temp.mkdir(parents=True,exist_ok=True)
# Python 3.13's Windows mkdir(0o700) can create a profile inaccessible to
# sandboxed child processes. Explicit 0o777 preserves the workspace ACL.
def inherited_mkdtemp(suffix=None,prefix=None,dir=None):
    parent=Path(dir or temp)
    for _ in range(10):
        path=parent/((prefix or 'tmp')+uuid.uuid4().hex+(suffix or ''))
        try:path.mkdir(mode=0o777);return str(path)
        except FileExistsError:continue
    raise RuntimeError('Could not allocate temporary directory')
tempfile.mkdtemp=inherited_mkdtemp
class PreservedTemporaryDirectory:
    @classmethod
    def __class_getitem__(cls,item):return cls
    def __init__(self,suffix=None,prefix=None,dir=None,**kwargs):
        self.name=inherited_mkdtemp(suffix,prefix,dir)
    def __enter__(self):return self.name
    def __exit__(self,*args):return False
# Preserve render profiles under QA: Windows/Dropbox may still hold files
# briefly after soffice exits. Conversion errors remain visible.
tempfile.TemporaryDirectory=PreservedTemporaryDirectory
os.environ['PATH']='C:\\Program Files\\LibreOffice\\program;C:\\Users\\lenovo\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\native\\poppler\\Library\\bin;'+os.environ['PATH']
renderer=Path('C:/Users/lenovo/.codex/plugins/cache/openai-primary-runtime/documents/26.909.61513/skills/documents/render_docx.py')
sys.argv=[str(renderer),*arguments] if arguments else [str(renderer),str(root/'03_试运行报告/V0.3.0试运行图文报告.docx'),'--output_dir',str(root/'03_试运行报告/测试记录/报告版式检查_定稿'),'--emit_pdf']
runpy.run_path(str(renderer),run_name='__main__')
