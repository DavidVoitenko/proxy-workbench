"""Texts about family that the page for a phone and the Android app share with the interface of the computer.

    python packaging/family_words.py --write     after a change of these texts in proxy_workbench/ui
    python packaging/family_words.py             fails when a copy is out of date

One translation in one place: `proxy_workbench/ui` has it, the other two read copies.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from runpy import run_path
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'proxy_workbench' / 'unblock' / 'sharing' / 'family_words.py'
RESOURCES = ROOT / 'native' / 'android-vpn' / 'res'
_F, _U = 'workspace.unblock.family.', 'workspace.unblock.'

#: Name in the page: key of the interface.
PAGE_TEXTS = dict(
    title=_F + 'title', ask=_F + 'code', send=_U + 'entry.b.i_understand', done='guide.finish',
    closed='workspace.findDesk.state_succeeded', mb=_U + 'help.limit', days=_U + 'help.days', devices=_F + 'devices',
    until=_F + 'until', paused=_F + 'expired', change=_F + 'change', confirm=_F + 'confirmLimits',
    changed=_F + 'changedLimits', undo=_F + 'limitsUndo', undone=_F + 'limitsUndone', failed=_F + 'badCode',
    guest=_U + 'name.guest', empty=_F + 'empty')
#: Name in Android: key of the interface and the order of its values.
ANDROID_TEXTS = dict(
    family_title=(_F + 'title',), family_share=(_F + 'lan',), family_local=(_F + 'local',), family_how=(_F + 'how',),
    family_offer=(_F + 'offer',), family_receive=(_F + 'receive',), family_code=(_F + 'code',),
    family_left=(_F + 'left', 'count', 'seconds'), family_undo=(_F + 'undo',), family_undone=(_F + 'undone',),
    family_none=(_F + 'noneFound',), family_bad_code=(_F + 'badCode',), family_wifi=(_F + 'badWifi',),
    family_protected=(_F + 'protected',), family_known=(_F + 'known',), family_move=(_F + 'moveReview', 'new'),
    family_move_apply=(_F + 'moveApply',), family_move_saved=(_F + 'moveSaved',), family_move_undo=(_F + 'moveUndo',),
    family_move_undone=(_F + 'moveUndone',), family_move_old=(_F + 'moveOld',), family_move_foreign=(_F + 'moveForeign',),
    family_need_public=(_F + 'needPublic',))


def catalogs():
    read = run_path(str(Path(__file__).resolve().parent / 'locale_coverage.py'))['catalogs']
    return {code: rows[0] for code, rows in read(ROOT / 'proxy_workbench' / 'ui', include_partial=True).items()}


def page(texts):
    lines = ['"""Texts of `family_page`. Made by packaging/family_words.py from the texts of the interface: edit those."""',
             '# ruff: noqa: E501', '', 'WORDS = {']
    for code, table in texts.items():
        rows = {name: table[key] for name, key in PAGE_TEXTS.items()}
        lines.append(f'    {code!r}: {{')
        lines += [f'        {name!r}: {json.dumps(text, ensure_ascii=False)},' for name, text in rows.items()]
        lines.append('    },')
    return '\n'.join([*lines, '}', ''])


def android(table):
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             '<!-- Made by packaging/family_words.py from the texts of the computer: edit those. -->', '<resources>']
    for name, (key, *order) in ANDROID_TEXTS.items():
        text = table[key]
        for number, value in enumerate(order, 1):
            text = text.replace('{' + value + '}', f'%{number}$s')
        if re.search(r'\{\w+\}|\\', text):
            raise ValueError(f'{key}: a value that Android does not know')
        text = escape(text).replace("'", "\\'").replace('"', '\\"')
        lines.append(f'    <string name="{name}">{text}</string>')
    return '\n'.join([*lines, '</resources>', ''])


def outputs():
    texts = catalogs()
    result = {PAGE: page(texts)}
    for code, table in texts.items():
        folder = 'values' + ('' if code == 'en' else '-' + {'id': 'in'}.get(code, code))
        result[RESOURCES / folder / 'family.xml'] = android(table)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--write', action='store_true')
    write, old = parser.parse_args(argv).write, []
    for path, text in outputs().items():
        if not path.is_file() or path.read_text(encoding='utf-8') != text:
            old.append(path.relative_to(ROOT).as_posix())
            if write:
                path.write_text(text, encoding='utf-8', newline='\n')
    if old:
        print(('Updated ' if write else 'Out of date: ') + ', '.join(old))
    return int(bool(old) and not write)


if __name__ == '__main__':
    sys.exit(main())
