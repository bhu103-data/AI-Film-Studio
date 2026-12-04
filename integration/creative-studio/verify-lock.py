#!/usr/bin/env python3
"""Read-only verifier for explicitly pinned Git files; never fetches or writes."""
import argparse
import json
import pathlib
import re
import subprocess
import sys

HEX = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9_.-]+")

def verify(lock, root):
    results = []
    for item in lock['entries']:
        repo, commit, path, blob = (item[k] for k in ('repo', 'commit', 'path', 'blob'))
        if not NAME.fullmatch(repo) or repo in ('.', '..') or not HEX.fullmatch(commit) or not HEX.fullmatch(blob) or not path or pathlib.PurePosixPath(path).is_absolute() or '..' in pathlib.PurePosixPath(path).parts:
            raise ValueError('Invalid lock entry')
        try:
            folder = (root / repo).resolve()
            if not folder.is_relative_to(root) or not folder.is_dir():
                raise FileNotFoundError('Local clone missing')
            actual = subprocess.run(['git', '-C', str(folder), 'rev-parse', '--verify', f'{commit}:{path}'], capture_output=True, text=True, check=True, timeout=15).stdout.strip()
            status = 'MATCH' if actual == blob else 'MISMATCH'
        except (OSError, subprocess.SubprocessError) as exc:
            actual, status = None, 'UNVERIFIED'
        results.append({'repo': repo, 'path': path, 'status': status, 'expected': blob, 'actual': actual, 'stage': item.get('stage')})
    return results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lock', type=pathlib.Path)
    parser.add_argument('--repos', type=pathlib.Path, required=True, help='Parent of local repository clones')
    args = parser.parse_args()
    results = verify(json.loads(args.lock.read_text(encoding='utf-8')), args.repos.resolve())
    print(json.dumps(results, indent=2))
    return 0 if results and all(r['status'] == 'MATCH' for r in results) else 1

if __name__ == '__main__':
    sys.exit(main())
