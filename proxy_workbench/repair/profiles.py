"""WSL settings and a Docker run file. Never open the Docker credentials file."""
from __future__ import annotations

import re

from .findings import digest

_FLAGS = ('dnsTunneling', 'autoProxy')
_SETTING = re.compile(r'([ \t]*(dnsTunneling|autoProxy)[ \t]*=[ \t]*)(true|false)([ \t]*(?:[#;].*)?)', re.I)


def _lines(text):
    # Split only on LF/CRLF so Unicode separators inside comments stay intact.
    return re.findall(r'[^\n]*\n|[^\n]+', text)


def _patch(text):
    """Keep comments, line endings and other sections byte for byte."""
    if len(text) > 32768 or '\0' in text or '\r' in text.replace('\r\n', ''):
        raise ValueError
    lines = _lines(text)
    nl = '\r\n' if '\r\n' in text else '\n'
    start = end = None
    edits, found = [], set()
    for i, line in enumerate(lines):
        body = line.strip().lstrip('\ufeff')
        if body.startswith('['):
            section = re.fullmatch(r'\[([\w.-]+)\][ \t]*(?:[#;].*)?', body)
            if not section:
                raise ValueError
            if start is not None and end is None:
                end = i
            if section[1].lower() == 'wsl2':
                if start is not None:
                    raise ValueError
                start = i
        elif start is not None and end is None:
            key = body.partition('=')[0].strip().lower()
            if key in ('dnstunneling', 'autoproxy'):
                match = _SETTING.fullmatch(line.rstrip('\r\n'))
                if not match or key in found:
                    raise ValueError
                found.add(key)
                if match[3].lower() != 'true':
                    pos = match.start(3)
                    edits.append([i, pos, match[3]])
                    lines[i] = line[:pos] + 'true' + line[match.end(3):]
    insert = end if end is not None else len(lines)
    additions = ([] if start is not None else ['[wsl2]']) + [k + '=true' for k in _FLAGS if k.lower() not in found]
    offset = len(''.join(lines[:insert]))
    added = ''
    if additions:
        if insert and not lines[insert - 1].endswith('\n'):
            added = nl
        added += nl.join(additions) + nl
        lines.insert(insert, added)
    result = ''.join(lines)
    if len(result) > 32768:                    # Undo must be able to read the edited file too.
        raise ValueError
    return result, [edits, offset, len(added)]


def _unpatch(text, data):
    edits, offset, count, absent = data
    if (type(edits) is not list or len(edits) > 2 or type(absent) is not bool
            or type(offset) is not int or type(count) is not int or not 0 <= offset <= offset + count <= len(text)):
        raise ValueError
    lines = _lines(text[:offset] + text[offset + count:])
    for i, pos, old in edits:
        if (type(i) is not int or type(pos) is not int or type(old) is not str or old.lower() != 'false'
                or not 0 <= i < len(lines) or not 0 <= pos < len(lines[i])):
            raise ValueError
        lines[i] = lines[i][:pos] + old + lines[i][pos + 4:]
    original = ''.join(lines)
    if (absent and original) or _patch(original) != (text, data[:3]):
        raise ValueError
    return None if absent else original


def wsl(host, report):
    from proxy_workbench.integrations.dev import tool_files

    path = host.home / '.wslconfig'
    before = tool_files.read(path)
    text = before[0]
    target, edits = _patch(text or '')
    change = text != target

    def write(value, patch):
        new = target if change else _unpatch(text, patch)
        if digest(new) != value:
            raise ValueError
        tool_files.write(path, before, new)

    report.add('wsl', 'possible' if change else 'ready', '.wslconfig', value=digest(text), target=digest(target),
               patch=[*edits, text is None], write=write, allowed=change)


def _docker_file(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError
    # Docker Desktop provides this name. Engine on Linux needs --add-host.
    return ''.join(f'{key}=http://host.docker.internal:{port}\n'
                   for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'))


def docker(host, report):
    from proxy_workbench.integrations.dev import tool_files

    path = host.directory / 'docker-proxy.list'
    before = tool_files.read(path)
    current = None
    if before[0] is not None:
        match = re.match(r'HTTP_PROXY=http://host\.docker\.internal:([0-9]{1,5})\n', before[0])
        if not match or before[0] != _docker_file(int(match[1])):
            raise ValueError
        current = int(match[1])
    def write(value):
        if current is not None and value is not None or current is None and value != host.port:
            raise ValueError
        tool_files.write(path, before, _docker_file(value) if value is not None else None)

    if host.environ.get('DOCKER_HOST') or host.environ.get('DOCKER_CONTEXT') or host.environ.get('DOCKER_CONFIG'):
        if not current:
            report.add('docker', 'custom', value=None, target=host.port, write=write, allowed=False)
            return
        report.add('docker', 'custom')
    if not current and not (host.home / '.docker').is_dir():
        report.add('docker', 'off', value=None, target=host.port, write=write, allowed=False)
        return

    state = 'ready' if current else 'possible'
    report.add('docker', state, f'host.docker.internal:{current or host.port}', value=current, target=host.port,
               write=write, allowed=current is None)
