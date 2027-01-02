"""One hour of local API checks on Linux, or --week for an offline desktop week.

A real day in parts that hand their folder over is in soak_day.py."""
from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import json
import os
from pathlib import Path
import re
import stat
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.support import soak_api
from tests.support.offline_guard import offline_network


MINUTES = 60
LIMITS = {'rss_kib': 16 * 1024, 'threads': 3, 'files': 5}


def parse_status(raw):
    """Linux reports current RSS in KiB. VmHWM is a peak and never goes down."""
    if type(raw) is not bytes or len(raw) > 65536:
        raise ValueError('invalid process status')
    values = {}
    for line in raw.splitlines():
        field, _, value = line.partition(b':')
        if field not in (b'VmRSS', b'Threads'):
            continue
        unit = rb'[ \t]+kB' if field == b'VmRSS' else b''
        match = re.fullmatch(rb'[ \t]*([1-9][0-9]{0,11})' + unit + rb'[ \t]*', value)
        if not match or field in values:
            raise ValueError('invalid process counter')
        values[field] = int(match[1])
    if len(values) != 2:
        raise ValueError('missing process counter')
    return values[b'VmRSS'], values[b'Threads']


def counters():
    with open('/proc/self/status', 'rb') as stream:
        return parse_status(stream.read(65537))


def snapshot(*, count_sockets=False):
    rss, threads = counters()
    sockets = 0
    with os.scandir('/proc/self/fd') as entries:
        files = -1  # Exclude scandir's own descriptor.
        for entry in entries:
            if count_sockets:
                try:
                    sockets += stat.S_ISSOCK(entry.stat().st_mode)
                except FileNotFoundError:
                    continue
            files += 1
            if files > 1_000_000:
                raise ValueError('file limit exceeded')
    row = dict(rss_kib=rss, threads=threads, files=files)
    if count_sockets:
        row['sockets'] = sockets
    return row


def linux_children():
    # Each thread has its own list, including children started outside Python.
    count = 0
    with os.scandir('/proc/self/task') as tasks:
        for task in tasks:
            try:
                with open(os.path.join(task.path, 'children'), 'rb') as stream:
                    raw = stream.read(65537)
            except FileNotFoundError:
                if task.name == str(os.getpid()):
                    raise
                continue
            children = raw.split()
            if len(raw) > 65536 or not all(pid.isdigit() for pid in children):
                raise ValueError('invalid child list')
            count += len(children)
    return count


def mac_snapshot():
    # sys/proc_info.h: PROC_PIDTASKINFO and PROC_PIDLISTFDS. No helper process to count.
    import ctypes

    class TaskInfo(ctypes.Structure):
        _fields_ = [('virtual', ctypes.c_uint64), ('rss', ctypes.c_uint64),
                    ('times', ctypes.c_uint64 * 4), ('counters', ctypes.c_int32 * 9),
                    ('threads', ctypes.c_int32), ('running', ctypes.c_int32), ('priority', ctypes.c_int32)]

    lib, pid = ctypes.CDLL(None), os.getpid()
    info = TaskInfo()
    if lib.proc_pidinfo(pid, 4, 0, ctypes.byref(info), ctypes.sizeof(info)) != ctypes.sizeof(info):
        raise OSError('cannot read task counters')
    fds = ((ctypes.c_int32 * 2) * 4096)()
    size = lib.proc_pidinfo(pid, 1, 0, fds, ctypes.sizeof(fds))
    children = (ctypes.c_int32 * 1024)()
    count = lib.proc_listchildpids(pid, children, ctypes.sizeof(children))
    if not 0 < size < ctypes.sizeof(fds) or size % 8 or not 0 <= count < len(children):
        raise OSError('incomplete process counters')
    # Each entry is (fd, type). PROX_FDTYPE_SOCKET is 2.
    return dict(rss_kib=info.rss // 1024, threads=info.threads, files=size // 8,
                sockets=sum(fd[1] == 2 for fd in fds[:size // 8]), children=count)


def windows_snapshot():
    """The same numbers from Windows itself. `rss_kib` is the memory that belongs only to this process: Windows takes
    pages away from an idle process and gives them back, so its working set says nothing about growth."""
    import ctypes as c
    from ctypes import wintypes as w

    class Memory(c.Structure):              # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [('size', w.DWORD), ('faults', w.DWORD), ('counters', c.c_size_t * 8), ('private', c.c_size_t)]

    class Thread(c.Structure):              # THREADENTRY32
        _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('thread', w.DWORD), ('owner', w.DWORD),
                    ('priority', c.c_long * 2), ('flags', w.DWORD)]

    class Process(c.Structure):             # PROCESSENTRY32W
        _fields_ = [('size', w.DWORD), ('usage', w.DWORD), ('process', w.DWORD), ('heap', c.c_size_t),
                    ('module', w.DWORD), ('threads', w.DWORD), ('owner', w.DWORD), ('priority', c.c_long),
                    ('flags', w.DWORD), ('name', w.WCHAR * 260)]

    kernel, pid = c.WinDLL('kernel32', use_last_error=True), os.getpid()
    kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]

    def count(what, entry, first, following):
        handle, row, found = w.HANDLE(kernel.CreateToolhelp32Snapshot(what, 0)), entry(size=c.sizeof(entry)), 0
        if handle.value == w.HANDLE(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            more = first(handle, c.byref(row))
            while more:
                found += row.owner == pid
                more = following(handle, c.byref(row))
        finally:
            kernel.CloseHandle(handle)
        return found

    memory = Memory(size=c.sizeof(Memory))
    if not kernel.K32GetProcessMemoryInfo(w.HANDLE(-1), c.byref(memory), memory.size):
        raise c.WinError(c.get_last_error())
    return dict(rss_kib=memory.private // 1024, files=windows_files(c, w),
                threads=count(4, Thread, kernel.Thread32First, kernel.Thread32Next),
                children=count(2, Process, kernel.Process32FirstW, kernel.Process32NextW),
                sockets=windows_sockets(c, w, pid))


def windows_files(c, w):
    """Open handles of the kind that files, pipes and sockets are. Locks and threads come and go and are left out."""
    class Entry(c.Structure):               # PROCESS_HANDLE_TABLE_ENTRY_INFO
        _fields_ = [('handle', c.c_size_t), ('counts', c.c_size_t * 2), ('access', w.DWORD), ('kind', w.DWORD),
                    ('attributes', w.DWORD), ('reserved', w.DWORD)]

    import msvcrt
    query = c.WinDLL('ntdll').NtQueryInformationProcess
    query.argtypes, query.restype = [w.HANDLE, c.c_int, c.c_void_p, w.ULONG, c.POINTER(w.ULONG)], c.c_ulong
    with open(os.devnull, 'rb') as known:
        size, needed, status = 65536, w.ULONG(), 0xC0000004
        while size <= 1 << 24:
            raw = c.create_string_buffer(size)
            status = query(w.HANDLE(-1), 51, raw, size, c.byref(needed))      # ProcessHandleInformation
            if status != 0xC0000004:        # STATUS_INFO_LENGTH_MISMATCH
                break
            size = max(2 * size, needed.value)
        if status:
            raise OSError(f'cannot read the open handles: {status:#x}')
        many = c.c_size_t.from_buffer(raw).value
        rows = (Entry * many).from_buffer(raw, 2 * c.sizeof(c.c_size_t))
        kinds = {row.handle: row.kind for row in rows}
        file = kinds[msvcrt.get_osfhandle(known.fileno())]
        return sum(kind == file for kind in kinds.values()) - 1


def windows_sockets(c, w, pid):
    """Rows of the tables of TCP and UDP that belong to this process, for IPv4 and IPv6."""
    helper, found = c.WinDLL('iphlpapi'), 0
    # The number of the family, the call, the table with the process numbers, the size of a row and the place of the process in it.
    for family, call, table, width, place in ((2, helper.GetExtendedTcpTable, 5, 24, 20), (2, helper.GetExtendedUdpTable, 1, 12, 8),
                                              (23, helper.GetExtendedTcpTable, 5, 56, 52), (23, helper.GetExtendedUdpTable, 1, 28, 24)):
        size = w.DWORD(0)
        for _ in range(8):                  # The table can grow between the question about its size and the reading.
            raw = c.create_string_buffer(max(4, size.value))
            size = w.DWORD(len(raw))
            code = call(raw, c.byref(size), False, family, table, 0)
            if code != 122:                 # ERROR_INSUFFICIENT_BUFFER
                break
        if code:
            raise OSError(f'cannot read the table of connections: {code}')
        many = int.from_bytes(raw[:4], 'little')
        found += sum(int.from_bytes(raw[at + place:at + place + 4], 'little') == pid
                     for at in range(4, 4 + many * width, width))
    return found


def process_snapshot():
    if sys.platform == 'darwin':
        return mac_snapshot()
    if sys.platform == 'win32':
        return windows_snapshot()
    if sys.platform.startswith('linux'):
        return dict(snapshot(count_sockets=True), children=linux_children())
    raise OSError('the desktop week needs Linux, macOS or Windows')


def warm_up():
    """What the system opens once for a process and keeps does not belong to the work.

    Windows keeps \\Device\\Nsi after the first question about connections, \\Device\\Afd after the first connection of asyncio
    and \\Device\\NamedPipe after the first pipe to a program. A second round of the same opens nothing more.
    """
    async def talk():
        server = await asyncio.start_server(lambda reader, writer: writer.close(), '127.0.0.1', 0)
        async with server:
            reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
            await reader.read()
            writer.close()
            await writer.wait_closed()

    process_snapshot()
    asyncio.run(talk())
    subprocess.run([sys.executable, '-S', '-c', ''], check=True, timeout=60, stdout=subprocess.PIPE, stdin=subprocess.PIPE)


def growth(samples, limits=LIMITS, minutes=MINUTES):
    if len(samples) != minutes or minutes < MINUTES:
        raise ValueError('incomplete hour')
    growing, block = {}, minutes // 6
    for name, threshold in limits.items():
        values = [row.get(name) for row in samples]
        if any(type(value) is not int or not 0 <= value < 10**12 for value in values):
            raise ValueError('invalid sample')
        # Ignore warm-up, single spikes and a one-time increase followed by a plateau.
        blocks = [statistics.median(values[i:i+block]) for i in range(block, 6 * block, block)]
        if blocks[-1] - blocks[0] >= threshold and sum(b > a for a, b in zip(blocks, blocks[1:])) >= 3:
            growing[name] = blocks
    return growing


def sample(stop, start):
    rows = []
    for minute in range(1, MINUTES + 1):
        due = start + minute * 60
        if stop.wait(max(0, due - time.monotonic())):
            break
        if time.monotonic() - due >= 60:
            raise RuntimeError('missed a minute')
        row = dict(minute=minute, cpu_seconds=round(time.process_time(), 2), **snapshot())
        print(json.dumps(row), flush=True)
        rows.append(row)
    return rows


def main():
    snapshot()  # Check procfs before starting the workload.
    with offline_network() as attempts, tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(1) as pool:
        stop = threading.Event()
        measurements = pool.submit(sample, stop, time.monotonic())
        try:
            # Use the same live counter for the fixture's per-job log, without spawning ps for every job.
            with patch.object(soak_api, 'rss_mib', lambda: round(counters()[0] / 1024, 2)):
                soak_api.exercise(Path(folder), MINUTES * 60)
            rows = measurements.result(timeout=65)
        finally:
            stop.set()
        attempts.collect_children()
        if attempts:
            raise RuntimeError('external network attempt')
    growing = growth(rows)
    print(json.dumps(dict(sustained_growth=growing)))
    return int(bool(growing))


HANDLES = ('threads', 'files', 'sockets', 'children')
WEEK_LIMITS = dict.fromkeys(HANDLES, 0) | dict(
    rss_kib=LIMITS['rss_kib'], traced_bytes=256 * 1024, database_bytes=64 * 1024, list_bytes=4096)


def week_growth(rows, before, after):
    from proxy_workbench.desktop.profile import JOURNAL_MAX_BYTES

    if len(rows) != 8:
        raise ValueError('incomplete week')
    failures = {}
    for field, allowance in WEEK_LIMITS.items():
        delta = max(row[field] for row in rows) - rows[0][field]
        if delta > allowance:
            failures[field] = delta
    # The journal grows between rotations. The byte ceiling applies even on day one.
    journal = max(row['journal_bytes'] for row in rows)
    if journal > JOURNAL_MAX_BYTES:
        failures['journal_bytes'] = journal
    cpu = statistics.median(row['idle_cpu_percent'] for row in rows)
    if cpu > 5:
        failures['idle_cpu_percent'] = cpu
    for field in HANDLES:
        if after[field] > before[field]:
            failures['unclosed_' + field] = after[field] - before[field]
    return failures


def week():
    from tests.support import soak_week

    rows = []
    with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        before = process_snapshot()
        tracing = tracemalloc.is_tracing()
        if not tracing:
            tracemalloc.start()
        try:
            with soak_week.desktop(home) as (cycle, idle_cpu):
                for index in range(1, soak_week.WEEK + 1):
                    elapsed = cycle()
                    if elapsed != index * soak_week.CYCLE_SECONDS:
                        raise RuntimeError('unexpected virtual clock')
                    if index != 64 and index % soak_week.DAY:
                        continue
                    gc.collect()
                    idle = idle_cpu()
                    current, peak = tracemalloc.get_traced_memory()
                    row = dict(cycles=index, virtual_seconds=elapsed, idle_cpu_percent=idle,
                               traced_bytes=current, peak_bytes=peak, **process_snapshot(), **soak_week.sizes(home))
                    print(json.dumps(row), flush=True)
                    rows.append(row)
            after = process_snapshot()
        finally:
            if not tracing:
                tracemalloc.stop()
        attempts.collect_children()
        if attempts:
            raise RuntimeError('external network attempt')
    failures = week_growth(rows, before, after)
    print(json.dumps(dict(before=before, after=after, failures=failures)))
    return int(bool(failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--week', action='store_true', help='simulate seven days in one temporary profile')
    raise SystemExit(week() if parser.parse_args().week else main())
