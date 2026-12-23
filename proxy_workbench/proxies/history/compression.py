"""One gzip member containing a byte-for-byte copy of a verified cold SQLite file."""
from __future__ import annotations

import hashlib
import zlib

MAX_RAW_BYTES = 1 << 30
_CHUNK = 128 * 1024
_GZIP = 16 + zlib.MAX_WBITS


def unpack(path, metadata, *, error_cls, output=None):
    """Bound each decode and the entire stream, including when verifying without a file."""
    remaining = metadata['uncompressed_bytes']
    if type(remaining) is not int or not 0 < remaining <= MAX_RAW_BYTES:
        raise error_cls('Unsupported cold history size.')
    sha = hashlib.sha256()
    decoder = zlib.decompressobj(_GZIP)
    try:
        with path.open('rb') as src:
            while chunk := src.read(_CHUNK):
                while chunk:
                    data = decoder.decompress(chunk, min(_CHUNK, remaining + 1))
                    if len(data) > remaining or decoder.unused_data:
                        raise error_cls('Excess data in compressed cold history.')
                    remaining -= len(data)
                    sha.update(data)
                    if output is not None:
                        output.write(data)
                    chunk = decoder.unconsumed_tail
    except zlib.error:
        raise error_cls('Invalid compressed cold history.') from None
    if not decoder.eof or remaining or sha.hexdigest() != metadata['uncompressed_sha256']:
        raise error_cls('Compressed history does not reproduce the original cold database.')


def pack(raw, destination, *, size, sha256, error_cls):
    if not 0 < size <= MAX_RAW_BYTES:
        raise error_cls('Cold history is too large for compression. Preview without --compress-cold.')
    metadata = dict(compression='gzip', uncompressed_bytes=size, uncompressed_sha256=sha256)
    encoder = zlib.compressobj(wbits=_GZIP)
    with raw.open('rb') as src, destination.open('xb') as dst:
        while chunk := src.read(_CHUNK):
            dst.write(encoder.compress(chunk))
        dst.write(encoder.flush())
    if destination.stat().st_size >= size:
        raise error_cls('No compression savings. Preview without --compress-cold.')
    unpack(destination, metadata, error_cls=error_cls)
    return metadata
