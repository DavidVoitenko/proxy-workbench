"""Which programs of other people have really opened a page with a key of ours, in which version and when.

`share` says what an application should understand, by the words of its author. This table says what has been seen: a
server of our own, the key as the window gives it, the published version of the application and a page that only this
server can reach. packaging/client_apps makes it, once a week and before a release, and turns red when something that
opened stops opening.
"""
from __future__ import annotations

from .app_proof_table import TABLE


def table():
    return TABLE


def of(client, platform):
    """What the page may say about one application on one system, or None. Nothing is said where nobody has looked."""
    row = TABLE['programs'].get(client, {}).get(platform)
    return row and dict(version=row['version'], opens=list(row['opens']), ways=list(row['ways']), checked=TABLE['checked'])
