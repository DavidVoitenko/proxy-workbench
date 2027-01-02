"""Which programs of other people have really opened a page with a key of ours, in which version and when.

`share` says what an application should understand, by the words of its author. This table says what has been seen: a
server of our own, the key as the window gives it, the published version of the application and a page that only this
server can reach. packaging/client_apps makes it, once a week and before a release, and turns red when something that
opened stops opening.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re


PATH = Path(__file__).with_name('app_proof.json')
_EMPTY = dict(schema=1, checked=None, programs={})
#: The programs inside the applications of our list. Their own window was not looked at, so the page does not name them.
CORES = ('mihomo', 'xray')


@lru_cache(maxsize=1)
def table():
    """The whole table. A damaged or missing file is an empty one: then nothing is claimed."""
    try:
        body = json.loads(PATH.read_text('utf-8'))
        if body['schema'] != 1 or not re.fullmatch(r'\d{4}-\d\d-\d\d', body['checked']):
            return _EMPTY
        for systems in body['programs'].values():
            for row in systems.values():
                if type(row['version']) is not str or not all(type(item) is str for item in (*row['opens'], *row['ways'])):
                    return _EMPTY
        return body
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return _EMPTY


def of(client, platform):
    """What the page may say about one application on one system, or None."""
    row = table()['programs'].get(client, {}).get(platform)
    return row and dict(version=row['version'], opens=list(row['opens']), ways=list(row['ways']), checked=table()['checked'])
