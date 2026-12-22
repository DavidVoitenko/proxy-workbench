"""Maintainers: run this file after editing Scrapoxy members in pyproject.toml.

No arguments: check. --write: refresh the five checked-in allowlists. Neither
the application nor an artifact verifier loads this utility or packaging policy
from a wheel, ZIP, installation under review, or directory traversal.
"""
import argparse
from pathlib import Path
import re
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
BEGIN = '# BEGIN generated: sync_scrapoxy_allowlists.py\n'
END = '# END generated: sync_scrapoxy_allowlists.py\n'


def generated(root):
    setup = tomllib.loads((root / 'pyproject.toml').read_text('utf-8'))['tool']['setuptools']
    entries = [p for p in setup['package-data']['proxy_workbench'] if p.startswith('scrapoxy/')]
    if (any(not re.fullmatch(r'scrapoxy/(?:__init__|[a-z][a-z0-9_]*)\.py', p) for p in entries)
            or len(set(entries)) != len(entries) or 'scrapoxy/__init__.py' not in entries):
        raise ValueError('expected distinct, explicit Scrapoxy Python source paths including __init__.py')
    paths = sorted('proxy_workbench/' + item for item in entries)
    modules = tuple(Path(item).stem for item in paths)
    literal = f'_SCRAPOXY_MODULES = {modules!r}\n'
    return {
        'Dockerfile': 'COPY ' + ' '.join(paths) + ' ./proxy_workbench/scrapoxy/\n',
        '.dockerignore': ''.join('!' + name + '\n' for name in paths),
        'packaging/verify_wheel.py': literal,
        'proxy_workbench/pipx_update.py': literal,
        'proxy_workbench/portable_verify.py': literal,
    }


def updates(root):
    changed = {}
    for rel, block in generated(root).items():
        target = root / rel
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
            raise ValueError('unexpected generated target: ' + rel)
        original = target.read_text('utf-8')
        if original.count(BEGIN) != 1 or original.count(END) != 1:
            raise ValueError('expected one generated block: ' + rel)
        before, tail = original.split(BEGIN)
        _, after = tail.split(END)
        rendered = before + BEGIN + block + END + after
        if original != rendered:
            changed[rel] = rendered
    return changed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    changed = updates(ROOT)
    for rel, rendered in changed.items():
        if args.write:
            (ROOT / rel).write_text(rendered, 'utf-8')
        else:
            print('stale allowlist: ' + rel, file=sys.stderr)
    sys.exit(bool(changed) and not args.write)
