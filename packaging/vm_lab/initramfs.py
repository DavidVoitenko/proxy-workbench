"""Append a private guest payload to a SHA-256-pinned Alpine initramfs."""

import gzip
import io
import re
import stat
import zlib


_PROGRAMS = ('init', 'run/pwb/core')
_PATH = re.compile(r'init|run/pwb/[A-Za-z0-9_][A-Za-z0-9_.-]{0,254}')


def _entry(stream, inode, name, mode, data=b''):
    """Write one newc entry. Both the data and the next header start on 4-byte boundaries."""
    path = name.encode('ascii') + b'\0'
    links = 2 if stat.S_ISDIR(mode) else 1
    fields = (inode, mode, 0, 0, links, 0, len(data), 0, 0, 0, 0, len(path), 0)
    header = b'070701' + b''.join(b'%08x' % value for value in fields)
    stream.write(header + path + bytes(-(len(header) + len(path)) % 4))
    if data:
        stream.write(data)
        stream.write(bytes(-len(data) % 4))


def build(guest_base_initramfs: bytes, files: dict[str, bytes], executable=_PROGRAMS) -> bytes:
    """Preserve the caller-verified gzip archive verbatim and append a separate newc overlay."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(guest_base_initramfs), mode='rb') as base:
            if base.read(6) != b'070701':
                raise ValueError('expected a newc initramfs')
    except (OSError, EOFError, zlib.error) as error:
        raise ValueError('invalid gzip initramfs') from error

    for path, data in files.items():
        if not isinstance(path, str) or not _PATH.fullmatch(path):
            raise ValueError('invalid guest file name')
        if not isinstance(data, bytes) or len(data) > 0xffffffff:
            raise ValueError('invalid guest file data')
    programs = set(executable)
    if not programs.issuperset(_PROGRAMS) or any(not files.get(path) for path in programs):
        raise ValueError('expected nonempty guest programs including init and run/pwb/core')

    result = io.BytesIO()
    result.write(guest_base_initramfs)
    result.write(bytes(-result.tell() % 4))
    with gzip.GzipFile(fileobj=result, mode='wb', mtime=0, compresslevel=6) as overlay:
        _entry(overlay, 1, 'run', stat.S_IFDIR | 0o755)
        _entry(overlay, 2, 'run/pwb', stat.S_IFDIR | 0o700)
        for inode, name in enumerate(sorted(files), 3):
            # A regular, single-link init replaces the base archive's init, even if shorter.
            mode = 0o700 if name in programs else 0o600
            _entry(overlay, inode, name, stat.S_IFREG | mode, files[name])
        _entry(overlay, 0, 'TRAILER!!!', 0)
    return result.getvalue()
