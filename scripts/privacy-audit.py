#!/usr/bin/env python3
"""Filename/line-number only audit; intentionally does not echo sensitive matches."""
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
scans = {
    'LAN IPv4 literal': re.compile(r'\b(?:192\.168|10\.|172\.(?:1[6-9]|2\d|3[01])\.)\d{1,3}\.\d{1,3}\b'),
    'Embedded RTSP URL credentials': re.compile(r'rtsp://[^\s\'"<>@]+:[^\s\'"<>@]+@', re.I),
}
skip_dirs = {'node_modules', '.venv', '.git', 'dist', '__pycache__', '.pytest_cache'}
suffixes = {'.py', '.tsx', '.ts', '.md', '.yml', '.yaml', '.sh', '.json'}
results = []
for path in root.rglob('*'):
    if not path.is_file() or path.suffix not in suffixes or any(part in skip_dirs for part in path.relative_to(root).parts):
        continue
    if path.name.startswith('.env') or path.suffix == '.bak':
        continue
    for lineno, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
        for kind, pattern in scans.items():
            if pattern.search(line):
                results.append((str(path.relative_to(root)), lineno, kind))
print('Gods Eye privacy source audit: findings may be harmless test/example addresses.')
print('No matched text, actual IP or credential is displayed.')
for filename, lineno, kind in results:
    print(f'{filename}:{lineno} [{kind}]')
print(f'Total source findings: {len(results)}')
print('Note: this does NOT search .env, database, Docker logs, shell history, Git history, backups or system logs.')
