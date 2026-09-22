"""Compare every portable ZIP member with its tested runtime directory."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile


def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    archive = args.archive.resolve()
    runtime = archive.with_suffix('')
    assert runtime.is_dir(), runtime
    checked = set()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            path = (archive.parent / info.filename).resolve()
            assert path.is_relative_to(runtime), info.filename
            assert path.is_file(), info.filename
            relative = path.relative_to(runtime).as_posix()
            assert relative not in checked, relative
            with path.open('rb') as local, z.open(info) as zipped:
                assert digest(local) == digest(zipped), info.filename
            checked.add(relative)
    actual = {p.relative_to(runtime).as_posix() for p in runtime.rglob('*') if p.is_file()}
    assert actual == checked, actual.symmetric_difference(checked)
    with archive.open('rb') as stream:
        sha = digest(stream)
    report = {'result': 'PASS', 'files': len(checked), 'zip_sha256': sha, 'archive': archive.name}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
