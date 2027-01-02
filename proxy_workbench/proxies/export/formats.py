"""Ready-to-use configuration files built from exported proxies."""
from __future__ import annotations

import ipaddress
import json
import re
import shlex
from urllib.parse import urlencode, urlsplit

from proxy_workbench.base.project_sign import comment

# Browsers read at most a handful of fallbacks; a longer PAC list only slows failures down.
PAC_LIMIT = 10
CLASH_LIMIT = 200
PAC_TYPES = {'http': 'PROXY', 'https': 'HTTPS', 'socks4': 'SOCKS', 'socks5': 'SOCKS5', 'socks5h': 'SOCKS5'}
CLASH_TYPES = {'http': 'http', 'socks5': 'socks5', 'socks5h': 'socks5'}


def split(proxy):
    scheme, _, address = proxy.partition('://')
    host, _, port = address.rpartition(':')
    return scheme, host.strip('[]'), int(port)


def pac(proxies, limit=PAC_LIMIT):
    """proxy.pac: the best proxies in order; no DIRECT fallback, so traffic never leaks."""
    entries = []
    for proxy in proxies:
        scheme, host, port = split(proxy)
        if scheme in PAC_TYPES:
            entries.append(f'{PAC_TYPES[scheme]} {"[" + host + "]" if ":" in host else host}:{port}')
        if len(entries) >= limit:
            break
    value = '; '.join(entries) or 'PROXY 127.0.0.1:9'
    return ('// Best working proxies from the latest check.\n'
            '// Browsers try them in order. Re-check often: public proxies go away.\n'
            + comment('//') +
            'function FindProxyForURL(url, host) {\n'
            f'  return {json.dumps(value)};\n'
            '}\n')


def without_clash(rows):
    """How many of these proxies Clash cannot use. It does not know SOCKS4."""
    return sum(split(row['proxy'])[0] not in CLASH_TYPES for row in rows)


def clash(rows, limit=CLASH_LIMIT, left=None):
    """A complete Clash / Mihomo config with an automatic fastest-proxy group.

    An empty result is deliberately fail-closed.  A ``DIRECT`` member would
    silently turn a failed/expired export into an unproxied connection.
    `left` is the number of proxies that were left out before, for the note.
    """
    proxies, rows = [], list(rows)
    left = without_clash(rows) if left is None else left
    for row in rows:
        scheme, host, port = split(row['proxy'])
        if scheme not in CLASH_TYPES:
            continue
        country = row.get('country') or '??'
        name = f'{country} {CLASH_TYPES[scheme]} {host}:{port}'
        proxies.append({'name': name, 'type': CLASH_TYPES[scheme], 'server': host, 'port': port})
        if len(proxies) >= limit:
            break
    lines = ['# Working proxies from the latest check, fastest picked automatically.',
             *([f'# Left out: {left}. Clash knows HTTP and SOCKS5 proxies only.'] if left else ()),
             *comment(end='').splitlines(),
             'mixed-port: 7890', 'allow-lan: false', 'mode: rule', 'log-level: warning']
    # JSON flow mappings are valid YAML and need no YAML library.
    if proxies:
        names = [proxy['name'] for proxy in proxies]
        lines += ['proxies:', *(f'  - {json.dumps(proxy, ensure_ascii=False)}' for proxy in proxies),
                  'proxy-groups:',
                  f'  - {json.dumps({"name": "auto", "type": "url-test", "url": "http://www.gstatic.com/generate_204", "interval": 300, "tolerance": 100, "proxies": names}, ensure_ascii=False)}',
                  'rules:', '  - MATCH,auto']
    else:
        # REJECT is a built-in fail-closed rule; do not add DIRECT or a URL
        # test group with an empty member list.
        lines += ['proxies: []', 'proxy-groups: []', 'rules:', '  - MATCH,REJECT']
    return '\n'.join(lines) + '\n'


SINGBOX_TYPES = {'http': ('http', None), 'socks4': ('socks', '4'), 'socks5': ('socks', '5'), 'socks5h': ('socks', '5')}

#: How a set with no usable outbound refuses traffic.  ``rule_action`` is the
#: documented current form - a route rule with ``"action": "reject"`` - and is
#: the default, because ``block`` has been deprecated since sing-box 1.11.0
#: (https://sing-box.sagernet.org/migration/ , "Migrate legacy special outbounds
#: to rule actions").  ``block`` stays reachable for a client pinned below
#: 1.11.0, and only for one: a caller that cannot name the target client gets
#: the form the current documentation describes rather than the form it
#: deprecated, and ``exportsvc`` refuses the file outright instead of choosing
#: when it can record the choice.
FAIL_CLOSED_RULE_ACTION = 'rule_action'
FAIL_CLOSED_BLOCK = 'block'
FAIL_CLOSED_FORMS = (FAIL_CLOSED_RULE_ACTION, FAIL_CLOSED_BLOCK)


def singbox(rows, limit=CLASH_LIMIT, fail_closed=FAIL_CLOSED_RULE_ACTION):
    """A sing-box config with a local mixed inbound and no implicit DIRECT fallback.

    Neither form of the reject is a ``direct`` outbound, so an empty or
    unsupported-only set fails closed instead of routing everything straight
    out.  ``fail_closed`` only chooses which reject the target client reads;
    a set with usable outbounds is identical either way.
    """
    if fail_closed not in FAIL_CLOSED_FORMS:
        raise ValueError('fail_closed must be one of %s' % (FAIL_CLOSED_FORMS,))
    outbounds = []
    for row in rows:
        scheme, host, port = split(row['proxy'])
        if scheme not in SINGBOX_TYPES:
            continue
        kind, version = SINGBOX_TYPES[scheme]
        outbound = {'type': kind, 'tag': f"{row.get('country') or '??'} {scheme} {host}:{port}",
                    'server': host, 'server_port': port}
        if version:
            outbound['version'] = version
        outbounds.append(outbound)
        if len(outbounds) >= limit:
            break
    tags = [outbound['tag'] for outbound in outbounds]
    config = {'log': {'level': 'warn'},
              'inbounds': [{'type': 'mixed', 'tag': 'in', 'listen': '127.0.0.1', 'listen_port': 2080}]}
    if tags:
        config['outbounds'] = [{'type': 'urltest', 'tag': 'auto', 'outbounds': tags,
                                'url': 'http://www.gstatic.com/generate_204', 'interval': '5m'},
                               *outbounds]
        config['route'] = {'final': 'auto'}
    elif fail_closed == FAIL_CLOSED_BLOCK:
        # ``block`` is a real sing-box outbound and is what a client below
        # 1.11.0 reads.  From 1.11.0 on it is deprecated.
        config['outbounds'] = [{'type': 'block', 'tag': 'blocked'}]
        config['route'] = {'final': 'blocked'}
    else:
        # The documented replacement: a route rule with a reject action, no
        # outbound to route through.  The configuration docs do not say whether
        # an empty ``outbounds`` list is accepted, so ``exportsvc`` marks this
        # shape unverified and the pinned client decides.
        config['outbounds'] = []
        config['route'] = {'rules': [{'action': 'reject'}]}
    return json.dumps(config, ensure_ascii=False, indent=2) + '\n'


_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_COUNTRY = re.compile(r'[A-Za-z]{2}')
ALL_SCHEMES = ('http', 'https', 'socks4', 'socks5', 'socks5h')
HTTP_SOCKS = ('http', 'socks4', 'socks5', 'socks5h')
HTTP_SOCKS5 = ('http', 'socks5', 'socks5h')
#: One local port for each kind, because a client speaks one language with a port. The gateway keeps 8899.
#: An HTTPS proxy is missing on purpose: its certificate does not name 127.0.0.1, so clients would refuse it there.
NGINX_PORTS = {'http': 3128, 'socks5': 1080, 'socks4': 1081}
#: The one entry of a list that must stay closed: nothing answers there, so nothing goes out directly.
BLOCKED = ('http', '127.0.0.1', 9)
WEB_SOCKS5 = ('http', 'https', 'socks5', 'socks5h')
SOCKS5 = ('socks5', 'socks5h')
THREEPROXY_LIMIT = 1000


def _valid_endpoint(proxy, allowed_schemes=None):
    """Validate before URL parsing can silently remove whitespace or controls."""
    if not isinstance(proxy, str) or not proxy or any(
            not ch.isprintable() or ch.isspace() or ch in ';{}?#"\'\\`' for ch in proxy):
        return None
    try:
        parsed = urlsplit(proxy)
        scheme, host, port = parsed.scheme, parsed.hostname, parsed.port
        if (not scheme or (allowed_schemes is not None and scheme not in allowed_schemes)
                or not host or not port or parsed.path not in ('', '/') or '%' in host
                or parsed.netloc.count('@') > 1):
            return None
        authority = parsed.netloc.rsplit('@', 1)[-1].lower()
        # Reject ambiguous numeric hosts (including 0x0) and IPv6 zone IDs.
        # In particular a zero parent can mean the original destination.
        if ':' in host or re.fullmatch(r'[0-9]+|0x[0-9a-f]+', host.rsplit('.', 1)[-1]):
            address = ipaddress.ip_address(host)
            if address.is_unspecified or (address.version == 6 and address.ipv4_mapped
                                          and address.ipv4_mapped.is_unspecified):
                return None
            if address.version == 6 and not authority.startswith(f'[{host}]:'):
                return None
            host = str(address)
        elif ('[' in authority or len(host) > 253
              or not all(_LABEL.fullmatch(label) for label in host.split('.'))):
            return None
    except ValueError:
        return None
    return scheme, host, port


def _format_hostport(host, port):
    return f'[{host}]:{port}' if ':' in host else f'{host}:{port}'


def _row_country(row):
    value = row.get('country')
    return value.strip().upper() if isinstance(value, str) and _COUNTRY.fullmatch(value.strip()) else ''


class ProgramStats:
    """Optional counters updated by the renderer's own selection pass."""

    def __init__(self):
        self.included = 0
        self.skipped_reasons = dict(unsupported_protocol=0, needs_login=0, host_name=0, invalid_address=0,
                                    duplicate=0, limit=0)
        self.skipped_by_protocol = {}
        self.schemes = []


def _is_number(host):
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _entries(rows, schemes, limit, stats, *, reject_credentials=False, keep_dns=False, numbers_only=False):
    """Keep the first occurrence of each endpoint as represented in the output.

    ``numbers_only`` is for programs that look names up while they start: one name that is gone
    would stop the whole program, so such a file holds IP addresses only.
    """
    entries = []
    seen = set()
    if stats is None and limit <= 0:
        return entries
    for row in rows:
        item = row if isinstance(row, dict) else {'proxy': row}
        proxy = item.get('proxy')
        parsed = _valid_endpoint(proxy)
        if parsed is None:
            reason = 'invalid_address'
        elif item.get('access_ref') or item.get('access_id') or (reject_credentials and '@' in proxy):
            # The file never carries a password, and without it this proxy refuses every connection.
            reason = 'needs_login'
        elif parsed[0] not in schemes:
            reason = 'unsupported_protocol'
            if stats is not None:
                counts = stats.skipped_by_protocol
                counts[parsed[0]] = counts.get(parsed[0], 0) + 1
        elif numbers_only and not _is_number(parsed[1]):
            reason = 'host_name'
        else:
            scheme, host, port = parsed
            if scheme == 'socks5h' and not keep_dns:
                scheme = 'socks5'
            key = (scheme, host, port)
            if key in seen:
                reason = 'duplicate'
            elif len(entries) >= limit:
                reason = 'limit'
            else:
                seen.add(key)
                entries.append((scheme, host, port, _row_country(item)))
                if stats is None and len(entries) >= limit:
                    break
                continue
        if stats is not None:
            stats.skipped_reasons[reason] += 1
    if stats is not None:
        stats.included = len(entries)
        stats.schemes = list(dict.fromkeys(entry[0] for entry in entries))
    return entries


def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def _sign():
    return comment(end='').splitlines()


def playwright(rows, limit=CLASH_LIMIT, *, _stats=None):
    """Playwright proxy settings. Without a usable proxy one closed entry stays: a browser that is
    started with the missing first entry of an empty list would go out directly."""
    entries = _entries(rows, WEB_SOCKS5, limit, _stats)
    return _json([{'server': f'{scheme}://{_format_hostport(host, port)}'}
                  for scheme, host, port, *_ in entries or [BLOCKED]])


def prometheus_sd(rows, limit=CLASH_LIMIT, *, _stats=None):
    """Prometheus file_sd_configs JSON targets with optional country labels."""
    result = []
    for scheme, host, port, country in _entries(rows, ALL_SCHEMES, limit, _stats):
        labels = {'proxy_protocol': scheme}
        if country:
            labels['proxy_country'] = country
        result.append({'targets': [_format_hostport(host, port)], 'labels': labels})
    return _json(result)


def surge(rows, limit=CLASH_LIMIT, *, _stats=None):
    """Surge INI config with fail-closed FINAL,REJECT when empty."""
    names = []
    lines = ['# Working proxies from the latest check.', *_sign(), '', '[Proxy]']
    for scheme, host, port, country in _entries(rows, WEB_SOCKS5, limit, _stats):
        name = f'PW-{country or "XX"}-{len(names) + 1}'
        lines.append(f'{name} = {scheme}, {host}, {port}')
        names.append(name)
    lines += ['', '[Proxy Group]']
    if names:
        lines.append(f'auto = url-test, {", ".join(names)}, url=http://www.gstatic.com/generate_204, interval=300')
        lines += ['', '[Rule]', 'FINAL,auto']
    else:
        lines += ['', '[Rule]', 'FINAL,REJECT']
    return '\n'.join(lines) + '\n'


def threeproxy(rows, limit=THREEPROXY_LIMIT, *, _stats=None):
    """One parent group. Each additional 1000 would start another hop."""
    parents = _entries(rows, HTTP_SOCKS, min(limit, THREEPROXY_LIMIT), _stats, reject_credentials=True,
                       numbers_only=True)
    lines = [*_sign(), 'nscache 65536', 'auth iponly']  # The default auth none ignores allow, deny and parent.
    if parents:
        lines.append('allow *')
        share, remainder = divmod(1000, len(parents))
        for index, (scheme, host, port, _) in enumerate(parents):
            weight = share + (index < remainder)
            lines.append(f'parent {weight} {scheme} {host} {port}')
    else:
        lines.append('deny *')
    lines.append('proxy -p3128 -i127.0.0.1')
    return '\n'.join(lines) + '\n'


def nginx_stream(rows, limit=CLASH_LIMIT, *, _stats=None):
    """nginx stream balancer, one port for each kind of proxy. An empty list keeps its port closed."""
    groups = {}
    for scheme, host, port, _ in _entries(rows, HTTP_SOCKS, limit, _stats, numbers_only=True):
        groups.setdefault(scheme, []).append(f'        server {_format_hostport(host, port)};')
    lines = ['# Working proxies from the latest check.', *_sign(), 'stream {']
    for scheme in NGINX_PORTS:
        if scheme in groups:
            lines += [f'    upstream proxy_workbench_{scheme} {{', *groups[scheme], '    }']
    for scheme, port in NGINX_PORTS.items():
        if scheme in groups:
            lines += ['    server {', f'        listen 127.0.0.1:{port};',
                      f'        proxy_pass proxy_workbench_{scheme};', '    }']
    if not groups:
        # nginx does not start with a server that has no handler, and it may serve web pages as well.
        lines += ['    server {', f'        listen 127.0.0.1:{NGINX_PORTS["http"]};', '        deny all;',
                  '        return "";', '    }']
    return '\n'.join([*lines, '}']) + '\n'


def squid(rows, limit=CLASH_LIMIT, *, _stats=None):
    """Squid with one parent for each HTTP proxy, never a direct request."""
    peers = _entries(rows, ('http',), limit, _stats)
    lines = [*_sign(), 'http_port 127.0.0.1:3128']
    if peers:
        lines.append('http_access allow localhost')
    lines.append('http_access deny all')
    if peers:
        for index, (_, host, port, _) in enumerate(peers, 1):
            # Without the two "no" words Squid asks each public proxy for its own tables, and does so through another.
            lines.append(f'cache_peer {host} parent {port} 0 no-query no-digest no-netdb-exchange round-robin name=p{index}')
        lines.append('never_direct allow all')
    return '\n'.join(lines) + '\n'


def glider(rows, limit=CLASH_LIMIT, *, _stats=None):
    entries = _entries(rows, HTTP_SOCKS, limit, _stats)
    lines = [*_sign(), 'listen=127.0.0.1:3128', 'strategy=rr' if entries else 'forward=reject://']
    lines.extend(f'forward={scheme}://{_format_hostport(host, port)}' for scheme, host, port, _ in entries)
    return '\n'.join(lines) + '\n'


def xray(rows, limit=CLASH_LIMIT, *, _stats=None):
    outbounds = []
    for scheme, host, port, _ in _entries(rows, HTTP_SOCKS5, limit, _stats):
        outbounds.append({'tag': f'free-{len(outbounds) + 1}', 'protocol': 'http' if scheme == 'http' else 'socks',
                          'settings': {'address': host, 'port': port}})  # Xray has removed the list "servers".
    rule = {'type': 'field', 'network': 'tcp,udp'}
    routing = {'rules': [rule]}
    if outbounds:
        routing['balancers'] = [{'tag': 'free', 'selector': ['free-'], 'strategy': {'type': 'roundRobin'}}]
        rule['balancerTag'] = 'free'
    else:
        rule['outboundTag'] = 'block'
    outbounds.append({'tag': 'block', 'protocol': 'blackhole', 'settings': {}})
    return _json({'inbounds': [{'listen': '127.0.0.1', 'port': 1080, 'protocol': 'socks', 'settings': {'udp': False}}],
                  'outbounds': outbounds, 'routing': routing})


def proxychains_conf(rows, limit=CLASH_LIMIT, *, _stats=None):
    entries = _entries(rows, HTTP_SOCKS, limit, _stats, numbers_only=True)
    lines = [*_sign(), 'round_robin_chain', 'chain_len = 1', 'proxy_dns', 'tcp_read_time_out 15000',
             'tcp_connect_time_out 8000', '[ProxyList]']
    lines.extend(f'{scheme} {host} {port}' for scheme, host, port, *_ in entries or [BLOCKED])
    return '\n'.join(lines) + '\n'


def zeroomega(rows, limit=CLASH_LIMIT, *, _stats=None):
    entries = _entries(rows, HTTP_SOCKS, limit, _stats)
    profiles = {'schemaVersion': 2}
    for index, (scheme, host, port, _) in enumerate(entries or [(*BLOCKED, '')], 1):
        name = f'p{index}' if entries else 'blocked'
        proxy = {'scheme': scheme, 'host': f'[{host}]' if ':' in host else host, 'port': port}
        profiles['+' + name] = {'name': name, 'profileType': 'FixedProfile',
                                'color': '#99ccee' if entries else '#cccccc',
                                'fallbackProxy': proxy, 'bypassList': []}
    return _json(profiles)


def quantumult(rows, limit=CLASH_LIMIT, *, _stats=None):
    lines = ['[server_local]']
    names = []
    for scheme, host, port, _ in _entries(rows, HTTP_SOCKS5, limit, _stats):
        names.append(f'p{len(names) + 1}')
        lines.append(f'{scheme}={_format_hostport(host, port)}, fast-open=false, udp-relay=false, tag={names[-1]}')
    if names:
        lines += ['', '[policy]', f'static=auto, {", ".join(names)}']
    lines += ['', '[filter_local]', 'final, auto' if names else 'final, reject']
    return '\n'.join(lines) + '\n'


def curl_script(rows, limit=CLASH_LIMIT, *, _stats=None):
    lines = ['#!/bin/sh', *_sign()]
    start = len(lines)
    for scheme, host, port, _ in _entries(rows, HTTP_SOCKS, limit, _stats, keep_dns=True):
        proxy = f'{scheme}://{_format_hostport(host, port)}'
        report = '%{http_code} ' + proxy.replace('%', '%%') + r'\n'
        lines.append(f'curl -s -o /dev/null -m 10 -w {shlex.quote(report)} -x {shlex.quote(proxy)} https://example.com/')
    if len(lines) == start:
        lines += ['echo "No usable proxies" >&2', 'exit 1']
    return '\n'.join(lines) + '\n'


def telegram_links(rows, limit=CLASH_LIMIT, *, _stats=None):
    links = ['https://t.me/socks?' + urlencode({'server': host, 'port': port})
             for _, host, port, _ in _entries(rows, SOCKS5, limit, _stats)]
    return '\n'.join(links or ['# No usable SOCKS5 proxies.']) + '\n'


def markdown_table(rows, limit=CLASH_LIMIT, *, _stats=None):
    entries = _entries(rows, ALL_SCHEMES, limit, _stats, keep_dns=True)
    lines = [] if entries else ['# No usable proxies.']
    lines += ['| Type | Address | Port |', '| --- | --- | --- |']
    lines.extend(f'| {scheme} | {host} | {port} |' for scheme, host, port, _ in entries)
    return '\n'.join(lines) + '\n'
