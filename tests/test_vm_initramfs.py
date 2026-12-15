"""Read the synthetic guest archives in memory without invoking a guest or host archiver."""

import gzip
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packaging'))

from vm_lab import initramfs


# Independent newc fixture, including an old executable longer than its replacement.
_OLD = (
    b'07070100000001000081ed0000000000000000000000010000000000000008'
    b'000000000000000000000000000000000000000500000000init\0\0old init'
    b'07070100000002000081ed0000000000000000000000010000000000000004'
    b'000000000000000000000000000000000000000c00000000bin/busybox\0\0\0keep'
    b'07070100000000000000000000000000000000000000010000000000000000'
    b'000000000000000000000000000000000000000b00000000TRAILER!!!\0\0\0\0'
)
_BASE = gzip.compress(_OLD.ljust(512, b'\0'), mtime=0)
_FILES = {'init': b'new', 'run/pwb/core': b'\x7fELF\0'}


class InitramfsTests(unittest.TestCase):
    def read_newc(self, data):
        stream = io.BytesIO(data)
        entries = {}
        inodes = set()
        while True:
            self.assertEqual(stream.tell() % 4, 0)
            self.assertEqual(stream.read(6), b'070701')
            fields = [int(stream.read(8), 16) for _ in range(13)]
            inode, mode, uid, gid, links, mtime, size, major, minor, rmajor, rminor, namesize, crc = fields
            self.assertFalse(any((uid, gid, mtime, major, minor, rmajor, rminor, crc)))
            name = stream.read(namesize)
            self.assertEqual(name.index(b'\0'), namesize - 1)
            name = name[:-1].decode('ascii')
            while stream.tell() % 4:
                self.assertEqual(stream.read(1), b'\0')
            body = stream.read(size)
            self.assertEqual(len(body), size)
            while stream.tell() % 4:
                self.assertEqual(stream.read(1), b'\0')
            if name == 'TRAILER!!!':
                self.assertEqual((mode, size), (0, 0))
                self.assertFalse(stream.read().strip(b'\0'))
                return entries
            self.assertNotIn(name, entries)
            self.assertNotIn(inode, inodes)
            inodes.add(inode)
            self.assertEqual(links, 2 if mode & 0o040000 else 1)
            entries[name] = (mode, body)

    def test_overlay(self):
        files = {**_FILES, 'run/pwb/abc.json': b'{}', 'run/pwb/empty': b'', 'run/pwb/_a-b': b'x'}
        for padding in range(4):
            with self.subTest(padding=padding):
                base = _BASE + bytes(padding)
                result = initramfs.build(base, files)
                offset = (len(base) + 3) & ~3
                self.assertEqual(result[:offset], base.ljust(offset, b'\0'))
                overlay = result[offset:]
                self.assertEqual(overlay[:8], b'\x1f\x8b\x08\x00' + bytes(4))
                original = self.read_newc(gzip.decompress(base))
                self.assertEqual(original['init'], (0o100755, b'old init'))
                extra = self.read_newc(gzip.decompress(overlay))
                self.assertEqual(extra, {
                    'run': (0o040755, b''), 'run/pwb': (0o040700, b''),
                    'init': (0o100700, b'new'), 'run/pwb/core': (0o100700, b'\x7fELF\0'),
                    'run/pwb/abc.json': (0o100600, b'{}'), 'run/pwb/empty': (0o100600, b''),
                    'run/pwb/_a-b': (0o100600, b'x'),
                })
                combined = original | extra
                self.assertEqual(combined['init'], (0o100700, b'new'))
                self.assertEqual(combined['bin/busybox'], (0o100755, b'keep'))
                self.assertEqual(result, initramfs.build(base, dict(reversed(files.items()))))

    def test_rejects_bad_base_format(self):
        for base in (b'', _OLD, b'\x1f\x8b', gzip.compress(b'no cpio')):
            with self.subTest(base=base[:6]), self.assertRaises(ValueError):
                initramfs.build(base, _FILES)

    def test_rejects_unsafe_paths(self):
        for path in ('', '/init', './init', 'run', 'run/pwb', 'bin/sh', 'run//pwb/file',
                     'run/pwb/', 'run/pwb/.', 'run/pwb/..', 'run/pwb/../init', 'run/pwb/a/b',
                     'run/pwb/a\\b', 'run/pwb/b\0c', 'run/pwb/a\n', 'run/pwb/' + 'a' * 256):
            with self.subTest(path=path), self.assertRaises(ValueError):
                initramfs.build(_BASE, {**_FILES, path: b'data'})

    def test_programs(self):
        for path in _FILES:
            files = _FILES.copy()
            del files[path]
            with self.subTest(missing=path), self.assertRaises(ValueError):
                initramfs.build(_BASE, files)
            with self.subTest(empty=path), self.assertRaises(ValueError):
                initramfs.build(_BASE, {**_FILES, path: b''})
            with self.subTest(nonexecutable=path), self.assertRaises(ValueError):
                initramfs.build(_BASE, _FILES, executable=tuple(files))
        programs = (*_FILES, 'run/pwb/helper')
        with self.assertRaises(ValueError):
            initramfs.build(_BASE, _FILES, executable=programs)
        base = _BASE.ljust(512, b'\0')
        result = initramfs.build(base, {**_FILES, 'run/pwb/helper': b'x'}, executable=programs)
        self.assertEqual(self.read_newc(gzip.decompress(result[len(base):]))['run/pwb/helper'],
                         (0o100700, b'x'))
