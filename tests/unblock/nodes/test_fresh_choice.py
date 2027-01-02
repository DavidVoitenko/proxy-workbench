# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for how the robot keeps, arranges and refuses servers: fresh_known, fresh_turns, fresh_sources, fresh_honest."""
from __future__ import annotations

import asyncio
from collections import Counter
import contextlib
from dataclasses import replace
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest

from proxy_workbench.unblock.nodes import links, public_nodes
from proxy_workbench.unblock.nodes.model import Node, UnblockError

ROOT = Path(__file__).resolve().parents[3]


def _load(name):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / 'packaging' / f'{name}.py')
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


fresh = _load('fresh_servers')
known, turns, sources, honest = fresh.fresh_known, fresh.fresh_turns, fresh.fresh_sources, fresh.fresh_honest
quality, life = fresh.fresh_quality, fresh.fresh_life
NOW = '2027-01-02T12:00:00Z'
NOW_TS = 1_798_891_200
HOUR = 3600


def node(kind, server, secret='pw', name='', port=443, **extra):
    secrets = {'vless': 'uuid', 'vmess': 'uuid'}
    options = {'type': kind, 'server': server, 'port': port, secrets.get(kind, 'password'): secret, **extra}
    if kind == 'ss':
        options['cipher'] = 'aes-128-gcm'
    elif kind == 'vmess':
        options.update(cipher='auto', tls=True)
    else:
        options['sni' if kind != 'vless' else 'servername'] = 'sni.example'
        if kind == 'vless':
            options['tls'] = True
    return Node.build(options, name, 'public')


def uuid(number):
    return f'{number:08d}-1111-4111-8111-111111111111'


def measured(item, country='DE', delay=100, good=8, of=8, exit_ip='', **more):
    return fresh.Measured(item, country, delay, kbps=5000, checks=good, passes_24h=good, attempts_24h=of, exit_ip=exit_ip, **more)


def one_owner(count, start=0):
    """Machines of one owner: three doors each, the same passwords everywhere."""
    rows = []
    for number in range(start, start + count):
        host, place = f'45.{number}.1.1', f'93.184.{number}.1'
        rows += [measured(node('ss', host, 'shared', port=19999), delay=100 + number, exit_ip=place),
                 measured(node('vmess', host, uuid(7), port=1270), delay=101 + number, exit_ip=place),
                 measured(node('vless', host, uuid(8), port=52014), delay=102 + number, exit_ip=place)]
    return rows


class Turns(unittest.TestCase):
    def test_a_common_account_address_or_exit_makes_one_owner(self):
        rows = [
            measured(node('ss', '45.1.1.1', 'a'), exit_ip='93.184.1.1'),
            measured(node('ss', '45.2.1.1', 'a'), exit_ip='93.184.2.1'),            # the same password
            measured(node('trojan', '45.2.1.1', 'b', port=8443), exit_ip='93.184.3.1'),     # the same address as the second
            measured(node('trojan', '45.4.1.1', 'c'), exit_ip='93.184.3.1'),        # the same exit as the third
            measured(node('trojan', '45.5.1.1', 'd'), exit_ip='93.184.5.1'),
        ]
        owner = turns.owners(rows)
        names = [owner[row.node.key] for row in rows]
        self.assertEqual(len(set(names[:4])), 1)
        self.assertNotEqual(names[0], names[4])
        self.assertEqual(owner, turns.owners(rows[::-1]))

    def test_every_machine_comes_once_before_a_second_door(self):
        rows = one_owner(6)
        chosen = fresh.choose_for_country(rows, limit=100)
        self.assertEqual(len({row.exit_ip for row in chosen[:6]}), 6)
        self.assertEqual(len(chosen), 18)
        # And with room for six there are six machines. Before they were two machines with three doors each.
        self.assertEqual(len({row.exit_ip for row in fresh.choose_for_country(rows, limit=6)}), 6)
        # A network that closes one protocol must not close the whole beginning.
        self.assertEqual(Counter(row.node.kind for row in chosen[:6]), {'ss': 2, 'vmess': 2, 'vless': 2})

    def test_more_doors_than_three_to_one_machine_say_nothing_new(self):
        rows = [measured(node('trojan', f'45.{i}.1.1', f'p{i}'), exit_ip='93.184.1.1', delay=100 + i) for i in range(50)]
        rows.append(measured(node('ss', '45.99.1.1', 'x'), exit_ip='93.184.1.1', delay=900))
        chosen = fresh.choose_for_country(rows)
        # The slow one stays for its other protocol.
        self.assertEqual([row.node.server for row in chosen], ['45.0.1.1', '45.1.1.1', '45.99.1.1'])

    def test_an_owner_lets_others_pass_but_only_those_as_steady_as_his(self):
        rows = one_owner(20)
        rows += [measured(node('trojan', f'46.{i}.1.1', f'p{i}'), delay=700, exit_ip=f'94.184.{i}.1') for i in range(6)]
        rows += [measured(node('trojan', f'47.{i}.1.1', f'q{i}'), delay=20, good=1, of=1, exit_ip=f'95.184.{i}.1') for i in range(6)]
        chosen = [row.node.server.split('.')[0] for row in fresh.choose_for_country(rows)]
        self.assertEqual(Counter(chosen[:12]), {'45': 6, '46': 6})

    def test_a_server_that_missed_one_check_does_not_pass_one_that_missed_none(self):
        rows = one_owner(12) + [measured(node('trojan', f'46.{i}.1.1', f'p{i}'), delay=20, good=7, exit_ip=f'94.184.{i}.1') for i in range(6)]
        chosen = [row.node.server.split('.')[0] for row in fresh.choose_for_country(rows)]
        self.assertEqual((chosen[:12], chosen[12:18]), (['45'] * 12, ['46'] * 6))
        # The short list takes the one without a miss first, and then others before the share of the owner is used up.
        rows = [replace(row, country=f'{"DE" if number % 2 else "NL"}') for number, row in enumerate(rows)]
        rows += [measured(node('trojan', f'47.{i}.1.1', f'r{i}'), 'FR', 900, exit_ip=f'95.184.{i}.1') for i in range(3)]
        short = quality.select_reliable(rows, rank_fn=fresh.rank_key, limit=10)
        self.assertGreaterEqual([row.node.server.split('.')[0] for row in short].index('46'), 5)
        self.assertEqual(sum(row.node.server.startswith('47.') for row in short), 3)
        self.assertLessEqual(sum(row.node.server.startswith('45.') for row in short), 5)

    def test_a_server_that_has_just_appeared_waits_where_there_are_enough_others(self):
        def chosen(steady):
            rows = one_owner(steady)
            rows += [measured(node('trojan', f'47.{i}.1.1', f'q{i}'), delay=20, good=1, of=1, exit_ip=f'95.184.{i}.1') for i in range(3)]
            rows.append(measured(node('trojan', '48.1.1.1', 'r'), delay=20, good=3, of=8, exit_ip='95.185.1.1'))
            return [row.node.server.split('.')[0] for row in fresh.choose_for_country(rows)]
        self.assertEqual(Counter(chosen(10)), {'45': 30})
        # In a smaller country they help, but behind the second doors: one in two of them is silent three hours later.
        few = chosen(9)
        self.assertEqual(few[-4:], ['48', '47', '47', '47'])
        self.assertEqual(Counter(few), {'45': 27, '47': 3, '48': 1})

    def test_one_owner_alone_keeps_the_order_of_the_ranks(self):
        rows = [measured(node('trojan', f'45.{i}.1.1'), delay=900 - i * 10) for i in range(30)]
        self.assertEqual([row.delay for row in fresh.choose_for_country(rows)], sorted(row.delay for row in rows))

    def test_the_short_list_does_not_hang_on_one_owner(self):
        rows = []
        for at, code in enumerate(('DE', 'NL', 'FR', 'GB', 'SE', 'PL', 'JP', 'US', 'CA', 'AT')):
            rows += [replace(row, country=code) for row in one_owner(8, at * 8)]
            rows += [measured(node('trojan', f'46.{at}.{i}.1', f'p{at}-{i}'), code, 800, exit_ip=f'94.{at}.{i}.1') for i in range(5)]
        short = quality.select_reliable(rows, rank_fn=fresh.rank_key, limit=40)
        self.assertEqual(len(short), 40)
        self.assertEqual(len({row.country for row in short}), 10)
        for first in (10, 20, 40):
            self.assertLessEqual(sum(row.node.server.startswith('45.') for row in short[:first]), first * 0.4 + 1, first)
        # Without others the share does not leave the list half empty.
        alone = quality.select_reliable([row for row in rows if row.node.server.startswith('45.')], rank_fn=fresh.rank_key, limit=40)
        self.assertEqual(len(alone), 40)

    def test_the_share_never_brings_a_server_that_is_not_steady(self):
        rows = one_owner(30) + [measured(node('trojan', '46.1.1.1', 'new'), delay=20, good=1, of=1, exit_ip='94.1.1.1')]
        short = quality.select_reliable(rows, rank_fn=fresh.rank_key, limit=5, per_country=5)
        self.assertEqual({row.node.server.split('.')[0] for row in short}, {'45'})


class Robot(unittest.TestCase):
    """The whole collector with an engine that answers out of a table."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before, self.out = self.root / 'before', self.root / 'out'
        (self.before / 'servers').mkdir(parents=True)
        self.calls, self.looks, self.log = [], [], io.StringIO()
        self.silent, self.liars, self.silent_once = set(), set(), set()

    def world(self, command, *, input, **kwargs):
        hosts = [item['server'] for item in json.loads(input)]
        if command[1] == '--honest':
            self.looks.append(hosts)
            return types.SimpleNamespace(stdout=json.dumps(
                [{'at': at, 'plain': 3, 'other': 0, 'forged': host in self.liars} for at, host in enumerate(hosts)]))
        self.calls.append(hosts)
        rows = []
        for at, host in enumerate(hosts):
            if host in self.silent_once:
                self.silent_once.discard(host)
            elif host not in self.silent:
                rows.append({'at': at, 'delay': 100 + at, 'country': 'IS' if host.startswith('49.') else 'DE', 'exit': host.replace('45.', '93.', 1)})
        return types.SimpleNamespace(stdout=json.dumps(rows))

    def run_robot(self, lists, *options, now=NOW):
        async def fetch(url):
            for name, nodes in lists.items():
                if f'/{name}/' in url:
                    return '\n'.join(map(links.to_link, nodes)).encode()
            raise UnblockError('source_timeout')
        with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
            code = fresh.main(['--engine', 'engine', '--prev-dir', str(self.before), '--out-dir', str(self.out), '--least', '1',
                               '--recheck-wait', '60', *options], fetch=fetch, runner=self.world, sleeper=lambda seconds: None, now=now)
        self.assertEqual(code, 0, self.log.getvalue())
        return [item.server for item in known.previous(self.out)], json.loads((self.out / 'fresh.json').read_text(encoding='utf-8'))

    def published(self, nodes, *, gone=0, ago=3 * HOUR):
        """The branch as the last run has left it."""
        rows = [measured(item, 'IS' if item.server.startswith('49.') else 'DE') for item in nodes]
        (self.before / 'fresh.txt').write_text(fresh.render_links(rows), encoding='utf-8')
        life.save_life(self.before / 'life.json', {
            item.key[:16]: life.LifeEntry(8, NOW_TS - 30 * HOUR, 0, gone) for item in nodes}, NOW)
        times = tuple(NOW_TS - ago - at * 3 * HOUR for at in range(7))
        quality.save_stability(self.before / 'stability.json', quality.StabilityState(
            times, {item.key[:16]: (127, times[-1]) for item in nodes}), NOW)

    def test_a_list_that_does_not_arrive_takes_no_living_server_away(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(9)]
        self.published(ours)
        self.silent = {'45.7.1.1'}
        new = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(100, 105)]
        # All lists but one are out of reach, and the one that came does not have a single known server.
        hosts, summary = self.run_robot({'roosterkid': new})
        self.assertEqual(set(hosts), {item.server for item in ours + new} - self.silent)
        self.assertEqual(summary['carried'], 8)
        self.assertEqual(summary['sources']['openproxylist'], dict(named=5, asked=5, answered=5, alone=5, alone_answered=5))
        entries = life.load_life(self.out / 'life.json', now_ts=NOW_TS)
        self.assertEqual({entries[item.key[:16]].gone for item in ours if item.server not in self.silent}, {NOW_TS})
        self.assertEqual({entries[item.key[:16]].gone for item in new}, {0})

    def test_a_server_that_nobody_names_any_more_leaves_after_two_days(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(5)]
        new = [node('trojan', '45.100.1.1', 'new')]
        self.published(ours, gone=NOW_TS - 47 * HOUR)
        self.assertEqual(len(self.run_robot({'roosterkid': new})[0]), 6)
        self.published(ours, gone=NOW_TS - 49 * HOUR)
        self.assertEqual(self.run_robot({'roosterkid': new})[0], ['45.100.1.1'])
        # When a list names it again, it is like all others.
        hosts, _ = self.run_robot({'roosterkid': new + ours})
        self.assertEqual(len(hosts), 6)
        self.assertEqual({entry.gone for entry in life.load_life(self.out / 'life.json').values()}, {0})

    def test_known_servers_are_asked_first_whatever_the_limit_is(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(10)]
        self.published(ours)
        new = [node('trojan', f'46.{i}.1.1', f'n{i}', name='🇦🇱 Albania') for i in range(60)]
        self.run_robot({'roosterkid': new, 'F0rc3Run': ours}, '--max-candidates', '12')
        self.assertEqual(len(self.calls[0]), 12)
        self.assertLessEqual({item.server for item in ours}, set(self.calls[0]))

    def test_what_answers_has_passed_even_when_its_country_is_full(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(40)]
        self.published(ours)
        self.run_robot({'roosterkid': ours}, '--country-limit', '10', '--per-country', '10')
        entries = life.load_life(self.out / 'life.json', now_ts=NOW_TS)
        self.assertEqual({(entry.checks, entry.misses) for entry in entries.values()}, {(9, 0)})
        state = quality.load_stability(self.out / 'stability.json', now_ts=NOW_TS)
        self.assertEqual({mask & 1 for mask, _ in state.entries.values()}, {1})
        self.assertEqual(len(state.entries), 40)

    def test_a_country_with_hardly_any_servers_gets_a_second_chance(self):
        rare = [node('trojan', '49.1.1.1', 'a'), node('trojan', '49.2.1.1', 'b')]
        many = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(10)]
        self.published(rare + many)
        self.silent_once = {'49.1.1.1', '45.3.1.1'}
        self.silent = {'49.2.1.1'}
        hosts, summary = self.run_robot({'roosterkid': rare + many})
        self.assertIn('49.1.1.1', hosts)
        self.assertNotIn('49.2.1.1', hosts)
        self.assertNotIn('45.3.1.1', hosts)             # Germany has enough without it.
        self.assertEqual(summary['countries'], {'DE': 9, 'IS': 1})
        self.assertEqual(sum('49.1.1.1' in call for call in self.calls), 3)     # silent, then twice an answer
        self.assertLessEqual(summary['recheck']['passed'], summary['recheck']['tested'] + 1)

    def test_false_pages_cost_the_place_for_two_weeks(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(10)]
        twin = node('ss', '45.3.1.1', 'other', port=8388)
        self.published(ours)
        self.liars = {'45.3.1.1'}
        hosts, summary = self.run_robot({'roosterkid': ours + [twin]}, '--honest-budget', '60',
                                        now='2027-01-02T12:00:00Z')
        self.assertIn('45.3.1.1', self.looks[0])
        self.assertNotIn('45.3.1.1', hosts)
        self.assertEqual(summary['false_pages'], {'looked': len(self.looks[0]), 'dropped': 2})
        raw = (self.out / 'stability.json').read_text(encoding='utf-8')
        self.assertNotIn('45.3.1.1', raw)
        self.assertEqual(json.loads(raw)['false_pages'], {honest.mark('45.3.1.1'): NOW_TS})

        # It has become honest again, but for two weeks nobody asks it.
        self.liars, self.calls = set(), []
        for name in ('stability.json', 'life.json', 'fresh.txt'):
            (self.before / name).write_bytes((self.out / name).read_bytes())
        hosts, _ = self.run_robot({'roosterkid': ours}, '--honest-budget', '60', now='2027-01-15T12:00:00Z')
        self.assertNotIn('45.3.1.1', hosts + self.calls[0])
        (self.before / 'stability.json').write_bytes((self.out / 'stability.json').read_bytes())
        hosts, _ = self.run_robot({'roosterkid': ours}, now='2027-01-17T12:00:00Z')
        self.assertIn('45.3.1.1', hosts)

    def test_new_servers_and_the_short_list_are_looked_at_every_time_and_the_others_once_a_day(self):
        ours = [node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(240)]
        new = [node('trojan', f'46.{i}.1.1', f'n{i}') for i in range(5)]
        self.published(ours)
        seen = Counter()
        for at in range(8):
            self.looks.clear()
            self.run_robot({'roosterkid': ours + new}, '--honest-budget', '60', now=f'2027-01-0{2 + (12 + 3 * at) // 24}T{(12 + 3 * at) % 24:02d}:00:00Z')
            looked = {host for hosts in self.looks for host in hosts}
            self.assertLessEqual({item.server for item in new}, looked)
            short = (self.out / 'reliable.txt').read_text(encoding='utf-8')
            self.assertLessEqual({links.parse_link(line).server for line in short.splitlines()}, looked)
            self.assertLess(len(looked), 90)
            seen.update(looked)
        self.assertEqual(set(seen), {item.server for item in ours + new})

    def test_several_doors_are_counted_as_one_machine(self):
        host = '45.1.1.1'
        doors = [node('trojan', host, 'a'), node('ss', host, 'b', port=8388), node('vless', host, uuid(1), port=8443)]
        _, summary = self.run_robot({'roosterkid': doors + [node('trojan', '45.2.1.1', 'c')]})
        self.assertEqual((summary['published'], summary['countries'], summary['machines']), (4, {'DE': 4}, {'DE': 2}))


class Lists(unittest.TestCase):
    def collect(self, answers):
        async def fetch(url):
            for name, nodes in answers.items():
                if f'/{name}/' in url:
                    return '\n'.join(map(links.to_link, nodes)).encode()
            raise UnblockError('source_not_found')
        chosen = [source for source in public_nodes.catalog() if source.id in ('openproxylist', 'f0rc3run', 'v2go')]
        return asyncio.run(sources.collect(fetch, chosen))

    def test_each_list_is_counted_on_its_own_and_mixed_as_before(self):
        both, one, other = (node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(3))
        found = self.collect({'roosterkid': [both, one], 'F0rc3Run': [both, other]})
        self.assertEqual(found.silent, ('v2go',))
        self.assertEqual({item.key for item in found.nodes}, {both.key, one.key, other.key})
        self.assertEqual(len(found.nodes), 3)
        table = sources.results(found, {both.key, one.key}, {both.key})
        self.assertEqual(table['openproxylist'], dict(named=2, asked=2, answered=1, alone=1, alone_answered=0))
        self.assertEqual(table['f0rc3run'], dict(named=2, asked=1, answered=1, alone=0, alone_answered=0))
        self.assertEqual(table['v2go'], dict(named=0, asked=0, answered=0, alone=0, alone_answered=0))
        with self.assertRaises(UnblockError):
            self.collect({})

    def test_a_poor_list_is_asked_last_but_not_what_others_name_or_what_has_answered(self):
        def row(alone, good):
            return dict(named=alone, asked=alone, answered=good, alone=alone, alone_answered=good)
        bad = sources.poor({'sources': {'openproxylist': row(1279, 16), 'f0rc3run': row(20, 0), 'v2go': row(1000, 60), 'x': None}})
        self.assertEqual(bad, {'openproxylist'})
        for broken in (None, [], {}, {'sources': []}, {'sources': {'a': {'alone': True, 'alone_answered': 0}}}):
            self.assertEqual(sources.poor(broken), frozenset())
        shared, lonely, good, before = (node('trojan', f'45.{i}.1.1', f'p{i}') for i in range(4))
        found = self.collect({'roosterkid': [shared, lonely, before], 'F0rc3Run': [shared, good]})
        order = sources.last([lonely, before, shared, good], found, bad, {before.key[:16]})
        self.assertEqual([item.key for item in order], [before.key, shared.key, good.key, lonely.key])


class Files(unittest.TestCase):
    def test_a_broken_branch_is_no_list(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(known.previous(None), [])
            self.assertEqual(known.previous(root), [])
            (root / 'servers').mkdir()
            one = node('trojan', '45.1.1.1', name='🇩🇪 Germany')
            (root / 'fresh.txt').write_bytes(b'\xff\xfe')
            (root / 'servers/DE.txt').write_text('# signed 1\nnonsense\ntrojan://\n' + links.to_link(one) + '\n', encoding='utf-8')
            (root / 'servers/DE.reliable.txt').write_text(links.to_link(node('trojan', '45.2.1.1')), encoding='utf-8')
            with contextlib.suppress(OSError):          # Windows wants a special right for links
                (root / 'servers/NL.txt').symlink_to(root / 'servers/DE.reliable.txt')
            self.assertEqual([item.key for item in known.previous(root)], [one.key])

    def test_the_file_of_lives_is_read_with_three_and_with_four_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'life.json'
            good = {'0' * 16: [5, 100, 0], '1' * 16: [5, 100, 0, 200]}
            bad = {'2' * 16: [5, 100, 0, -1], '3' * 16: [5, 100], '4' * 16: [5, 100, 0, True], '5' * 16: [5, 100, 0, 1, 1]}
            path.write_text(json.dumps({'schema': 1, 'entries': {**good, **bad}}), encoding='utf-8')
            loaded = life.load_life(path)
            self.assertEqual(loaded, {'0' * 16: life.LifeEntry(5, 100), '1' * 16: life.LifeEntry(5, 100, 0, 200)})
            self.assertEqual(json.loads(life.format_life(loaded))['entries'], good)

    def test_days_of_a_server_come_out_of_our_own_file_and_nothing_comes_out_of_a_broken_one(self):
        now = int(time.time())
        doc = {'schema': 1, 'updated_at': '', 'entries': {
            'a' * 16: [100, now - 80 * HOUR, 0], 'b' * 16: [500, now - 900 * HOUR, 0], 'c' * 16: [2, now - 90 * HOUR, 0],
            'd' * 16: [100, now - 80 * HOUR, 1]}}

        async def good(url):
            self.assertEqual(url, known.LIFE_URL)
            return json.dumps(doc).encode()

        async def closed(url):
            raise UnblockError('source_timeout')

        async def strange(url):
            return b'{"schema": 1, "entries": [1]}'
        # The third one has passed two checks only, so it is known for three hours at most.
        self.assertEqual(asyncio.run(known.days_seen(good)), {'a' * 16: 3, 'b' * 16: 7, 'c' * 16: 0})
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(asyncio.run(known.days_seen(closed)), {})
            self.assertEqual(asyncio.run(known.days_seen(strange)), {})

    def test_who_stays_out_survives_a_damaged_file(self):
        mark = honest.mark('45.1.1.1')
        self.assertEqual(honest.clean({mark: NOW_TS, 'x': 1, 'a' * 16: 'soon', 'b' * 16: True}, NOW_TS), {mark: NOW_TS})
        self.assertEqual(honest.clean({mark: NOW_TS - honest.OUT_SECONDS - 1}, NOW_TS), {})
        self.assertEqual(honest.clean([], NOW_TS), {})
        many = honest.clean({f'{at:016x}': NOW_TS - at for at in range(honest.MAX_OUT + 50)}, NOW_TS)
        self.assertEqual(len(many), honest.MAX_OUT)
        self.assertIn(f'{0:016x}', many)

    def test_without_an_answer_of_the_engine_nobody_is_blamed(self):
        def broken(*args, **kwargs):
            raise subprocess.CalledProcessError(1, 'engine')
        nodes = [node('trojan', '45.1.1.1')]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(honest.look(Path('engine'), nodes, runner=broken), (set(), 0))
            for text in ('', '{}', '[{"at": 5, "forged": true}, {"at": true, "forged": true}, 7]', '[{"at": 0, "forged": 1}]',
                         '[{"at": 0, "other": 1}]'):
                answer = honest.look(Path('engine'), nodes, runner=lambda *a, **k: types.SimpleNamespace(stdout=text))
                self.assertEqual(answer[0], set(), text)
        answer = honest.look(Path('engine'), nodes, runner=lambda *a, **k: types.SimpleNamespace(stdout='[{"at": 0, "other": 2}]'))
        self.assertEqual(answer, ({nodes[0].key}, 1))


if __name__ == '__main__':
    unittest.main()
