# SPDX-License-Identifier: GPL-3.0-only
"""What the person has changed: the list is complete, every way back leads to the usual value, and a promise stays."""
from __future__ import annotations

import json
from pathlib import Path
import re
from unittest import mock

from proxy_workbench.unblock.service.controls import usual
from proxy_workbench.unblock.service.connection import OPTIONS
from tests.support.web_support import dictionaries
from tests.unblock.service.test_unblock_service import Case, link

ROOT = Path(__file__).resolve().parents[3]
#: Saved options that are no setting: a permission, or a value that belongs to another row.
NO_ROW = {'auto', 'allow_public', 'use_tor', 'use_warp', 'domains', 'direct_domains', 'entry_country', 'own_place', 'minecraft_servers'}


class Usual(Case):
    def rows(self):
        return {row['name']: row for row in self.ok('usual')['rows']}

    def test_every_saved_option_has_a_row_or_a_reason(self):
        known = {part for table in (usual._ROWS, usual._PROMISES) for _, parts, _ in table for part in parts} | {'block_ads', 'minecraft_direct'}
        self.assertEqual(set(OPTIONS) - known, NO_ROW)
        self.assertEqual(known - set(OPTIONS), set())

    def test_nothing_changed_is_an_empty_list(self):
        self.assertEqual(self.rows(), {})
        self.ok('save_options', mode='all', strategy='auto', country='', tell_lost=True)        # The page sends usual values too.
        self.assertEqual(self.rows(), {})

    def test_each_way_back_leads_to_the_usual_value_and_back_again(self):
        changes = dict(country='DE', strategy='fallback', mode='except', direct_domains=['one.example', 'two.example'], must_open=['three.example'],
                       avoid_countries=['NL', 'FR'], use_desync=True, tell_lost=False, weak_link=True, strict_network=True, two_paths=True,
                       home_off=True, strange_on=True, first_way=True, game_mode=True)
        self.ok('save_options', **changes)
        before, rows = self.service.options(), self.rows()
        self.assertEqual(set(rows), {'country', 'strategy', 'mode', 'must_open', 'avoid', 'desync', 'silent', 'weak', 'strict', 'two_paths', 'home_off',
                                     'strange', 'first_way', 'game'})
        self.assertEqual((rows['country']['value'], rows['mode']['value'], rows['mode']['count'], rows['must_open']['count'], rows['avoid']['countries']),
                         ('DE', 'except', 2, 1, ['FR', 'NL']))
        for row in rows.values():
            self.assertEqual(self.act(**row['back'])['ok'], True, row['name'])
        self.assertEqual(self.rows(), {})
        self.assertEqual(self.service.options()['direct_domains'], ['one.example', 'two.example'])       # The list waits, it is not lost.
        for row in rows.values():
            self.ok(**row['now'])
        self.assertEqual(self.service.options(), before)

    def test_the_switch_for_ads_and_minecraft_go_by_their_own_actions(self):
        self.service.private.set(options=dict(block_ads=True, minecraft_direct=True))
        rows = self.rows()
        self.assertEqual(rows['ads']['back'], dict(action='ads.block', enabled=False))
        self.ok(**rows['minecraft']['back'])
        self.assertEqual(set(self.rows()), {'ads'})

    def test_a_promise_is_shown_and_has_no_way_back_here(self):
        self.ok('save_options', hide_address=True, kill_switch=True, checked_only=True, shield='two')
        rows = self.rows()
        self.assertEqual(set(rows), {'hide', 'kill', 'checked', 'shield'})
        for row in rows.values():
            self.assertEqual((row['promise'], row['back'], row['now']), (True, None, None))
        self.assertEqual(rows['shield']['value'], 'two')

    def test_what_protects_or_avoids_is_never_taken_back_with_the_rest(self):
        with mock.patch.object(type(self.service), 'capabilities', staticmethod(lambda: dict(device=True))):
            self.service.private.set(options=dict(device=True, system_proxy=False, avoid_countries=['NL'], strange_on=True, country='DE'))
            rows = self.rows()
        self.assertEqual({name for name, row in rows.items() if row['alone']}, {'device', 'avoid', 'strange'})
        self.assertNotIn('by_hand', rows)                                   # The whole computer without a system proxy is one choice.
        self.assertEqual(rows['device']['back'], dict(action='save_options', device=False, system_proxy=True))

    def test_a_chosen_server_can_be_given_back_to_the_program(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        first = self.ok('state')['nodes'][0]['id']
        self.ok('select', id=first)
        row = self.rows()['server']
        self.ok(**row['back'])
        self.assertEqual(self.rows(), {})
        self.ok(**row['now'])
        self.assertIn('server', self.rows())

    def test_a_row_names_no_site_and_no_program(self):
        self.ok('save_options', mode='blocked', domains=['secret.example'], must_open=['private.example'])
        told = [{key: value for key, value in row.items() if key not in ('back', 'now')} for row in self.ok('usual')['rows']]
        self.assertNotRegex(json.dumps(told), r'secret|private\.example')

    def test_every_row_has_its_words_and_an_open_place(self):
        words, page = dictionaries()['en'], (ROOT / 'proxy_workbench/ui/index.html').read_text('utf-8')
        for name, _, place in (*usual._ROWS, *usual._PROMISES, ('server', (), 'countries'), ('ads', (), 'ways'), ('minecraft', (), 'game')):
            kinds = dict(mode=('.blocked', '.except'), programs=('.direct', '.only'), shield=('.sealed', '.two', '.tor')).get(name, ('',))
            for kind in kinds:
                self.assertIn(f'workspace.unblock.usual.row.{name}{kind}', words)
            if name not in {row for row, *_ in usual._PROMISES}:
                self.assertIn(f'workspace.unblock.usual.was.{name}', words)
            self.assertRegex(page, rf'id="ob-{place}"|data-ob-open="{place}"', name)
        for name in usual._ALONE:
            self.assertIn(f'workspace.unblock.usual.care.{name}', words)
        script = (ROOT / 'frontend/app/usual.js').read_text('utf-8')
        self.assertEqual(re.findall(r'save_options|ads\.block', script).count('save_options'), 1)


if __name__ == '__main__':
    import unittest
    unittest.main()
