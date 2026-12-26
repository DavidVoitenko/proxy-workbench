"""Pure-stdlib PNG inspector for store asset verification."""
from __future__ import annotations

from pathlib import Path
import struct
import zlib

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def inspect_png(source: Path | bytes | bytearray) -> dict:
    """Validate PNG structure, chunk CRCs, dimensions, bit depth, and alpha channel.

    Raises ValueError for truncated, corrupt, or non-PNG inputs.
    """
    if isinstance(source, Path):
        data = source.read_bytes()
    else:
        data = bytes(source)

    if len(data) < len(PNG_SIGNATURE) + 12 or not data.startswith(PNG_SIGNATURE):
        raise ValueError('Not a PNG file (bad signature or truncated header)')

    offset = len(PNG_SIGNATURE)
    chunks: list[bytes] = []
    width = height = bit_depth = color_type = 0
    has_trns = False
    has_idat = False

    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError('Truncated PNG chunk header')
        length = struct.unpack_from('>I', data, offset)[0]
        chunk_type = data[offset + 4:offset + 8]
        chunk_data_start = offset + 8
        chunk_data_end = chunk_data_start + length
        crc_end = chunk_data_end + 4
        if crc_end > len(data):
            raise ValueError(f'Truncated PNG chunk {chunk_type!r}')

        payload_for_crc = data[offset + 4:chunk_data_end]
        expected_crc = struct.unpack_from('>I', data, chunk_data_end)[0]
        actual_crc = zlib.crc32(payload_for_crc) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            raise ValueError(f'PNG CRC mismatch in chunk {chunk_type!r}')

        if not chunks:
            if chunk_type != b'IHDR' or length != 13:
                raise ValueError('PNG must start with a 13-byte IHDR chunk')
            width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack_from(
                '>IIBBBBB', data, chunk_data_start
            )
            if width <= 0 or height <= 0:
                raise ValueError('Invalid PNG dimensions')
            if comp != 0 or flt != 0 or interlace not in (0, 1):
                raise ValueError('Invalid PNG compression/filter/interlace fields')
        elif chunk_type == b'IHDR':
            raise ValueError('Duplicate IHDR chunk')
        elif chunk_type == b'tRNS':
            has_trns = True
        elif chunk_type == b'IDAT':
            has_idat = True
        elif chunk_type == b'IEND':
            if length != 0:
                raise ValueError('IEND chunk must be empty')
            offset = crc_end
            chunks.append(chunk_type)
            break

        chunks.append(chunk_type)
        offset = crc_end

    if offset != len(data):
        raise ValueError('Trailing bytes after PNG IEND chunk')
    if not chunks or chunks[0] != b'IHDR' or chunks[-1] != b'IEND':
        raise ValueError('PNG missing required IHDR or IEND chunk')
    if not has_idat:
        raise ValueError('PNG missing IDAT image data')

    has_alpha = color_type in (4, 6) or has_trns
    return {
        'width': width,
        'height': height,
        'bit_depth': bit_depth,
        'color_type': color_type,
        'has_alpha': has_alpha,
        'bytes': len(data),
    }
