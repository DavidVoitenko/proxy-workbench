"""Files that nobody can read any more are put aside at the start, so that the application opens without them.

A power loss, a full disk or another program can spoil a file. Nothing is deleted: the file gets another name next
to the old one, because it may still help to get the data back.
"""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import sqlite3
import time

from .maintenance import exclusive_lock


_SPOILED = (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def _settings(path):
    try:
        return type(json.loads(path.read_text(encoding='utf-8'))) is not dict       # As `App.settings` reads it.
    except (ValueError, RecursionError):
        return True
    except OSError:
        return False                    # Without access nobody knows what is inside.


def _database(path):
    from .storage.db_connection import DbCorruptError, probe
    try:
        probe(path)
    except DbCorruptError as exc:       # A locked database arrives here too.
        return getattr(exc.__cause__, 'sqlite_errorcode', 0) & 0xff in _SPOILED
    except (OSError, sqlite3.Error):
        pass
    return False


def put_aside(data):
    """Rename the spoiled settings and database of the folder. Returns the old names. The caller owns the folder."""
    data, moved, stamp = Path(data), [], time.strftime('%Y%m%d-%H%M%S')
    for name, spoiled, parts in (('gui-settings.json', _settings, ('',)),
                                 ('proxies.sqlite3', _database, ('', '-wal', '-shm', '-journal'))):
        path = data / name
        if not path.is_file() or not spoiled(path):
            continue
        with suppress(OSError, RuntimeError), exclusive_lock(data / 'workbench.lock'):
            aside = path.with_name(f'{path.stem}.damaged-{stamp}{path.suffix}')
            os.rename(path, aside)
            moved.append(name)
            for part in parts[1:]:
                with suppress(FileNotFoundError):
                    os.rename(f'{path}{part}', f'{aside}{part}')
    return moved
