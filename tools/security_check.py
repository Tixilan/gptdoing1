"""Redacted secret/PII checks and asset/package privacy gates (not an antivirus)."""
import argparse
import re
import struct
import subprocess
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RULES = {
    'token': re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})'),
    'private-key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'personal-path': re.compile(rb'[A-Z]:[\\/]Users[\\/][^\s"\'<>]{2,}', re.I),
    'email': re.compile(rb'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}', re.I),
}
SKIP = {'.venv', '.git', '.audit-repo', '.audit-history', '.audit-cache', '.license-cache', '__pycache__', 'build', 'dist', '.superpowers', 'release'}


def findings(data):
    return [name for name, rule in RULES.items() if rule.search(data)]


def check_png(path):
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Invalid PNG signature')
    position = 8
    while position + 12 <= len(data):
        length = struct.unpack('>I', data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        payload = data[position + 8:position + 8 + length]
        checksum = data[position + 8 + length:position + 12 + length]
        if len(checksum) != 4 or struct.unpack('>I', checksum)[0] != zlib.crc32(kind + payload) & 0xffffffff:
            raise ValueError('PNG CRC failed')
        if kind not in (b'IHDR', b'IDAT', b'IEND'):
            raise ValueError('Unexpected PNG metadata chunk')
        position += length + 12
        if kind == b'IEND':
            if position != len(data):
                raise ValueError('PNG trailing bytes')
            return
    raise ValueError('Incomplete PNG')


def source_check():
    issues = []
    count = 0
    for path in ROOT.rglob('*'):
        if not path.is_file() or any(part in SKIP or part.startswith('tmp') for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix not in ('.py', '.md', '.txt', '.yml', '.yaml', '.spec'):
            continue
        if 'superpowers' in path.parts:
            continue
        if path.relative_to(ROOT).as_posix().startswith('resources/licenses/'):
            continue  # Official texts include the publishers' public contact details.
        count += 1
        detected = findings(path.read_bytes())
        if detected:
            issues.append((str(path.relative_to(ROOT)), detected))
    check_png(ROOT / 'desktop_clock/assets/mascot.png')
    print(f'Scanned {count} source/doc files; sanitized PNG structural check passed.')
    return issues


def history_check(repository):
    """Scan unique historical text blobs; never print matching secret values."""
    result = subprocess.run(['git', '--git-dir', repository, 'rev-list', '--objects', '--all'], check=True, capture_output=True, text=True)
    count, issues = 0, []
    for line in result.stdout.splitlines():
        parts = line.split(' ', 1)
        if len(parts) != 2 or Path(parts[1]).suffix not in ('.py', '.md', '.txt', '.yml', '.spec'):
            continue
        if parts[1].startswith('resources/licenses/'):
            continue
        blob = subprocess.run(['git', '--git-dir', repository, 'cat-file', 'blob', parts[0]], check=True, capture_output=True).stdout
        count += 1
        matches = findings(blob)
        if matches:
            issues.append((parts[1], matches))
    print(f'Scanned {count} historical text blobs. Git author identities are repository metadata, not bundled app data.')
    return issues


def package_check(directory, allowed_files=None):
    directory = Path(directory)
    forbidden = {'settings.json', 'state.json', 'focus.sqlite3', 'gpt娘.png', '.env', 'instance.lock'}
    bad = []
    for path in directory.rglob('*'):
        if not path.is_file():
            continue
        relative = path.relative_to(directory).as_posix()
        if allowed_files is not None and relative not in allowed_files:
            bad.append((relative, ['not-in-build-allowlist']))
        if len(path.relative_to(directory).parts) == 1 and path.name not in {'DesktopClock.exe', 'README.md', 'THIRD_PARTY_NOTICES.md', 'DEPENDENCIES.txt'}:
            bad.append((relative, ['unexpected-top-level-file']))
        if '/desktop_clock/assets/' in '/' + relative and path.name not in {'mascot.png', 'reminder.wav'}:
            bad.append((relative, ['unexpected-asset']))
        if path.name in forbidden or path.suffix.lower() in ('.log', '.pem', '.key') or any(p in {'.git', '.venv', '.audit-repo', 'superpowers'} for p in path.relative_to(directory).parts):
            bad.append((str(path.relative_to(directory)), ['excluded-user-or-development-file']))
    if not (directory / 'DesktopClock.exe').exists():
        bad.append(('DesktopClock.exe', ['missing-executable']))
    if not (directory / 'THIRD_PARTY_NOTICES.md').exists():
        bad.append(('THIRD_PARTY_NOTICES.md', ['missing-notices']))
    png = directory / '_internal/desktop_clock/assets/mascot.png'
    if png.exists():
        try:
            check_png(png)
        except ValueError:
            bad.append(('mascot.png', ['invalid-output-png']))
    print('Package privacy gate completed.')
    return bad


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--history')
    parser.add_argument('--package')
    args = parser.parse_args()
    issues = source_check()
    if args.history:
        issues.extend(history_check(args.history))
    if args.package:
        issues.extend(package_check(args.package))
    for path, rules in issues:
        print(f'BLOCKED {path}: {", ".join(rules)} [values redacted]')
    if issues:
        raise SystemExit(1)
    print('No matching sensitive values found. Heuristic scans do not prove absence of all secrets or malware.')


if __name__ == '__main__':
    main()
