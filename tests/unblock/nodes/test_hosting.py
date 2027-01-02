"""Which hosting companies pass in a network: the rules, the memory of the search, and the number in our own list."""
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.diagnosis import passing
from proxy_workbench.unblock.nodes import hosting, links
from proxy_workbench.unblock.nodes.model import Node

CASES = json.loads((Path(__file__).resolve().parents[2] / 'fixtures/hosting_memory.json').read_text('utf-8'))


def known(rows):
    return {int(name): [good / 1000, expected / 1000, at] for name, (good, expected, at) in rows.items()}


def server(number, network, kind='reality'):
    options = dict(type='trojan', server=f'5.9.{number // 250}.{number % 250 + 1}', port=443, password='x', sni='a.example')
    if kind == 'ss':
        options = dict(type='ss', server=f'5.8.{number // 250}.{number % 250 + 1}', port=443, password='x', cipher='aes-256-gcm')
    return Node.build(options, hosting.titled(f'DE {number}', network), 'public')


class Rules(unittest.TestCase):
    def test_the_cases_that_the_phone_reads_too(self):
        for title, number, shown in CASES['titles']:
            self.assertEqual((hosting.number(title), hosting.shown(title)), (number, shown), title)
        for case in CASES['looks']:
            found = hosting.learn(known(case['known']), [tuple(row) for row in case['rows']], case['now'])
            then = known(case['then'])
            self.assertEqual(found.keys(), then.keys(), case['why'])
            for name, row in found.items():
                for one, other in zip(row, then[name], strict=True):
                    self.assertAlmostEqual(one, other, 2, case['why'])
        for case in CASES['worth']:
            self.assertAlmostEqual(hosting.worth(known(case['known']), case['of'], case['now']), case['then'] / 1000, 2)
        for case in CASES['orders']:
            items = case['items']
            self.assertEqual(hosting.order(range(len(items)), items.__getitem__, known(case['known']), case['now']), case['then'], case['why'])

    def test_a_damaged_memory_is_an_empty_one(self):
        now = 1_800_000_000
        self.assertIsNone(hosting.number('DE · AS\u0661\u0662'))
        row = [1, 2, now]
        cleaned = hosting.clean({'1': row, '0': [1, 2, now], '4294967296': [1, 2, now], '\u0661': [1, 2, now],
                                 '2': [1, 2], 'x': [1, 2, now], '3': [-1, 2, now], '4': [1, 2, now - hosting.AGE],
                                 '5': [1, 2, now + 9 * 86400], '6': [True, 1, now], '7': 'x'}, now)
        self.assertEqual(cleaned, {1: [1, 2, now]})
        cleaned[1][0] = 99
        self.assertEqual(row[0], 1)
        for broken in (None, [], 'x', 5):
            self.assertEqual(hosting.clean(broken, now), {})

    def test_android_hosting_save_is_snapshotted_and_shown_flushes(self):
        root = Path(__file__).resolve().parents[3] / 'native/android-vpn/src/search'
        where = (root / 'Where.java').read_text('utf-8')
        save_body = where.split('private static ', 1)[1].split('void save(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('hosts.save()', save_body.split('FILES.execute(', 1)[0])
        self.assertNotIn('hosts.save()', save_body.split('FILES.execute(', 1)[1])
        known = (root / 'Known.java').read_text('utf-8')
        shown = known.split('static final class Shown {', 1)[1].split('\n    }\n', 1)[0]
        end_body = shown.split('void end() {', 1)[1].split('\n        }\n', 1)[0]
        self.assertIn('hosts(', end_body)
        self.assertIn('ended', end_body)
        hosts_body = shown.split('private void hosts(', 1)[1].split('Where.hosts(context, network,', 1)[0]
        self.assertIn('network.equals(Where.here(context))', hosts_body)

    def test_android_check_flushes_shown_before_every_take(self):
        root = Path(__file__).resolve().parents[3] / 'native/android-vpn/src/search'
        autorun = (root / 'AutoRun.java').read_text('utf-8')
        check_body = autorun.split('Known.Shown shown = strange ? new Known.Shown(context, list).whole()', 1)[1].split(
            '\n    private void take(', 1)[0]
        lines = check_body.splitlines()
        take_indices = [idx for idx, line in enumerate(lines) if 'take(list,' in line]
        self.assertGreaterEqual(len(take_indices), 7)
        for idx in take_indices:
            window = '\n'.join(lines[max(0, idx - 6):idx + 1])
            self.assertIn('shown.end();', window, f'Missing shown.end() before: {lines[idx].strip()}')


class Memory(unittest.TestCase):
    def setUp(self):
        self.saved, self.place = {}, 'home'
        private = SimpleNamespace(get=lambda name, default=None: self.saved.get(name, default), set=lambda **rows: self.saved.update(rows))
        self.service = SimpleNamespace(private=private, place=lambda: self.place, recent=lambda: None, network=lambda: self.place)
        self.memory = passing.Passing(self.service)
        self.nodes = [server(number, (24940, 24940, 24940, 13335)[number % 4]) for number in range(80)]

    def look(self, nodes, opens, cut=()):
        """One search: who answered, whose pages opened and whose stopped halfway. `opens` may also be 'an answer'."""
        rows = [SimpleNamespace(node=node, ok=bool(opens(node)), code=None if opens(node) else 'timeout') for node in nodes]
        cut = {node.key for node in cut}
        opened = {node.key for node in nodes if opens(node) is True and node.key not in cut}
        self.memory.hosted(passing.judged(rows, cut, opened), self.memory.companies())

    def test_a_closed_company_comes_later_and_nobody_is_left_out(self):
        self.assertEqual([node.key for node in self.memory.order(self.nodes)], [node.key for node in self.nodes])
        self.look(self.nodes[:40], lambda node: hosting.number(node.name) == 13335)
        rest = self.nodes[40:]
        ordered = passing.Passing(self.service).order(rest)             # Another start of the application.
        self.assertEqual({hosting.number(node.name) for node in ordered[:8]}, {13335})
        self.assertEqual({node.key for node in ordered}, {node.key for node in rest})
        self.place = 'cafe'                                             # Another network has its own memory.
        self.assertEqual([node.key for node in self.memory.order(rest)], [node.key for node in rest])

    def test_a_connection_that_stops_halfway_is_worse_than_silence(self):
        nodes = self.nodes[:16]
        half = [node for node in nodes if hosting.number(node.name) == 24940]
        self.look(nodes, lambda node: node.key != nodes[3].key, cut=half)
        row = self.saved['passing']['home']['hosts']['24940']
        self.assertEqual(row[0], 0)
        self.assertGreater(row[1], len(half) * 3 / 4)                   # So much it would be for silence.
        self.assertLess(hosting.worth(self.memory._hosted(), 24940, time.time()), .3)

    def test_an_answer_is_no_page(self):
        # Found by packaging/closed_networks: the cut company answers, so it was moved forward, before the one that passes.
        cut, closed, good = ([server(100 * place + number, network) for number in range(20)] for place, network in enumerate((1, 2, 3), 4))
        answers = {node.key for node in cut}
        self.look([*cut, *closed], lambda node: 'an answer' if node.key in answers else False)
        self.assertEqual(self.saved, {})
        self.look([*cut, *closed, good[0]], lambda node: node.key == good[0].key or ('an answer' if node.key in answers else False), cut=cut[:8])
        ordered = [hosting.number(node.name) for node in self.memory.order([*cut[8:], *good[1:5], *closed])]
        self.assertEqual(ordered[:5].count(3), 4, ordered)               # They stood behind twelve others.

    def test_a_search_is_counted_from_its_beginning_and_only_in_its_network(self):
        before, rows = self.memory.companies(), [(24940, hosting.SILENT)] * 6 + [(13335, hosting.OPENED)] * 4
        self.memory.hosted(rows, before)
        once = self.saved['passing']['home']['hosts']['24940'][:2]
        self.memory.hosted(rows, before)        # The next wave of the same search brings the earlier ones along.
        self.assertEqual(self.saved['passing']['home']['hosts']['24940'][:2], once)
        self.place = 'cafe'
        self.memory.hosted(rows, before)
        self.assertEqual(set(self.saved['passing']), {'home'})

    def test_the_first_wave_begins_with_those_that_pass_and_ends_with_the_closed_ones(self):
        # Found by packaging/closed_networks: the first wave ends with the first answers, and a cut server answers as quickly as
        # any other. Four servers that work stood among 220 of two closed companies, and nobody came to them.
        rest = [server(number, 24940 if number % 2 else 64500 + number) for number in range(200)]
        good = [server(1000 + number, 13335) for number in range(4)]
        for place, node in zip((60, 100, 140, 180), good, strict=True):
            rest.insert(place, node)
        now = int(time.time())
        before = {node.key for node in self.memory.first(rest)}
        self.assertFalse(before & {node.key for node in good})
        self.saved['passing'] = {'home': dict(at=now, kinds=dict(tls=[9, 9]), hosts={'13335': [3, .2, now], '24940': [0, 4, now]})}
        first = self.memory.first(rest)
        self.assertEqual([node.key for node in first[:4]], [node.key for node in good])
        self.assertEqual(len(first), passing.FIRST)
        self.assertNotIn(24940, {hosting.number(node.name) for node in first})
        self.assertEqual({node.key for node in self.memory.order(rest)}, {node.key for node in rest})
        # Where the closed company is all there is, its servers are asked at once.
        self.assertEqual(len(self.memory.first([node for node in rest if hosting.number(node.name) == 24940])), passing.FIRST)
        # A company that passes gets a quarter of the wave before the others, and not all of it.
        many = [server(number, 24941 if number < 150 else 13335) for number in range(200)]
        wave = [hosting.number(node.name) for node in self.memory.first(many)]
        self.assertEqual(wave[:17], [13335] * 16 + [24941])

    def test_a_server_of_a_company_that_passes_is_told_apart(self):
        self.assertEqual(self.memory.passes(self.nodes), set())
        self.look(self.nodes[:40], lambda node: hosting.number(node.name) == 13335)
        self.assertEqual(self.memory.passes(self.nodes[40:48]), {self.nodes[43].key, self.nodes[47].key})

    def test_kinds_keep_their_turn(self):
        nodes = [node for pair in zip(self.nodes, (server(number, 13335, 'ss') for number in range(80)), strict=True) for node in pair]
        before = [passing.kind(node) for node in self.memory.order(nodes)]
        self.look(self.nodes[:40], lambda node: hosting.number(node.name) == 13335)
        self.assertEqual([passing.kind(node) for node in self.memory.order(nodes)], before)

    def test_what_says_nothing_teaches_nothing(self):
        self.look(self.nodes, lambda node: False)                       # The network itself was down.
        skipped = [SimpleNamespace(node=node, ok=False, code='not_checked') for node in self.nodes]
        self.assertEqual(passing.judged(skipped, set(), set()), [])
        own = [Node(node.name, node.options, 'personal') for node in self.nodes]
        self.look(own, lambda node: hosting.number(node.name) == 13335)
        plain = [Node('DE', node.options, 'public') for node in self.nodes]
        self.look(plain, lambda node: node.key[0] in '01')
        self.assertEqual(self.saved, {})


class List(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[3] / 'packaging'), *sys.path]):
            import fresh_servers
        cls.fresh = fresh_servers

    def test_the_number_travels_in_the_title_and_people_do_not_see_it(self):
        row = self.fresh.Measured(server(1, None), 'DE', 120, kbps=14_000, life_hours=36, network=24940)
        node = links.parse_link(self.fresh.render_links([row]).strip())
        self.assertEqual(node.name, '\U0001F1E9\U0001F1EA Germany 120 ms · 36 h · 14 Mbps · AS24940')
        self.assertEqual(hosting.number(node.name), 24940)
        self.assertEqual(node.public()['name'], '\U0001F1E9\U0001F1EA Germany 120 ms · 36 h · 14 Mbps')
        self.assertNotIn('AS', self.fresh.render_links([self.fresh.Measured(server(1, None), 'DE', 120)]).partition('#')[2])
        chosen, _ = self.fresh.select_servers([row])
        self.assertEqual(chosen[0].network, 24940)

    def test_the_profile_of_the_iphone_has_no_numbers(self):
        from proxy_workbench.unblock.sharing import iphone_profiles
        nodes = iphone_profiles.parse_public_links(''.join(
            self.fresh.render_links([self.fresh.Measured(server(number, None), 'DE', 120, network=network)])
            for number, network in enumerate((24940, 13335, 24940))))
        self.assertEqual([hosting.number(node.name) for node in nodes], [24940, 13335, 24940])
        for body in (iphone_profiles.build_singbox_profile(nodes).body, iphone_profiles.build_clash_profile(nodes).body):
            self.assertNotIn(b'AS24940', body)
            self.assertNotIn(b'AS13335', body)

    def test_as_only_title_keeps_non_empty_display_and_profile_names(self):
        from proxy_workbench.unblock.sharing import iphone_profiles
        node = Node.build(dict(type='trojan', server='5.9.10.1', port=443, password='x', sni='a.example'), ' · AS24940', 'public')
        self.assertTrue(node.public()['name'].strip())
        selected = iphone_profiles.select_profile_nodes([node])
        self.assertTrue(selected[0].name.strip())
        sb = iphone_profiles.build_singbox_profile([node])
        self.assertTrue(all(item.get('tag', '').strip() for item in sb.config['outbounds']))
        cl = iphone_profiles.build_clash_profile([node])
        self.assertTrue(all(item.get('name', '').strip() for item in cl.config['proxies']))

    def test_numbers_come_from_the_database_or_not_at_all(self):
        import gzip
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path, asked = Path(folder, 'networks.csv.gz'), []

            async def download(target, url, validate):
                body = gzip.compress(b'5.9.0.0,5.9.255.255,24940,Example Hosting\n')
                validate(body)
                asked.append(url)
                target.write_bytes(body)
            network_of = self.fresh.network_numbers(path, download=download)
            self.assertEqual(network_of(self.fresh.dialed_address(server(1, None))), 24940)
            self.assertEqual((network_of('8.8.8.8'), network_of('')), (0, 0))
            self.assertEqual(self.fresh.dialed_address(Node.build(dict(type='trojan', server='a.example', port=443, password='x'))), '')
            self.fresh.network_numbers(path, download=None)
            self.assertEqual(len(asked), 1)

            async def refused(*_, **__):
                raise ValueError('HTTP_500')
            with patch('sys.stderr'):
                self.assertEqual(self.fresh.network_numbers(Path(folder, 'other.gz'), download=refused)('5.9.1.1'), 0)
        self.assertEqual(self.fresh.network_numbers(None)('5.9.1.1'), 0)


if __name__ == '__main__':
    unittest.main()
