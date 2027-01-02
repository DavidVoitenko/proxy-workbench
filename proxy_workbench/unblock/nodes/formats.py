"""Nodes from anything a person can paste: links, subscriptions and files of other clients.

`parse` recognizes the format itself and reads one entry at a time, so a broken
entry is reported and the rest still work. Text is never fetched, executed or
quoted in an error: a `Skip` holds a line number and a code.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from itertools import islice
import json
import re
from urllib.parse import urlsplit
import zlib

from . import links, modern, openvpn
from .model import MAX_NODES, Node, UnblockError, host, port, unique
from .options import certificate_pin, seconds
from .proxy_lines import Plain, Skip, plain, split_plain        # noqa: F401  (part of what this module offers)


MAX_BYTES = 8 * 1024 * 1024
MAX_LINES = 400_000
#: Entries read from one text, good or bad. A hostile list ends here and not after minutes.
MAX_ENTRIES = 50_000
#: Values of `Parsed.kind`. `base64` is an encoded list of links.
KINDS = ('links', 'base64', 'clash', 'sing-box', 'xray', 'sip008', 'wireguard', 'amneziawg', 'amnezia', 'openvpn')
_SCHEMES = '|'.join(re.escape(scheme) for scheme in links.SCHEMES if not scheme.startswith('http'))
_LINK = re.compile(rf'(?<![A-Za-z0-9+.-])(?:{_SCHEMES})://', re.I)
#: Links of other applications that carry the address of a subscription.
_IMPORTS = ('sub', 'ssconf', 'clash', 'clashmeta', 'sing-box', 'hiddify', 'v2rayng', 'v2raytun', 'happ', 'streisand')


@dataclass(frozen=True)
class Parsed:
    nodes: tuple[Node, ...]
    skipped: tuple[Skip, ...]
    kind: str


class _Full(Exception):
    """A limit is reached. The rest of the text is not read."""


class _Found:
    """Collects nodes and reasons. `kind` is the outermost recognized format."""

    def __init__(self, source):
        self.source, self.kind, self.nodes, self.skipped, self._keys = source, None, [], [], set()
        self.entries, self.room = 0, MAX_BYTES      # What may still come out of compressed keys.

    def skip(self, line, code):
        if len(self.skipped) < MAX_NODES:
            self.skipped.append(Skip(line, code))

    def add(self, line, build, *args):
        """Run one builder. It returns a node, a list of nodes or None for a service entry."""
        self.entries += 1
        if self.entries > MAX_ENTRIES:
            self.stop(line)
        try:
            nodes = build(*args)
        except UnblockError as exc:
            return self.skip(line, exc.code)
        except links.BROKEN:
            return self.skip(line, 'invalid_entry')
        nodes = nodes if type(nodes) is list else [nodes] if nodes else ()
        self.entries += len(nodes[1:])
        for node in nodes:
            if self.source == 'public' and node.kind == 'ssh' and {'private-key', 'host-key'} & node.options.keys():
                self.skip(line, 'unsupported_key_file')     # Only the core can check a key, and a bad one stops it.
                continue
            if self.source == 'public' and node.kind == 'openvpn':      # It holds the key of a person. A list has none to give.
                self.skip(line, 'unsupported_type')
                continue
            if node.key in self._keys:
                self.skip(line, 'duplicate')
                continue
            if len(self.nodes) == MAX_NODES:
                self.stop(line)
            self._keys.add(node.key)
            self.nodes.append(node if node.source == self.source else Node(node.name, node.options, self.source))

    def stop(self, line):
        self.skipped.append(Skip(line, 'too_many_nodes'))
        raise _Full


def parse(text, source='personal') -> Parsed:
    """Read a paste, a subscription body or a file.

    Raises `too_large`, or `nothing_recognized` with the first reason in `detail`.
    Copies of a node are skipped as `duplicate`. What comes after `MAX_NODES` nodes
    or `MAX_ENTRIES` entries is left out and reported once as `too_many_nodes`.
    """
    if source not in ('personal', 'public'):
        raise UnblockError('invalid_field', 'source')
    if not isinstance(text, (str, bytes, bytearray)):
        raise UnblockError('nothing_recognized')
    if len(text) > MAX_BYTES:
        raise UnblockError('too_large')
    if not isinstance(text, str):
        wide = text[:2] in (b'\xff\xfe', b'\xfe\xff')
        text = bytes(text).decode('utf-16' if wide else 'utf-8-sig', errors='replace')
    found = _Found(source)
    try:
        _read(text, found, 0)
    except _Full:
        pass
    except links.BROKEN:                    # A damaged container. Its entries fail one by one in `add`.
        found.skip(None, 'invalid_entry')
    if not found.nodes:
        raise UnblockError('nothing_recognized', found.skipped[0].code if found.skipped else None)
    return Parsed(tuple(unique(found.nodes)), tuple(found.skipped), found.kind)


def _read(text, found, depth):
    text = text.lstrip('\ufeff')
    if '\r' in text:
        text = text.replace('\r\n', '\n').replace('\r', '\n')
    if text.count('\n') > MAX_LINES:
        raise UnblockError('too_large')
    head = text.lstrip()
    if not head:
        return
    if re.search(r'^[ \t]*\[(?:Interface|Peer)\][ \t]*$', text, re.M | re.I) and head[:1] != '{':
        return _read_conf(text, found)
    if head[:1] not in ('{', '[') and openvpn.looks(text):
        return _read_openvpn(text, found)
    if head[:1] in ('{', '['):
        try:
            value = _json(head)
        except links.BROKEN:
            value = _yaml(text)             # A Clash file may also be one flow collection.
        if value is not None:
            return _read_json(value, found)
    if re.search(r'^[ \t]*["\']?(?:proxies|Proxy)["\']?[ \t]*:', text, re.M):
        return _read_clash(text, found)
    if re.match(r'(?:[ \t]*(?:#.*)?\n)*[ \t]*-[ \t]+(?:\{[ \t]*)?["\']?[a-z-]+["\']?:[ \t]', text):
        return _read_clash('proxies:\n' + text, found, offset=1)
    rows = [row for row in head.split('\n') if row.strip()]
    apart = len(rows) > 1 and all(_LINK.match(_unpack(row) or '') for row in rows)      # Encoded line by line.
    packed = _unpack(head) if '://' not in text and not apart else None
    if packed is None or depth > 1:
        return _read_links(text, found, depth)
    _read(packed, found, depth + 1)
    if found.kind == 'links':
        found.kind = 'base64'


# --- Links and base64 -------------------------------------------------------

def _unpack(text):
    """The text inside a base64 body, or None."""
    text = re.sub(r'\s+', '', text)
    if len(text) < 16 or not re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}', text):
        return None
    raw = links.decode(text)
    try:
        return raw and raw.decode()
    except ValueError:
        return None


def _read_links(text, found, depth):
    """One link a line, several in a line, or links inside a message."""
    found.kind = found.kind or ('amnezia' if re.match(r'\s*vpn://', text, re.I) else 'links')
    for number, line in enumerate(text.split('\n'), 1):
        line = line.strip()
        if line[:6].lower() == 'vpn://':
            before = len(found.skipped)
            try:
                _read(_amnezia(line, found), found, 2)
            except (UnblockError, *links.BROKEN) as exc:
                found.skip(number, getattr(exc, 'code', 'invalid_link'))
            found.skipped[before:] = [Skip(number, skip.code) for skip in found.skipped[before:]]   # Not lines of the key.
            continue
        if not line or line[0] in '#;' or line.startswith('//'):
            continue
        starts = [match.start() for match in islice(_LINK.finditer(line), MAX_ENTRIES - found.entries + 2)] if '://' in line else []
        if re.match(r'https?://', line, re.I):
            starts = [0, *starts]
        for start, end in zip(starts, [*starts[1:], None]):
            # A name may hold spaces, so only a link without a name ends at the first one.
            piece = line[start:end].split('</')[0]
            piece = piece if '#' in piece else piece.split()[0]
            found.add(number, links.parse_links, piece.rstrip(' \t`"\'<>|,;'))
        if starts:
            continue
        scheme = re.match(r'([a-z][a-z0-9+.-]*)://', line, re.I)
        packed = _unpack(line) if not scheme and depth < 2 else None
        if packed and '://' in packed:      # Each line was encoded on its own.
            found.kind = 'base64' if found.kind == 'links' else found.kind
            for item in packed.splitlines():
                if item.strip():
                    found.add(number, links.parse_links, item)
        elif scheme and scheme[1].lower() in _IMPORTS:
            found.skip(number, 'subscription_link')
        else:
            found.skip(number, 'unsupported_type' if scheme else 'not_a_link')


# --- YAML -------------------------------------------------------------------

_PLAIN = re.compile(r'(?:[^\s,\[\]{}:#]|:(?![\s,\[\]{}]|$)|(?<=\S)#|[ \t]+(?=[^\s#]))+')
_WORD = re.compile(r'[^\s,\[\]{}]+')
_ESCAPES = {'0': '\0', 'a': '\a', 'b': '\b', 't': '\t', 'n': '\n', 'v': '\v', 'f': '\f', 'r': '\r', 'e': '\x1b',
            'N': '\x85', '_': '\xa0', 'L': '\u2028', 'P': '\u2029'}


class _Yaml:
    """The part of YAML that Clash files use. It builds strings, integers, booleans, lists and dicts.

    Block and flow collections, quoted, plain and block scalars, comments, anchors,
    aliases and merge keys. No custom tags, no types from tags, no document streams.
    """

    def __init__(self, lines):
        self.lines, self.at, self.end, self.anchors = lines, 0, len(lines), {}
        self.row, self.col, self.room = '', 0, 1_000_000        # `room` is for keys copied by merges

    def peek(self):
        """Indent and text of the next line with content."""
        while self.at < self.end:
            line = self.lines[self.at]
            body = line.strip()
            if body and body[0] != '#' and body not in ('---', '...'):
                indent = len(line) - len(line.lstrip(' '))
                if line[indent] == '\t':
                    raise ValueError
                return indent, body
            self.at += 1
        return None

    def block(self, depth):
        head = self.peek()
        if head is None or depth > 32:
            raise ValueError
        indent, body = head
        if _dash(body):
            result = []
            while head and head[0] == indent and _dash(head[1]):
                result.append(self.item(depth))
                head = self.peek()
        elif self.key(body):
            result = {}
            while head and head[0] == indent:
                key, rest = self.key(head[1])
                self.at += 1
                if key == '<<' and self.room <= 0:
                    raise ValueError
                self.put(result, key, self.value(rest, indent, depth + 1, mapping=True))
                head = self.peek()
            result = self.merged(result)
        else:
            self.at += 1
            return self.value(body, indent - 1, depth + 1)
        if head and head[0] > indent:
            raise ValueError
        return result

    def item(self, depth):
        """One entry of a block sequence."""
        indent, body = self.peek()
        inner = body[1:].lstrip(' ')
        if inner and (_dash(inner) or self.key(inner)):     # A collection starts on the dash line.
            self.lines[self.at] = ' ' * (indent + len(body) - len(inner)) + inner
            return self.block(depth + 1)
        self.at += 1
        return self.value(inner, indent, depth + 1)

    @staticmethod
    def key(body):
        """Split `key: rest`. None when the line is not a mapping entry."""
        if body[0] in '"\'':
            match = re.match(r'("(?:[^"\\]|\\.)*+"|\'(?:[^\']|\'\')*+\')\s*+:(?:\s+(.*))?$', body)
            return match and (_unquote(match[1]), match[2] or '')
        if body[0] in '[{&*!|>%@`,':
            return None
        match = re.search(r':(?=\s|$)', body)
        if not match or not match.start() or re.search(r'\s#', body[:match.start()]):
            return None
        return body[:match.start()].rstrip(), body[match.end():].strip()

    def value(self, text, indent, depth, mapping=False):
        """A value after `key:` or `-`. `indent` belongs to the parent."""
        anchor = re.match(r'&([^\s,\[\]{}]+)\s*', text)
        text = text[anchor.end():] if anchor else text
        tag = re.match(r'!\S*\s*', text)
        text = text[tag.end():] if tag else text
        if not text or text[0] == '#':
            head = self.peek()
            nested = head and (head[0] > indent or mapping and head[0] == indent and _dash(head[1]))
            result = self.block(depth) if nested else None
        elif text[0] in '|>':
            result = self.literal(text, indent)
        elif text[0] in '{["\'*':
            self.row, self.col = text, 0
            result = self.flow(depth)
            rest = self.row[self.col:].strip()
            if rest and rest[0] != '#':
                raise ValueError
        else:
            text = re.split(r'\s#', text)[0]
            while (head := self.peek()) and head[0] > indent:
                if self.key(head[1]):
                    raise ValueError
                text += ' ' + re.split(r'\s#', head[1])[0]
                self.at += 1
            result = text.strip() if tag and tag[0].startswith('!!str') else _scalar(text.strip())
        if anchor:
            self.anchors[anchor[1]] = result
        return result

    def literal(self, header, indent):
        rows, margin = [], None
        while self.at < self.end:
            line = self.lines[self.at]
            lead = len(line) - len(line.lstrip(' '))
            if line.strip() and lead <= indent:
                break
            margin = lead if margin is None and line.strip() else margin
            rows.append(line[margin or 0:])
            self.at += 1
        text = (' ' if header[0] == '>' else '\n').join(rows).rstrip()
        return text if '-' in header.split('#')[0] else text + '\n'

    def skip(self):
        """The next character of a flow collection. It continues on the following lines."""
        while True:
            while self.col < len(self.row) and self.row[self.col] in ' \t':
                self.col += 1
            if self.col < len(self.row) and self.row[self.col] != '#':
                return self.row[self.col]
            if self.at >= self.end:
                raise ValueError
            self.row, self.col = self.lines[self.at], 0
            self.at += 1

    def flow(self, depth):
        char = self.skip()
        if depth > 32:
            raise ValueError
        if char == '&':
            name = self.word(_WORD)[1:]
            self.anchors[name] = result = self.flow(depth + 1)
            return result
        if char == '!':                     # A tag. Options have types of their own.
            self.word(_WORD)
            return self.flow(depth + 1)
        if char == '*':
            return self.anchors[self.word(_WORD)[1:]]
        if char in '"\'':
            return self.quoted(char)
        if char not in '{[':
            return _scalar(self.word(_PLAIN).strip())
        self.col += 1
        result, close = ({}, '}') if char == '{' else ([], ']')
        while self.skip() != close:
            if self.row[self.col] == ',':
                self.col += 1
                continue
            entry = self.flow(depth + 1)
            if char == '[':
                if len(result) > MAX_ENTRIES:
                    raise ValueError
                result.append(entry)
                continue
            value = None
            if self.skip() == ':':
                self.col += 1
                if entry == '<<' and self.room <= 0:
                    raise ValueError
                value = self.flow(depth + 1) if self.skip() not in ',}' else None
            self.put(result, entry, value)
        self.col += 1
        return self.merged(result) if char == '{' else result

    def word(self, pattern):
        match = pattern.match(self.row, self.col)
        if not match:
            raise ValueError
        self.col = match.end()
        return match[0]

    def quoted(self, mark):
        pattern = re.compile(r'"(?:[^"\\]|\\.)*+"' if mark == '"' else r"'(?:[^']|'')*+'")
        for _ in range(64):
            match = pattern.match(self.row, self.col)
            if match:
                self.col = match.end()
                return _unquote(match[0])
            if self.at >= self.end:
                break
            self.row = self.row[self.col:].rstrip() + ' ' + self.lines[self.at].strip()
            self.col = 0
            self.at += 1
        raise ValueError

    @staticmethod
    def put(result, key, value):
        if type(key) not in (str, int) or len(result) > 512:
            raise ValueError
        result[str(key)] = value

    def merged(self, result):
        """Apply `<<`. Keys of the entry itself win."""
        if '<<' not in result:
            return result
        parents = result.pop('<<')
        merged = {}
        for parent in reversed(parents if type(parents) is list else [parents]):
            if type(parent) is not dict:
                raise ValueError
            self.room -= len(parent)
            if self.room < 0:
                raise ValueError
            merged.update(parent)
        merged.update(result)
        if len(merged) > 512:
            raise ValueError
        return merged


def _dash(body):
    return body == '-' or body.startswith('- ')


def _unquote(text):
    if text[0] == "'":
        return text[1:-1].replace("''", "'")

    def character(match):
        code = match[1]
        return chr(int(code[1:], 16)) if len(code) > 1 else _ESCAPES.get(code, code)
    text = re.sub(r'\\(x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|.)', character, text[1:-1])
    return text.encode('utf-16', 'surrogatepass').decode('utf-16', 'replace')      # JSON writes emoji as pairs.


def _scalar(text):
    """Only canonical decimals become numbers, so `0123` and `12e4` stay the short IDs they are."""
    if text in ('', '~', 'null', 'Null', 'NULL'):
        return None
    if text in ('true', 'True', 'TRUE', 'false', 'False', 'FALSE'):
        return text[0] in 'tT'
    return int(text) if re.fullmatch(r'0|-?[1-9]\d{0,17}', text) else text


def _yaml(text):
    reader = _Yaml(text.split('\n'))
    try:
        value = reader.block(0)
    except links.BROKEN:
        return None
    return value if type(value) is dict and 'proxies' in value else None


# --- Clash and Mihomo -------------------------------------------------------

def _read_clash(text, found, offset=0):
    """The `proxies` section, entry by entry, with anchors from the other sections."""
    found.kind = found.kind or 'clash'
    reader = _Yaml(text.split('\n'))
    head = reader.peek()
    margin = head[0] if head else 0
    pattern = re.compile(rf' {{{margin}}}([^\s#-][^:]*):(?:\s|$)')
    starts = [(number, match[1].strip('"\' ')) for number, line in enumerate(reader.lines)
              if (match := pattern.match(line))]
    items = []
    for (start, name), (end, _) in zip(starts, [*starts[1:], (len(reader.lines), '')]):
        reader.at, reader.end = start, end
        wanted = name in ('proxies', 'Proxy')
        if wanted and reader.key(reader.peek()[1])[1].split('#')[0].strip():
            wanted = False                  # A flow list or an alias is read as a whole below.
            try:
                block_val = reader.block(0)[name]
                if block_val is not None:
                    if type(block_val) is not list:
                        raise ValueError
                    items += islice(((None, item) for item in block_val), MAX_ENTRIES + 1)
            except links.BROKEN:
                found.skip(start + 1 - offset, 'invalid_yaml')
        elif not wanted and any(re.search(r'(?:^|[\s\[{,])&\w', line) for line in reader.lines[start:end]):
            try:
                reader.block(0)
            except links.BROKEN:
                pass                        # Only its anchors matter here.
        if wanted:
            reader.at = start + 1
            items += islice(_entries(reader, end, found, offset), MAX_ENTRIES + 1)
    _add_clash(items, found)


def _entries(reader, end, found, offset):
    """Entries of a block sequence. A broken one ends where the next dash starts."""
    head = reader.peek()
    if not head:
        return
    marks = [number for number in range(reader.at, end)
             if re.match(rf' {{{head[0]}}}-(?:\s|$)', reader.lines[number])]
    if not marks:
        found.skip(reader.at + 1 - offset, 'invalid_yaml')
    for start, stop in zip(marks, [*marks[1:], end]):
        reader.at, reader.end = start, stop
        try:
            value = reader.item(0)
            if reader.peek():
                raise ValueError
        except links.BROKEN:
            found.skip(start + 1 - offset, 'invalid_yaml')
        else:
            yield start + 1 - offset, value


def _add_clash(items, found):
    names = {'DIRECT': 'direct'}
    names.update((_name(item.get('name')), item.get('type')) for _, item in items if type(item) is dict)
    for line, item in items:
        found.add(line, _clash, item, names)


def _clash(item, names):
    o = {str(key).replace('_', '-'): value for key, value in item.items()}
    kind = o.get('type')
    if kind in ('direct', 'dns', 'reject', 'reject-drop', 'pass', 'compatible', 'rematch'):
        return None
    if o.get('dialer-proxy') and names.get(_name(o['dialer-proxy'])) != 'direct':
        raise UnblockError('unsupported_chain')
    if 'ws-path' in o or 'ws-headers' in o:         # Clash before 1.10.
        o.setdefault('ws-opts', {'path': o.get('ws-path'), 'headers': o.get('ws-headers')})
    if o.get('xudp') or o.get('packet-addr'):       # The older names. The core lets the first one win.
        o.setdefault('packet-encoding', 'xudp' if o.get('xudp') else 'packetaddr')
    if kind == 'wireguard' and type(o.get('peers')) is list and len(o['peers']) == 1:
        o.update(o.pop('peers')[0])
    for name, stash in (('up', 'up-speed'), ('down', 'down-speed'), ('protocol', 'obfs-protocol')):
        if kind == 'hysteria' and o.get(stash):     # Files of Stash. The core also takes these names first.
            o[name] = o[stash]
    if kind == 'sudoku':
        modern.sudoku_fields(o)
    return links.make(o, _name(o.get('name')))


def _name(*parts):
    return ' '.join(str(part) for part in parts if type(part) in (str, int) and part != '')


# --- JSON -------------------------------------------------------------------

def _json(text):
    """JSON with the comments and trailing commas that sing-box and Xray files allow."""
    try:
        return json.loads(text)
    except ValueError:
        # An unfinished string or comment also matches, so hostile text takes linear time.
        keep = r'("(?:[^"\\\n]|\\.)*+"?)|'
        text = re.sub(keep + r'//[^\n]*|#[^\n]*|/\*.*?(?:\*/|\Z)', lambda match: match[1] or ' ', text, flags=re.S)
        return json.loads(re.sub(keep + r',(?=\s*[}\]])', lambda match: match[1] or '', text))


def _read_json(value, found, depth=0):
    if depth > 32:
        return found.skip(None, 'invalid_entry')
    if type(value) is str:
        return _read_links(value, found, 2)
    if type(value) is list:
        if all(type(item) is dict and 'type' in item and 'server' in item for item in value):
            value = {'outbounds' if any('server_port' in item or 'server_ports' in item for item in value) else 'proxies': value}
        else:
            for item in value:
                found.entries += 1
                if found.entries > MAX_ENTRIES:
                    found.stop(None)
                _read_json(item, found, depth + 1)
            return
    if type(value) is not dict:
        return found.skip(None, 'invalid_entry')
    if type(value.get('proxies')) is list:
        found.kind = found.kind or 'clash'
        _add_clash([(None, item) for item in value['proxies']], found)
    elif 'outbounds' in value or 'endpoints' in value:
        out = [item for key in ('outbounds', 'endpoints') for item in value.get(key) or () if type(item) is dict]
        tags = {item.get('tag'): item for item in out}
        xray = any('protocol' in item and 'type' not in item for item in out)      # SSR has a protocol too.
        found.kind = found.kind or ('xray' if xray else 'sing-box')
        real = [item for item in out if item.get('protocol') not in _XRAY_SERVICE]
        title = value.get('remarks') if len(real) == 1 else None
        for item in out:
            if xray:
                found.add(None, _xray, item, tags, title or _name(value.get('remarks'), item.get('tag')))
            else:
                found.add(None, _sing_box, item, tags)
    elif 'protocol' in value or 'type' in value:
        outbound = 'server_port' in value or 'server_ports' in value or 'type' not in value
        _read_json({'outbounds' if outbound else 'proxies': [value]}, found, depth + 1)
    elif type(value.get('containers')) is list:
        _read_containers(value, found)
    elif type(value.get('servers')) is list or 'method' in value and 'server' in value:
        found.kind = found.kind or 'sip008'
        for item in value.get('servers') or [value]:
            found.add(None, _sip008, item)
    elif 'add' in value and 'id' in value:
        found.kind = found.kind or 'links'
        found.add(None, links.parse_links, 'vmess://' + base64.b64encode(json.dumps(value).encode()).decode())
    else:
        found.skip(None, 'unsupported_format')


def _sip008(item):
    o = {'type': 'ss', 'server': item['server'], 'port': item['server_port'], 'cipher': item['method'],
         'password': item['password'], 'udp': True}
    if item.get('plugin'):
        links.plugin(o, item['plugin'] + ';' + (item.get('plugin_opts') or ''))
    return links.make(o, _name(item.get('remarks')))


# --- sing-box ---------------------------------------------------------------

_SING_BOX = {'shadowsocks': 'ss', 'shadowsocksr': 'ssr', 'socks': 'socks5', **{kind: kind for kind in (
    'vless', 'vmess', 'trojan', 'snell', 'hysteria', 'hysteria2', 'tuic', 'anytls', 'ssh', 'http', 'wireguard', 'naive')}}


def _list(value):
    return value if type(value) is list else [] if value in (None, '') else [value]


def _sing_box(out, tags):
    kind = out.get('type')
    if kind in ('direct', 'block', 'dns', 'selector', 'urltest', 'shadowtls'):
        return None
    if kind not in _SING_BOX or kind == 'socks' and str(out.get('version', '5')) not in ('5', '1', '2'):
        raise UnblockError('unsupported_type')
    name = _name(out.get('tag'))
    via = tags.get(out['detour'], {}) if out.get('detour') else {}
    if out.get('detour') and via.get('type') not in ('direct', 'shadowtls'):
        raise UnblockError('unsupported_chain')
    if kind == 'wireguard':
        return _sing_box_wireguard(out, name)
    o = {'type': _SING_BOX[kind], 'server': out.get('server'), 'port': out.get('server_port'),
         'cipher': out.get('method') or out.get('security'), 'alterId': out.get('alter_id'),
         'username': out.get('username') or out.get('user'),
         'udp': kind not in ('http', 'ssh') and _list(out.get('network')) != ['tcp'],
         'tfo': out.get('tcp_fast_open'), 'mptcp': out.get('tcp_multi_path')}
    for key in ('uuid', 'password', 'flow', 'packet_encoding', 'global_padding', 'authenticated_length', 'headers',
                'private_key_passphrase', 'host_key', 'host_key_algorithms', 'udp_relay_mode', 'min_idle_session',
                'udp_over_stream', 'protocol', 'protocol_param', 'obfs_param', 'psk', 'userkey', 'reuse', 'mode'):
        o[key.replace('_', '-')] = out.get(key)
    if kind == 'http' and out.get('path'):
        raise UnblockError('unsupported_field', 'path')
    if out.get('private_key'):
        o['private-key'] = '\n'.join(_list(out['private_key']))
    if kind == 'vless':
        o['encryption'] = out.get('encryption')
    if kind in ('hysteria', 'hysteria2'):
        o.update({'ports': ','.join(_list(out.get('server_ports'))), 'hop-interval': modern.hop_seconds(out.get('hop_interval')),
                  'up': out.get('up') or out.get('up_mbps'), 'down': out.get('down') or out.get('down_mbps'),
                  'auth': out.get('auth'), 'auth-str': out.get('auth_str')})
    if kind == 'hysteria2':
        obfs, realm = out.get('obfs') or {}, out.get('realm') or {}
        if out.get('hop_interval_max') is not None:
            o['hop-interval'] = f"{o['hop-interval']}-{modern.hop_seconds(out['hop_interval_max'])}"
        o['obfs'], o['obfs-password'] = obfs.get('type'), obfs.get('password')
        o['obfs-min-packet-size'], o['obfs-max-packet-size'] = obfs.get('min_packet_size'), obfs.get('max_packet_size')
        if realm.get('http_client'):    # A proxy or TLS settings of its own.
            raise UnblockError('unsupported_field', 'realm-opts')
        if realm:
            where = urlsplit(realm['server_url'])
            o['server'], o['port'] = where.hostname, where.port or (80 if where.scheme == 'http' else 443)
            o['realm-opts'] = {**realm, 'enable': True}
    elif kind in ('hysteria', 'shadowsocksr'):
        o['obfs'] = out.get('obfs')
    elif kind == 'snell':
        o['version'], o['obfs-opts'] = out.get('version'), {'mode': out.get('obfs_mode'), 'host': out.get('obfs_host')}
    elif kind == 'tuic':
        o.update({'congestion-controller': out.get('congestion_control'), 'reduce-rtt': out.get('zero_rtt_handshake'),
                  'heartbeat-interval': (seconds(out.get('heartbeat')) or 0) * 1000, 'udp-over-stream-version': 2})
    elif kind == 'anytls':
        o['idle-session-check-interval'] = seconds(out.get('idle_session_check_interval'))
        o['idle-session-timeout'] = seconds(out.get('idle_session_timeout'))
    elif kind in ('shadowsocks', 'naive'):
        over = out.get('udp_over_tcp') or {}
        o['udp-over-tcp'] = over is True or over.get('enabled')
        o['udp-over-tcp-version'] = None if over is True else over.get('version')
        if kind == 'naive':
            modern.naive_fields(out, {'type', 'tag', 'server', 'server_port', 'username', 'password', 'tls',
                                      'quic', 'insecure_concurrency', 'udp_over_tcp', 'tcp_fast_open',
                                      'tcp_multi_path', 'detour'})
            if type(out.get('quic', False)) is not bool:
                raise UnblockError('invalid_field', 'quic')
            o.update({'protocol': 'quic' if out.get('quic') else 'https', 'udp': o['udp-over-tcp'],
                      'insecure-concurrency': out.get('insecure_concurrency')})
        elif out.get('plugin'):
            links.plugin(o, out['plugin'] + ';' + (out.get('plugin_opts') or ''))
    if via.get('type') == 'shadowtls':
        if kind != 'shadowsocks':
            raise UnblockError('unsupported_chain')
        outer = via.get('tls') or {}
        if via.get('detour') or o.get('plugin'):
            raise UnblockError('unsupported_chain')
        if not outer.get('enabled') or any(outer.get(key) for key in outer if key not in (
                'enabled', 'server_name', 'insecure', 'utls', 'alpn')):
            raise UnblockError('unsupported_security')
        o.update({'server': via.get('server'), 'port': via.get('server_port'), 'plugin': 'shadow-tls',
                  'client-fingerprint': (outer.get('utls') or {}).get('fingerprint') or 'chrome',
                  'plugin-opts': {'host': outer.get('server_name'), 'password': via.get('password'),
                                  'version': via.get('version', 1), 'alpn': outer.get('alpn'),
                                  'skip-cert-verify': outer.get('insecure')}})
    _sing_box_tls(o, out.get('tls') or {})
    _sing_box_transport(o, out.get('transport') or {})
    mux = out.get('multiplex') or {}
    if mux.get('enabled'):
        brutal = mux.get('brutal') or {}
        o['smux'] = {**mux, 'brutal-opts': {'enabled': brutal.get('enabled'), 'up': brutal.get('up_mbps'),
                                            'down': brutal.get('down_mbps')}}
    return links.make(o, name)


def _sing_box_tls(o, tls):
    if o['type'] == 'naive':
        modern.naive_fields(tls, {'enabled', 'server_name', 'ech'})
        if tls.get('enabled') is not True:
            raise UnblockError('unsupported_security')
    if not tls.get('enabled'):
        if o['type'] in ('trojan', 'anytls', 'hysteria'):       # The core always wraps these in TLS.
            raise UnblockError('unsupported_security')
        return
    utls, reality, ech = (tls.get(key) or {} for key in ('utls', 'reality', 'ech'))
    o.update({'tls': o['type'] != 'naive', 'sni': tls.get('server_name'), 'skip-cert-verify': tls.get('insecure'),
              'alpn': tls.get('alpn'), 'disable-sni': tls.get('disable_sni')})
    if utls.get('enabled'):
        o['client-fingerprint'] = utls.get('fingerprint') or 'chrome'
    if reality.get('enabled'):
        o['reality-opts'] = {'public-key': reality['public_key'], 'short-id': reality.get('short_id'),
                             modern.HYBRID: modern.reality_flag(reality)}
    if ech.get('enabled'):
        if ech.get('config_path'):
            raise UnblockError('unsupported_ech')
        config = ''.join(line for row in _list(ech.get('config')) for line in row.split('\n') if '-----' not in line)
        o['ech-opts'] = {'enable': True, 'config': config, 'query-server-name': ech.get('query_server_name')}
    if tls.get('certificate'):
        o['fingerprint'] = certificate_pin(tls['certificate'])
    if any(tls.get(key) for key in ('certificate_public_key_sha256', 'certificate_path', 'client_certificate',
                                    'client_certificate_path')):
        o['certificate'] = True


def _sing_box_transport(o, transport):
    net = transport.get('type')
    if not net:
        return
    headers, host = transport.get('headers') or {}, transport.get('host')
    if net == 'http':
        net = 'h2' if o.get('tls') else 'http'
        headers = {**headers, 'Host': _list(host)} if host else headers
    elif net == 'httpupgrade' and host:
        headers = {**headers, 'Host': host}
    o['network'] = net
    o[('ws' if net == 'httpupgrade' else net) + '-opts'] = {
        'path': transport.get('path'), 'headers': headers, 'method': transport.get('method'),
        'host': _list(host), 'grpc-service-name': transport.get('service_name') or '//Tun',     # sing-box: no name
        'max-early-data': transport.get('max_early_data'),
        'early-data-header-name': transport.get('early_data_header_name')}


def _sing_box_wireguard(out, name):
    """The endpoint form, and the outbound form of sing-box before 1.11."""
    legacy = {'address': out.get('server'), 'port': out.get('server_port'), 'public_key': out.get('peer_public_key'),
              'pre_shared_key': out.get('pre_shared_key'), 'reserved': out.get('reserved')}
    return _wireguard({
        'private-key': out.get('private_key'), 'mtu': out.get('mtu'),
        'address': _list(out.get('address') or out.get('local_address'))}, [{
            'server': peer.get('address') or peer.get('server'), 'port': peer.get('port') or peer.get('server_port'),
            'public-key': peer.get('public_key'), 'pre-shared-key': peer.get('pre_shared_key'),
            'allowed-ips': peer.get('allowed_ips'), 'reserved': peer.get('reserved') or out.get('reserved'),
            'persistent-keepalive': peer.get('persistent_keepalive_interval')}
            for peer in out.get('peers') or [legacy]], name)


def _wireguard(interface, peers, name):
    """A node for each peer with an address: the core gives an outbound one server."""
    o = {'type': 'wireguard', 'udp': True, **interface}
    for address in o.pop('address'):
        o.setdefault('ipv6' if ':' in address else 'ip', address)
    peers = [peer for peer in peers if peer.get('server')]
    if not peers:
        raise UnblockError('invalid_server')
    return [links.make({**o, **peer}, _name(peer.pop('name', None) or name)) for peer in peers]


# --- Xray and V2Ray ---------------------------------------------------------

_XRAY_SERVICE = ('freedom', 'blackhole', 'dns', 'loopback')
_XRAY = {'shadowsocks': 'ss', 'socks': 'socks5', 'hysteria': 'hysteria2', 'hysteria2': 'hysteria2',
         **{kind: kind for kind in ('vless', 'vmess', 'trojan', 'http', 'wireguard')}}


def _xray(out, tags, name):
    protocol, settings, stream = out.get('protocol'), out.get('settings') or {}, out.get('streamSettings') or {}
    if protocol in _XRAY_SERVICE:
        return None
    if protocol not in _XRAY:
        raise UnblockError('unsupported_type')
    via = (stream.get('sockopt') or {}).get('dialerProxy') or (out.get('proxySettings') or {}).get('tag')
    if via and tags.get(via, {}).get('protocol') != 'freedom':     # `freedom` only cuts the first packets.
        raise UnblockError('unsupported_chain')
    if protocol == 'wireguard':
        peers = []
        for peer in settings.get('peers') or ():
            server, number = links.endpoint(peer.get('endpoint') or '')
            peers.append({'server': server, 'port': number, 'public-key': peer.get('publicKey'),
                          'pre-shared-key': peer.get('preSharedKey'), 'allowed-ips': peer.get('allowedIPs'),
                          'persistent-keepalive': peer.get('keepAlive')})
        return _wireguard({'private-key': settings.get('secretKey'), 'mtu': settings.get('mtu'),
                           'address': _list(settings.get('address')), 'reserved': settings.get('reserved'),
                           'dns': settings.get('remoteDNS'), 'remote-dns-resolve': bool(settings.get('remoteDNS'))},
                          peers, name)
    server = (settings.get('vnext') or settings.get('servers') or [settings])[0]
    user = {**server, **(server.get('users') or [{}])[0]}
    o = {'type': _XRAY[protocol], 'server': server.get('address'), 'port': server.get('port'),
         'udp': protocol != 'http',
         'uuid': user.get('id'), 'password': user.get('password') or user.get('pass'), 'username': user.get('user'),
         'flow': user.get('flow'), 'encryption': user.get('encryption'), 'alterId': user.get('alterId'),
         'cipher': user.get('method') or user.get('security'), 'udp-over-tcp': user.get('uot'),
         'headers': settings.get('headers')}
    if protocol == 'vmess':
        o['packet-encoding'] = 'xudp'
    q = _xray_query(o, stream)
    if o['type'] == 'ss':
        links.shadowsocks_query(o, q)
    else:
        o['tls'] = q['security'] == 'tls'
        links.security(o, q)
    if o['type'] in ('vless', 'vmess', 'trojan'):
        links.transport(o, q)
    elif o['type'] == 'hysteria2':
        o['password'] = (stream.get('hysteriaSettings') or {}).get('auth') or user.get('auth') or o['password']
    links.masks(o, stream.get('finalmask') or {})
    return links.make(o, name)


def _xray_query(o, stream):
    """Stream settings under their share link names."""
    net = str(stream.get('network') or stream.get('method') or 'tcp').lower()
    mode = str(stream.get('security') or 'none').lower()
    names = {'raw': ('raw', 'tcp'), 'tcp': ('tcp', 'raw'), 'h2': ('http',), 'xhttp': ('xhttp', 'splithttp'),
             'splithttp': ('splithttp', 'xhttp'), 'websocket': ('ws',), 'mkcp': ('kcp',)}
    given = next((stream[key + 'Settings'] for key in names.get(net, (net,)) if stream.get(key + 'Settings')), {})
    tls = stream.get(mode + 'Settings') or {}
    q = {'type': net, 'security': mode, 'sni': tls.get('serverName'), 'fp': tls.get('fingerprint'),
         modern.HYBRID: modern.reality_flag(tls),
         'alpn': tls.get('alpn'), 'allowInsecure': tls.get('allowInsecure'), 'pcs': tls.get('pinnedPeerCertSha256'),
         'ech': tls.get('echConfigList'), 'pbk': tls.get('publicKey') or tls.get('password'),
         'sid': tls.get('shortId'), 'spx': tls.get('spiderX'), 'vcn': tls.get('verifyPeerCertByName'),
         **{key: given.get(key) for key in ('path', 'host', 'headers', 'serviceName', 'mode')}}
    for item in tls.get('certificates') or ():
        if item.get('usage') == 'verify' and item.get('certificate'):
            q['pcs'] = q['pcs'] or certificate_pin(item['certificate'])
    header = given.get('header') or {}
    if header.get('type') == 'http' and net in ('tcp', 'raw'):
        request = header.get('request') or {}
        q.update(headerType='http', path=request.get('path'), headers=request.get('headers'),
                 method=request.get('method'))
    if net in ('kcp', 'mkcp'):
        q.update(given, headerType=header.get('type'))
    if net in ('xhttp', 'splithttp'):
        q['extra'] = given.get('extra') or given        # Xray then reads only path, host and mode outside of it.
    return q


# --- OpenVPN ----------------------------------------------------------------

def _read_openvpn(text, found, name=''):
    """One client file. A file that wants a name and a password is opened as a file, where there is a place for them."""
    found.kind = found.kind or 'openvpn'
    if found.source == 'public':            # A list of strangers holds no certificate of ours.
        return found.skip(None, 'unsupported_type')
    found.add(None, lambda: openvpn.build(openvpn.read(text), name, source=found.source))


# --- WireGuard and Amnezia --------------------------------------------------

def _read_conf(text, found):
    """Files of wg-quick and AmneziaWG, also several in one text."""
    sections, title = [], None
    for number, line in enumerate(text.split('\n'), 1):
        line = line.strip()
        head = re.fullmatch(r'\[(\w+)\]', line)
        if head:
            sections.append((head[1].lower(), number, {'name': title} if title else {}))
            title = None
        elif line[:1] in ('#', ';') and (re.match(r'[#;\s]*name\s*=', line, re.I) or '=' not in line):
            title = re.sub(r'^[#;\s]*(?:name\s*=\s*)?', '', line, flags=re.I)
            if sections and re.match(r'[#;\s]*name\s*=', line, re.I):
                sections[-1][2]['name'], title = title, None
        elif '=' in line and sections:
            key, _, value = line.partition('=')
            key, value, given = key.strip().lower(), re.split(r'\s[#;]', value)[0].strip(), sections[-1][2]
            if key in ('address', 'dns', 'allowedips'):
                given.setdefault(key, []).append(value)     # wg-quick adds up repeated lines of these.
            else:
                given.setdefault(key, value)
    starts = [index for index, section in enumerate(sections) if section[0] == 'interface']
    for start, end in zip(starts, [*starts[1:], None]):
        _, number, interface = sections[start]
        awg = {key: interface[key] for key in interface if re.fullmatch(r'j(?:c|min|max|\d)|[hsi]\d|itime', key)}
        found.kind = found.kind or ('amneziawg' if awg else 'wireguard')
        peers = [values for kind, _, values in sections[start + 1:end] if kind == 'peer']
        found.add(number, _conf, interface, awg, peers)
    if not starts:
        found.skip(sections[0][1], 'invalid_credentials')


def _conf(interface, awg, peers):
    dns, result = links.resolvers(','.join(interface.get('dns', ()))), []
    for peer in peers:
        server, number = links.endpoint(peer.get('endpoint', ''), 51820)
        result.append({'server': server, 'port': number, 'public-key': peer.get('publickey'),
                       'pre-shared-key': peer.get('presharedkey'), 'allowed-ips': ','.join(peer.get('allowedips', ())),
                       'persistent-keepalive': re.sub('off', '', peer.get('persistentkeepalive', '')),
                       'reserved': peer.get('reserved') or interface.get('reserved'), 'name': peer.get('name')})
    return _wireguard({'private-key': interface.get('privatekey'), 'mtu': interface.get('mtu'), 'dns': dns,
                       'remote-dns-resolve': bool(dns), 'amnezia-wg-option': awg or None,
                       'address': re.split(r'[\s,]+', ','.join(interface.get('address', ())))}, result, interface.get('name'))


def _amnezia(line, found):
    """The text of an AmneziaVPN key: base64 of a Qt-compressed JSON or WireGuard file."""
    raw = links.decode(re.match(r'vpn://([\w+/=-]*)', line, re.I)[1])
    try:                                    # Qt writes the size in front of the zlib stream.
        raw = zlib.decompressobj().decompress(raw[4:], found.room)
    except zlib.error:
        pass
    if not raw:
        raise ValueError
    found.room -= len(raw)
    if found.room <= 0:                     # A megabyte grows out of a kilobyte.
        found.stop(None)
    return raw.decode()


def _read_containers(value, found):
    """The protocols of one AmneziaVPN server. Each holds the native file of its client."""
    found.kind = found.kind or 'amnezia'
    for container in value['containers']:
        for protocol in container.values() if type(container) is dict else ():
            config = protocol.get('last_config') if type(protocol) is dict else None
            if not config:
                continue
            config, before = json.loads(config), len(found.nodes)
            if '[Interface]' in str(config.get('config')):
                _read_conf(config['config'], found)
            elif 'outbounds' in config:
                _read_json(config, found)
            elif openvpn.looks(str(config.get('config'))) and not {'cloak', 'shadowsocks'} & container.keys():
                _read_openvpn(config['config'], found)
            else:                           # IKEv2 has no place in the core. OpenVPN inside Cloak needs a program of its own.
                found.skip(None, 'unsupported_type')
            for index in range(before, len(found.nodes)):
                node, title = found.nodes[index], _name(value.get('description'), str(container.get('container'))[8:])
                found.nodes[index] = Node.build(node.options, title or node.name, node.source)
