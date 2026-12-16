"""Read only profile blobs from the proposed Git tree, without checking it out."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proxy_workbench import profile_gallery as gallery  # noqa: E402


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def extract(base, head, directory):
    if not all(re.fullmatch('[a-f0-9]{40}', rev) for rev in (base, head)):
        raise ValueError('Expected Git object IDs')
    # A gallery proposal may add or edit entries only. Never read a proposed
    # workflow, validator, service catalog or .gitattributes from the worktree.
    paths = git('diff', '--name-status', '--no-renames', '--no-ext-diff', '--no-textconv',
                '-z', base, head, '--').split(b'\0')[:-1]
    if not paths or any(status not in (b'A', b'M') or not name.startswith(b'examples/gallery/')
                        for status, name in zip(paths[::2], paths[1::2], strict=True)):
        raise ValueError('Only gallery additions and edits are allowed. Update from main first.')
    files = git('ls-tree', '-rzl', head, '--', 'examples/gallery').split(b'\0')[:-1]
    if not 1 <= len(files) <= gallery.MAX_FILES:
        raise ValueError('Empty or oversized gallery')
    for record in files:
        meta, name = record.split(b'\t', 1)
        mode, kind, oid, size = meta.split()
        name = name.decode('ascii').removeprefix('examples/gallery/')
        if (mode != b'100644' or kind != b'blob' or int(size) > gallery.MAX_FILE_BYTES
                or not name.endswith('.json') or not gallery._ENTRY_ID.fullmatch(name[:-5])):
            raise ValueError('Invalid gallery file type, path or size')
        with (directory / name).open('xb') as output:
            output.write(git('cat-file', 'blob', oid.decode('ascii')))


def main(base, head):
    with tempfile.TemporaryDirectory() as tmp:
        extract(base, head, Path(tmp))
        return subprocess.call(
            [sys.executable, '-I', '-B', '-S', 'packaging/check_gallery.py', tmp,
             '--canonical', '--summary'], cwd=ROOT,
        )


if __name__ == '__main__':
    try:
        sys.exit(main(*sys.argv[1:]))
    except (ValueError, OSError, subprocess.CalledProcessError):
        sys.exit('Only regular gallery JSON additions and edits against the current base are accepted.')
