"""Hash every published runtime file against the portable archive."""
from pathlib import Path
import hashlib
import json
import zipfile

root=Path(__file__).resolve().parents[2]
release=root/'01_当前软件_V0.3.0'
name='机播方案整理软件_V0.3.0_Windows_x64'
archive=release/(name+'.zip')
digest=lambda data:hashlib.sha256(data).hexdigest()
checked=[]
with zipfile.ZipFile(archive) as z:
    for info in z.infolist():
        if info.is_dir():continue
        path=release/info.filename
        assert path.resolve().is_relative_to((release/name).resolve())
        assert path.is_file(),info.filename
        assert digest(path.read_bytes())==digest(z.read(info)),info.filename
        checked.append(str(path.relative_to(release/name)).replace('\\','/'))
actual={str(p.relative_to(release/name)).replace('\\','/') for p in (release/name).rglob('*') if p.is_file()}
assert actual==set(checked),actual-set(checked)
report={'result':'PASS','files':len(checked),'zip_sha256':digest(archive.read_bytes()),'build':'native-20260916_173316','path':str(release/name)}
(root/'03_试运行报告/完整复测_20260916/最终发布目录核对.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
