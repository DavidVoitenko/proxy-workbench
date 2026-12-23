"""Publish a short-lived, read-only proxy_pool hash on a private Redis 7+ Unix socket."""
from __future__ import annotations

from datetime import datetime
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import stat
import threading
import time


MAX_ROWS = 1000
MAX_TTL = 900
_NAME = re.compile(r'pwb:[A-Za-z0-9][A-Za-z0-9_.-]{0,63}')
_FIELDS = frozenset(('proxy', 'https', 'region', 'source', 'check_count', 'fail_count',
                     'last_status', 'last_time', 'anonymous'))
_LOCK = threading.Lock()
# No marker field in the hash: proxy_pool treats every field as a proxy.
# Keep only the expiry and change detector of acknowledged writes in this process.
_owned = {}


class RedisError(ValueError):
    """Report only fixed codes, never a path, server message or record."""


# Check the complete previous image before touching any field. Redis isolates
# the script from readers and competing writers. Check ACLs before the first
# write because a Lua runtime error would not roll back earlier commands.
_PUBLISH = b"""
local key = KEYS[1]
local previous, deadline = tonumber(ARGV[1]), tonumber(ARGV[3])
local count = (#ARGV - 3) / 2
local exists = redis.call('EXISTS', key) == 1
if previous > 0 and (not exists or ARGV[2] == '') then return -1 end
if exists then
    if previous <= 0 or redis.call('PEXPIRETIME', key) ~= previous
        or redis.call('TYPE', key).ok ~= 'hash' or redis.call('HLEN', key) > 1000 then
        return -1
    end
    local fields = redis.call('HKEYS', key)
    table.sort(fields)
    local parts = {}
    for _,field in ipairs(fields) do
        if #field > 21 or redis.call('HSTRLEN', key, field) > 512 then return -1 end
        local value = redis.call('HGET', key, field)
        parts[#parts+1] = #field .. ':' .. field .. #value .. ':' .. value
    end
    if redis.sha1hex(table.concat(parts)) ~= ARGV[2] then return -1 end
end
if count == 0 then
    if exists then redis.call('DEL', key) end
    return 0
end
if not redis.acl_check_cmd('HSET', key, unpack(ARGV, 4))
    or not redis.acl_check_cmd('PEXPIREAT', key, ARGV[3])
    or (exists and not redis.acl_check_cmd('DEL', key)) then return -3 end
local now = redis.call('TIME')
local remaining = deadline - now[1] * 1000 - math.floor(now[2] / 1000)
if remaining <= 0 or remaining > 900000 then return -2 end
if exists then redis.call('DEL', key) end
redis.call('HSET', key, unpack(ARGV, 4))
redis.call('PEXPIREAT', key, ARGV[3])
return count
"""


def _snapshot(rows):
    if type(rows) is not list or len(rows) > MAX_ROWS:
        raise RedisError('invalid_rows')
    fields = {}
    for row in rows:
        if type(row) is not dict or row.keys() != _FIELDS:
            raise RedisError('invalid_row')
        row = row.copy()
        address = row['proxy']
        if (type(address) is not str or len(address) > 21 or address in fields
                or type(row['https']) is not bool or type(row['source']) is not str
                or row['source'] != 'workbench' or type(row['anonymous']) is not str or row['anonymous'] != ''
                or type(row['region']) is not str or not re.fullmatch(r'(?:[A-Z]{2})?', row['region'])
                or any(type(row[k]) is not int or row[k] != value for k, value in (
                    ('last_status', 1), ('check_count', 1), ('fail_count', 0)))
                or type(row['last_time']) is not str or len(row['last_time']) != 19):
            raise RedisError('invalid_row')
        host, _, port = address.partition(':')
        try:
            if (str(ipaddress.IPv4Address(host)) != host or not re.fullmatch('[1-9][0-9]{0,4}', port)
                    or int(port) > 65535
                    or datetime.fromisoformat(row['last_time']).isoformat(' ') != row['last_time']):
                raise ValueError
        except ValueError:
            raise RedisError('invalid_row') from None
        fields[address] = json.dumps(row, sort_keys=True, separators=(',', ':')).encode('ascii')
    parts = []
    digest = hashlib.sha1(usedforsecurity=False)  # Matches Redis sha1hex, not an authenticator.
    for field, value in sorted(fields.items()):
        parts.extend((field.encode('ascii'), value))
        digest.update(f'{len(field)}:{field}{len(value)}:'.encode('ascii') + value)
    return parts, digest.hexdigest().encode('ascii')


def _eval(path, args):
    request = [f'*{len(args)}\r\n'.encode('ascii')]
    for part in args:
        request.extend((f'${len(part)}\r\n'.encode('ascii'), part, b'\r\n'))
    end = time.monotonic() + 2
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(2)
        conn.connect(str(path))
        conn.sendall(b''.join(request))
        response = b''
        while len(response) < 32 and b'\r\n' not in response:
            conn.settimeout(max(0, end - time.monotonic()))
            chunk = conn.recv(32 - len(response))
            if not chunk or (not response and chunk.startswith(b'-')):
                break
            response += chunk
    if not re.fullmatch(rb':-?[0-9]{1,4}\r\n', response):
        raise RedisError('redis_unavailable')
    return int(response[1:-2])


def push(socket_path, name, rows, *, ttl):
    """Replace one dedicated hash. The caller supplies remaining freshness in seconds."""
    if type(name) is not str or not _NAME.fullmatch(name):
        raise RedisError('invalid_name')
    if type(ttl) not in (int, float) or not 0 <= ttl <= MAX_TTL or (rows and ttl <= 0):
        raise RedisError('invalid_ttl')
    start = time.time_ns() // 1_000_000
    deadline = start + int(ttl * 1000)
    parts, digest = _snapshot(rows)
    if os.name != 'posix' or not isinstance(socket_path, (str, Path)):
        raise RedisError('invalid_socket')
    path = Path(socket_path)
    if not path.is_absolute():
        raise RedisError('invalid_socket')
    with _LOCK:
        try:
            info = path.lstat()
            directory = path.parent.lstat()
            if (not stat.S_ISSOCK(info.st_mode) or not stat.S_ISDIR(directory.st_mode)
                    or info.st_uid != os.getuid() or directory.st_uid != os.getuid()
                    or info.st_mode & 0o077 or directory.st_mode & 0o022):
                raise RedisError('invalid_socket')
            identity = (os.getpid(), info.st_dev, info.st_ino, name)
            now = time.time_ns() // 1_000_000
            for key, (until, _) in list(_owned.items()):
                if until <= now:
                    del _owned[key]
            if parts and deadline <= now:
                raise RedisError('expired')
            previous, proof = _owned.get(identity, (0, b''))
            answer = _eval(path, [b'EVAL', _PUBLISH, b'1', name.encode('ascii'), str(previous).encode('ascii'),
                                  proof, str(deadline).encode('ascii'), *parts])
        except RedisError:
            raise
        except (OSError, ValueError):
            raise RedisError('redis_unavailable') from None
        if answer == -1:
            if previous:
                # A known conflict invalidates the lease until its old deadline,
                # even if another writer later removes or reverts its edits.
                _owned[identity] = (previous, b'')
            raise RedisError('key_conflict')
        if answer == -2:
            raise RedisError('expired')
        if answer != len(parts) // 2:
            raise RedisError('redis_unavailable')
        if answer:
            _owned[identity] = (deadline, digest)
        else:
            _owned.pop(identity, None)
        return answer
