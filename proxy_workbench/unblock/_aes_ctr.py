"""AES-256-CTR as one continuous stream, which MTProto obfuscation needs.

`cryptography` is a dependency of the project and is used first. A build where
it cannot be loaded falls back to the cipher of the operating system, and then
to a pure Python version. All three keep their position between updates.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import functools
import sys
import weakref


_WRAP = (1 << 128) - 1
_BATCH = 64                                 # blocks; short packets reuse one keystream batch


def xor(left, right):
    """XOR of two equally long byte strings at C speed."""
    return (int.from_bytes(left, 'little') ^ int.from_bytes(right, 'little')).to_bytes(len(left), 'little')


class _Counter:
    """CTR mode over a function that encrypts whole blocks."""

    def __init__(self, blocks, iv):
        self._blocks, self._next, self._rest = blocks, int.from_bytes(iv, 'big'), b''

    def update(self, data):
        missing = len(data) - len(self._rest)
        if missing > 0:
            count, first = max(_BATCH, (missing + 15) // 16), self._next
            counters = b''.join([((first + i) & _WRAP).to_bytes(16, 'big') for i in range(count)])
            self._rest += self._blocks(counters)
            self._next = (first + count) & _WRAP
        pad, self._rest = self._rest[:len(data)], self._rest[len(data):]
        return xor(data, pad)


# --- pure Python -----------------------------------------------------------

def _double(value):
    return (value << 1) ^ (0x11b if value & 0x80 else 0)


@functools.cache
def _tables():
    """The S-box and the S-box multiplied by two, as `bytes.translate` tables."""
    exp, value = [], 1
    for _ in range(255):                    # powers of the generator 3
        exp.append(value)
        value ^= _double(value)
    box = bytearray(256)
    box[0] = 0x63
    for power, value in enumerate(exp):
        inverse, spread = exp[-power % 255], 0
        for shift in range(5):              # the affine map adds five rotated copies
            spread ^= inverse << shift
        box[value] = ((spread ^ spread >> 8) & 0xff) ^ 0x63
    return bytes(box), bytes(_double(v) for v in box)


def _round_keys(key):
    box, _ = _tables()
    words, constant = [key[i:i + 4] for i in range(0, 32, 4)], 1
    for index in range(8, 60):
        word = words[-1]
        if index % 8 == 0:
            word = (word[1:] + word[:1]).translate(box)
            word = bytes([word[0] ^ constant]) + word[1:]
            constant = _double(constant)
        elif index % 8 == 4:
            word = word.translate(box)
        words.append(xor(word, words[-8]))
    flat = b''.join(words)
    return [flat[i:i + 16] for i in range(0, 240, 16)]


def _python(key, iv):
    """Encrypts many blocks at once: one byte string per position of the state."""
    box, box2 = _tables()
    keys = _round_keys(key)

    def blocks(data):
        count = len(data) // 16
        ones = int.from_bytes(b'\1' * count, 'little')

        def number(plane):
            return int.from_bytes(plane, 'little')

        state = [(number(data[i::16]) ^ ones * keys[0][i]).to_bytes(count, 'little') for i in range(16)]
        for step in range(1, 15):
            # SubBytes and ShiftRows, then MixColumns except in the last round.
            shifted = [state[(i + 4 * (i % 4)) % 16] for i in range(16)]
            single = [number(plane.translate(box)) for plane in shifted]
            if step < 14:
                double = [number(plane.translate(box2)) for plane in shifted]
                mixed = []
                for i in range(16):
                    base = i - i % 4
                    a, b, c = (base + (i + k) % 4 for k in (1, 2, 3))
                    mixed.append(double[i] ^ double[a] ^ single[a] ^ single[b] ^ single[c])
            else:
                mixed = single
            state = [(mixed[i] ^ ones * keys[step][i]).to_bytes(count, 'little') for i in range(16)]
        result = bytearray(len(data))
        for i, plane in enumerate(state):
            result[i::16] = plane
        return bytes(result)

    return _Counter(blocks, iv)


# --- the cipher of the operating system ------------------------------------

@functools.cache
def _common_crypto():
    lib, size = ctypes.CDLL('/usr/lib/libSystem.dylib'), ctypes.c_size_t
    lib.CCCrypt.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, size,
                            ctypes.c_char_p, ctypes.c_char_p, size, ctypes.c_void_p, size, ctypes.POINTER(size)]
    return lib


def _macos_blocks(key):
    """The CTR mode of CommonCrypto carries only into 64 bits of the counter, so ECB is used."""
    lib = _common_crypto()

    def blocks(data):
        out, moved = ctypes.create_string_buffer(len(data)), ctypes.c_size_t()
        # kCCEncrypt, kCCAlgorithmAES, kCCOptionECBMode
        if (lib.CCCrypt(0, 0, 2, key, len(key), None, data, len(data), out, len(data), ctypes.byref(moved))
                or moved.value != len(data)):
            raise OSError('AES failed')
        return out.raw

    return blocks


class _OpenSSL:
    """Linux and other systems with a shared libcrypto."""

    @staticmethod
    @functools.cache
    def library():
        for name in ('libcrypto.so.3', 'libcrypto.so.1.1', None):
            try:                            # the search runs external tools, so it comes last
                lib = ctypes.CDLL(name or ctypes.util.find_library('crypto') or 'libcrypto.so')
                break
            except OSError:
                if name is None:
                    raise
        pointer, number = ctypes.c_void_p, ctypes.c_int
        lib.EVP_CIPHER_CTX_new.restype = lib.EVP_aes_256_ctr.restype = pointer
        lib.EVP_CIPHER_CTX_free.argtypes = [pointer]
        lib.EVP_CIPHER_CTX_free.restype = None
        lib.EVP_EncryptInit_ex.argtypes = [pointer, pointer, pointer, ctypes.c_char_p, ctypes.c_char_p]
        lib.EVP_EncryptUpdate.argtypes = [pointer, pointer, ctypes.POINTER(number), ctypes.c_char_p, number]
        return lib

    def __init__(self, key, iv):
        lib = self.library()
        self._lib, self._ref = lib, lib.EVP_CIPHER_CTX_new()
        if not self._ref:
            raise OSError('AES is unavailable')
        weakref.finalize(self, lib.EVP_CIPHER_CTX_free, self._ref)
        if lib.EVP_EncryptInit_ex(self._ref, lib.EVP_aes_256_ctr(), None, key, iv) != 1:
            raise OSError('AES is unavailable')

    def update(self, data):
        data, moved = bytes(data), ctypes.c_int()
        out = ctypes.create_string_buffer(len(data) + 16)
        if (self._lib.EVP_EncryptUpdate(self._ref, out, ctypes.byref(moved), data, len(data)) != 1
                or moved.value != len(data)):
            raise OSError('AES failed')
        return out.raw[:len(data)]


@functools.cache
def _bcrypt():
    lib, pointer, size = ctypes.WinDLL('bcrypt.dll'), ctypes.c_void_p, ctypes.c_ulong
    lib.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(pointer), ctypes.c_wchar_p, ctypes.c_wchar_p, size]
    lib.BCryptSetProperty.argtypes = [pointer, ctypes.c_wchar_p, pointer, size, size]
    lib.BCryptGenerateSymmetricKey.argtypes = [pointer, ctypes.POINTER(pointer), pointer, size,
                                               ctypes.c_char_p, size, size]
    lib.BCryptEncrypt.argtypes = [pointer, ctypes.c_char_p, size, pointer, pointer, size, pointer, size,
                                  ctypes.POINTER(size), size]
    lib.BCryptDestroyKey.argtypes = [pointer]
    algorithm, mode = pointer(), ctypes.create_unicode_buffer('ChainingModeECB')
    if (lib.BCryptOpenAlgorithmProvider(ctypes.byref(algorithm), 'AES', None, 0)
            or lib.BCryptSetProperty(algorithm, 'ChainingMode', mode, ctypes.sizeof(mode), 0)):
        raise OSError('AES is unavailable')
    return lib, algorithm


class _WindowsKey:
    """CNG has no CTR mode, so the counter blocks go through ECB."""

    def __init__(self, key):
        self._lib, algorithm = _bcrypt()
        self._ref = ctypes.c_void_p()
        if self._lib.BCryptGenerateSymmetricKey(algorithm, ctypes.byref(self._ref), None, 0, key, len(key), 0):
            raise OSError('AES is unavailable')
        weakref.finalize(self, self._lib.BCryptDestroyKey, self._ref)

    def blocks(self, data):
        out, moved = ctypes.create_string_buffer(len(data)), ctypes.c_ulong()
        if (self._lib.BCryptEncrypt(self._ref, data, len(data), None, None, 0, out, len(data),
                                    ctypes.byref(moved), 0) or moved.value != len(data)):
            raise OSError('AES failed')
        return out.raw


def _system(key, iv):
    if sys.platform == 'win32':
        return _Counter(_WindowsKey(key).blocks, iv)
    if sys.platform == 'darwin':
        return _Counter(_macos_blocks(key), iv)
    return _OpenSSL(key, iv)


def _cryptography(key, iv):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    return Cipher(algorithms.AES(key), modes.CTR(iv)).encryptor()


BACKENDS = {'cryptography': _cryptography, 'system': _system, 'python': _python}


@functools.cache
def works(name):
    try:
        BACKENDS[name](bytes(32), bytes(16)).update(bytes(17))
    except Exception:                       # a missing or damaged native library is only a reason to go on
        return False
    return True


def stream(key, iv, backend=None):
    """One direction of a connection. `update(data)` continues where the previous call stopped."""
    if len(key) != 32 or len(iv) != 16:
        raise ValueError('AES-256-CTR needs a 32-byte key and a 16-byte counter')
    return BACKENDS[backend or next(filter(works, BACKENDS))](bytes(key), bytes(iv))
