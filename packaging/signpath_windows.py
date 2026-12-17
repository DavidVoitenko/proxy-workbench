"""Validate the two SignPath ZIP responses against this run's unsigned PE files."""
from __future__ import annotations

import stat
import struct
import zipfile
import zlib

from windows_signing import SigningError


def _check_image(original, signed):
    # PE32 (Inno Setup) and PE32+ (PyInstaller) have different directory offsets.
    # Preserve the entire overlay, including the bundled Python/installer payload.
    if len(original) < 64 or original[:2] != b'MZ':
        raise SigningError('Invalid original executable.')
    pe = struct.unpack_from('<I', original, 60)[0]
    opt = pe + 24
    if pe < 64 or pe + 26 > len(original) or original[pe:pe + 4] != b'PE\0\0':
        raise SigningError('Invalid PE header.')
    size = struct.unpack_from('<H', original, pe + 20)[0]
    magic = struct.unpack_from('<H', original, opt)[0]
    directory = {0x10b: 96, 0x20b: 112}.get(magic)
    if (not directory or size < directory + 40 or opt + size > len(original)
            or struct.unpack_from('<I', original, opt + directory - 4)[0] < 5):
        raise SigningError('Missing PE certificate directory.')
    checksum, cert = opt + 64, opt + directory + 32
    end = (len(original) + 7) & ~7
    if len(signed) < end + 8 or original[cert:cert + 8] != bytes(8):
        raise SigningError('Expected an unsigned input and an embedded signature.')
    offset, length = struct.unpack_from('<II', signed, cert)
    record, revision, kind = struct.unpack_from('<IHH', signed, end)
    if (offset != end or length != len(signed) - end or record <= 8
            or ((record + 7) & ~7) != length or (revision, kind) != (0x200, 2)
            or any(signed[end + record:]) or any(signed[len(original):end])):
        raise SigningError('Unexpected Authenticode certificate table or alignment.')
    # The OS verifies the certificate. Only the checksum and certificate directory
    # may change before the new table. In particular no setup payload may change.
    before, after = memoryview(original), memoryview(signed)
    for start, stop in ((0, checksum), (checksum + 4, cert), (cert + 8, len(original))):
        if before[start:stop] != after[start:stop]:
            raise SigningError('Signed executable differs from the submitted build.')


def accept(inputs, stage, names, dist, verify):
    """Read the raw response without extracting arbitrary paths. Verify before use."""
    originals = inputs / ('unsigned-' + stage)
    responses = list((inputs / ('signed-' + stage)).iterdir())
    if (len(responses) != 1 or responses[0].is_symlink() or not responses[0].is_file()
            or sorted(p.name for p in originals.iterdir()) != sorted(names)):
        raise SigningError('Unexpected SignPath input or response set.')
    results = {}
    with zipfile.ZipFile(responses[0]) as archive:
        if sorted(item.orig_filename for item in archive.infolist()) != sorted(names):
            raise SigningError('Unexpected SignPath ZIP members.')
        for name in names:
            source = originals / name
            item = archive.getinfo(name)
            if (source.is_symlink() or not source.is_file() or item.flag_bits & 1
                    or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)
                    or item.file_size > source.stat().st_size + 1024 * 1024):
                raise SigningError('Invalid SignPath file or size.')
            try:
                signed = archive.read(item)
            except (RuntimeError, ValueError, zlib.error, EOFError) as exc:
                raise SigningError('Cannot read SignPath ZIP member.') from exc
            _check_image(source.read_bytes(), signed)
            target = dist / name
            with target.open('xb') as handle:
                handle.write(signed)
            results[name] = verify(target)
    return results
