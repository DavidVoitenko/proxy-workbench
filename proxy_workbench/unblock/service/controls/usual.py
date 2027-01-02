"""What the person has changed on the page "Internet", each with the way back to the usual setting.

A default is never written into the saved options (`Service.save_options`), so whatever is saved there and differs from
`OPTIONS` was chosen. This module only reads. It names for every row the ordinary request that takes the choice back and
the one that brings it again, and the page sends them: there is no second way to change a setting.

A promise about the address is never in that list of ways back. Such a row says where the promise is kept, and the person
decides there, next to the words about what becomes visible. Permissions, servers and keys are no settings in this sense.
"""
from __future__ import annotations

from ..connection import OPTIONS
from ..jobs import action

#: The row, the options that belong to it, and the part of the page where it is set. In the order of the page.
_ROWS = (
    ('country', ('country',), 'countries'),
    ('strategy', ('strategy',), 'routes'),
    ('mode', ('mode',), 'routes'),
    ('device', ('device', 'system_proxy'), 'routes'),
    ('by_hand', ('system_proxy',), 'routes'),
    ('must_open', ('must_open',), 'connection'),
    ('avoid', ('avoid_countries',), 'avoid'),
    ('site_countries', ('site_countries',), 'routes'),
    ('programs', ('apps_mode', 'direct_apps'), 'routes'),
    ('desync', ('use_desync',), 'routes'),
    ('first_way', ('first_way', 'first_way_blocked'), 'routes'),
    ('game', ('game_mode',), 'game'),
    ('weak', ('weak_link',), 'routes'),
    ('strict', ('strict_network',), 'routes'),
    ('two_paths', ('two_paths',), 'routes'),
    ('strange', ('strange_on',), 'routes'),
    ('home_off', ('home_off',), 'routes'),
    ('silent', ('tell_lost',), 'routes'),
)
#: Promises. Only shown, see above.
_PROMISES = (
    ('hide', ('hide_address',), 'guard'),
    ('shield', ('shield',), 'guard'),
    ('chain', ('chain',), 'routes'),
    ('kill', ('kill_switch',), 'routes'),
    ('checked', ('checked_only',), 'guard'),
)
#: Less would go through the VPN without these, or a country would come back that the person does not want. So they are
#: taken back one by one and never together with the rest.
_ALONE = {'device', 'avoid', 'strange'}
#: What a row says about its value. Of a list it says only the length: a copied row must not name sites or programs.
_ABOUT = dict(country='country', strategy='strategy', shield='shield', mode='mode', programs='apps_mode')


def _length(name, options):
    if name == 'mode':
        return len(options['domains' if options['mode'] == 'blocked' else 'direct_domains'])
    found = dict(must_open='must_open', avoid='avoid_countries', site_countries='site_countries', programs='direct_apps').get(name)
    return len(options[found]) if found else None


def rows(service):
    """Everything that differs, the promises last."""
    saved, options = service.private.get('options', {}), service.options()
    changed = {name for name in OPTIONS if name in saved and options[name] != OPTIONS[name]}
    found = []

    def add(name, place, back=None, now=None, promise=False):
        row = dict(name=name, open=place, promise=promise, alone=name in _ALONE, value=options.get(_ABOUT.get(name)), count=_length(name, options))
        if name == 'avoid':
            row['countries'] = list(options['avoid_countries'])      # Codes, as in the page itself.
        found.append({**row, 'back': back, 'now': now})

    chosen = service.connection.view().get('selected')
    if chosen:
        add('server', 'countries', dict(action='select', id='auto'), dict(action='select', id=chosen))
    for name, parts, place in _ROWS:
        if name == 'by_hand' and 'device' in changed:       # The whole computer needs no system proxy. That is one choice.
            continue
        mine = changed.intersection(parts) if name != 'device' else changed.intersection(('device',))
        if mine:
            add(name, place, dict(action='save_options', **{part: OPTIONS[part] for part in parts}),
                dict(action='save_options', **{part: options[part] for part in parts}))
    if 'block_ads' in changed:
        add('ads', 'ways', dict(action='ads.block', enabled=False), dict(action='ads.block', enabled=True))
    if 'minecraft_direct' in changed:
        add('minecraft', 'game', dict(action='game.minecraft', enabled=False), dict(action='game.minecraft', enabled=True, agree=True))
    for name, parts, place in _PROMISES:
        if changed.intersection(parts):
            add(name, place, promise=True)
    return found


@action('usual')
def usual(service):
    """The settings that differ from the usual ones. Nothing changes."""
    return dict(rows=rows(service))
