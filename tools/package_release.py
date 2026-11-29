"""Allowlisted portable ZIP with replaceable Qt libraries and license texts."""
import argparse
import ast
import hashlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from security_check import package_check


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-beta\.\d+)?', args.version):
        raise ValueError('Invalid release version')
    output = Path('dist/DesktopClock')
    entries = ast.literal_eval(Path('build/DesktopClock/COLLECT-00.toc').read_text(encoding='utf-8'))[0]
    allowed_files = set()
    for destination, _source, kind in entries:
        relative = destination.replace('\\', '/')
        allowed_files.add(relative if kind == 'EXECUTABLE' else '_internal/' + relative)
    for name in ('README.md', 'THIRD_PARTY_NOTICES.md'):
        shutil.copy2(name, output / name)
        allowed_files.add(name)
    packages = ['PySide6_Essentials', 'shiboken6', 'tzdata', 'PyInstaller', 'Pillow']
    dependencies = []
    licenses = output / 'third-party-licenses'
    licenses.mkdir(exist_ok=True)
    for name in packages:
        distribution = importlib.metadata.distribution(name)
        dependencies.append(f'{name}=={distribution.version}')
        target = licenses / name
        target.mkdir(exist_ok=True)
        for entry in distribution.files or []:
            if 'licenses' in entry.parts or entry.name.upper() in ('LICENSE', 'LICENSE.TXT', 'COPYING'):
                source = distribution.locate_file(entry)
                if source.is_file():
                    shutil.copy2(source, target / entry.name)
                    allowed_files.add((target / entry.name).relative_to(output).as_posix())
    for name in ('LGPL-3.0.txt', 'GPL-3.0.txt', 'PYTHON-LICENSE.txt'):
        data = (Path('resources/licenses') / name).read_bytes()
        if len(data) < 1000:
            raise RuntimeError('Incomplete third-party license text')
        (licenses / name).write_bytes(data)
        allowed_files.add((licenses / name).relative_to(output).as_posix())
    (output / 'DEPENDENCIES.txt').write_text('\n'.join(dependencies) + '\n', encoding='utf-8')
    allowed_files.add('DEPENDENCIES.txt')
    issues = package_check(output, allowed_files)
    if issues:
        raise RuntimeError('Package privacy gate failed')
    release = Path('release')
    release.mkdir(exist_ok=True)
    name = f'DesktopClock-v{args.version}-windows-x64.zip'
    archive_path = release / name
    with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for relative in sorted(allowed_files):
            path = output / relative
            archive.write(path, Path('DesktopClock') / relative)
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (release / (name + '.sha256')).write_text(f'{digest}  {name}\n', encoding='ascii')
    print(json.dumps({'artifact': name, 'size': archive_path.stat().st_size, 'sha256': digest}))


if __name__ == '__main__':
    main()
