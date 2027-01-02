"""Temporary: what are the two things that stay open on Windows?"""
import collections, ctypes as c, gc, msvcrt, os, socket, subprocess, sys, tempfile, threading
from ctypes import wintypes as w
from pathlib import Path
ROOT = Path.cwd(); sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import soak_resources
nt = c.WinDLL('ntdll')
class Entry(c.Structure):
    _fields_ = [('handle', c.c_size_t), ('counts', c.c_size_t * 2), ('access', w.DWORD), ('kind', w.DWORD), ('attributes', w.DWORD), ('reserved', w.DWORD)]
def name(handle):
    found = ['(busy)']
    def ask():
        raw = c.create_string_buffer(4096); need = w.ULONG()
        nt.NtQueryObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.ULONG, c.c_void_p]
        code = nt.NtQueryObject(w.HANDLE(handle), 1, raw, 4096, c.byref(need))
        size = int.from_bytes(raw[:2], 'little')
        found[0] = raw.raw[16:16 + size].decode('utf-16-le', 'replace') if not code else f'({code & 0xffffffff:#x})'
    thread = threading.Thread(target=ask, daemon=True); thread.start(); thread.join(.5)
    return found[0]
def names():
    gc.collect()
    with open(os.devnull, 'rb') as known:
        raw = c.create_string_buffer(1 << 20); need = w.ULONG()
        nt.NtQueryInformationProcess.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.ULONG, c.c_void_p]
        assert not nt.NtQueryInformationProcess(w.HANDLE(-1), 51, raw, 1 << 20, c.byref(need))
        rows = (Entry * c.c_size_t.from_buffer(raw).value).from_buffer(raw, 16)
        kinds = {row.handle: row.kind for row in rows}
        file = kinds.pop(msvcrt.get_osfhandle(known.fileno()))
        return collections.Counter(name(h) for h, k in kinds.items() if k == file)
last = names()
def told(title):
    global last
    now = names()
    print(title, sum(now.values()), soak_resources.process_snapshot()['files'], 'new', dict(now - last), 'gone', dict(last - now), flush=True)
    last = now
print(dict(last)); told('again')
soak_resources.warm_up(); told('warm_up'); soak_resources.warm_up(); told('warm_up 2')
import asyncio
async def talk():
    server = await asyncio.start_server(lambda r, wr: wr.close(), '127.0.0.1', 0)
    async with server:
        reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname()); await reader.read(); writer.close()
asyncio.run(talk()); told('asyncio')
import ssl; ssl.create_default_context(); told('ssl')
socket.getaddrinfo('localhost', 80); told('getaddrinfo')
import soak_day as day
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    home = Path(folder) / 'home'; home.mkdir()
    for number in (1, 2):
        day.part(home, 1, 2, Path(folder) / f'part-{number}.jsonl')
        told(f'part {number}')
