"""Ready-to-use configuration files built from exported proxies."""
from __future__ import annotations

import json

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
