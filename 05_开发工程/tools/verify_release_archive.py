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
    parser.add_argument('--runtime', type=Path, help='Tested directory beside the ZIP, if names differ')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    archive = args.archive.resolve()
    runtime = args.runtime.resolve() if args.runtime else archive.with_suffix('')
    if not runtime.is_dir() or runtime.parent != archive.parent:
        raise ValueError(f'Expected a runtime directory beside {archive}: {runtime}')
    checked = set()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            member = Path(info.filename)
            if member.is_absolute() or '..' in member.parts or member.parts[0] != runtime.name:
                raise ValueError(f'Unexpected archive path: {info.filename}')
            path = (archive.parent / member).resolve()
            if not path.is_relative_to(runtime) or not path.is_file():
                raise ValueError(f'Missing runtime file: {info.filename}')
            relative = path.relative_to(runtime).as_posix()
            if relative in checked:
                raise ValueError(f'Duplicate file: {relative}')
            with path.open('rb') as local, z.open(info) as zipped:
                if digest(local) != digest(zipped):
                    raise ValueError(f'Contents differ: {relative}')
            checked.add(relative)
    actual = {p.relative_to(runtime).as_posix() for p in runtime.rglob('*') if p.is_file()}
    if actual != checked or not actual:
        raise ValueError(f'Archive file set differs or is empty: {actual ^ checked}')
    with archive.open('rb') as stream:
        sha = digest(stream)
    report = {'result': 'PASS', 'files': len(checked), 'zip_sha256': sha, 'archive': archive.name}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
