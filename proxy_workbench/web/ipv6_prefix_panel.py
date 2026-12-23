"""A personal proxy on the owner's IPv6 prefix, for the page of own proxies.

It shows and saves files. Nothing here connects to the server. The plan holds
the proxy password, so it stays in memory until the page asks for the files.
"""
from __future__ import annotations

from collections import OrderedDict
import secrets

from proxy_workbench.network import ipv6_prefix
from proxy_workbench.unblock.nodes.model import UnblockError


KEPT = 8        # Plans of one session. The password of a lost plan is in its install.sh.
#: Where the proxy listens: behind an SSH tunnel, or open to the internet on both families.
LISTEN = dict(ssh='127.0.0.1', open=('0.0.0.0', '::'))
FIELDS = dict(prefix='', interface='', gateway='', reach='ssh', port=1080, mode='random')


def _plan(body):
    if body.keys() - FIELDS.keys() or any(type(body.get(name, default)) is not type(default)
                                          for name, default in FIELDS.items()):
        raise UnblockError('invalid_request')
    values = {name: body.get(name, default) for name, default in FIELDS.items()}
    if values['reach'] not in LISTEN:
        raise UnblockError('invalid_request')
    return ipv6_prefix.plan(values['prefix'].strip(), values['interface'].strip(),
                            gateway=values['gateway'].strip() or None, listen=LISTEN[values['reach']],
                            port=values['port'], mode=values['mode'])


def handler(app, payload):
    """`POST /api/ipv6-prefix`."""
    body = dict(payload)
    action = body.pop('action', None)
    plans = getattr(app, '_ipv6_prefix_plans', None)
    if plans is None:
        plans = app._ipv6_prefix_plans = OrderedDict()
    if action == 'plan':
        made, name = _plan(body), secrets.token_hex(8)
        plans[name] = made
        while len(plans) > KEPT:
            plans.popitem(last=False)
        return dict(made.public(), plan=name)
    if action not in ('files', 'entry') or type(body.get('plan')) is not str:
        raise UnblockError('invalid_request')
    made = plans.get(body.pop('plan'))
    if made is None:
        raise UnblockError('plan_changed')
    if action == 'files':
        if body:
            raise UnblockError('invalid_request')
        return dict(files={'install.sh': made.install_script, 'rollback.sh': made.rollback_script})
    if body.keys() - {'address', 'session'} or any(type(value) is not str for value in body.values()):
        raise UnblockError('invalid_request')
    return dict(entry=ipv6_prefix.client_entry(made, body.get('address', '').strip() or '127.0.0.1',
                                               session=body.get('session', '').strip() or None))
