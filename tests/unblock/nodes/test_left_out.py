"""The owner of a server can have it taken out of the lists that this project publishes."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]


def load(name):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / 'packaging' / f'{name}.py')
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


left_out = load('left_out')
from proxy_workbench.unblock.nodes import links                          # noqa: E402

UUID = '11111111-2222-4333-8444-555555555555'
DIRECT = f'vless://{UUID}@203.0.113.7:443?type=tcp&security=tls&sni=one.example#one'
BEHIND = f'vless://{UUID}@198.51.100.9:443?type=ws&security=tls&sni=front.example.com&host=shop.example.net&path=%2F#two'
OTHER = f'vless://{UUID}@192.0.2.4:443?type=tcp&security=tls&sni=three.example#three'


def digests(*values):
    return frozenset(left_out._digest(left_out.canonical(value)) for value in values)


class Matching(unittest.TestCase):
    def test_an_address_a_network_and_a_name_cover_what_they_should(self):
        for wish, host, expected in (
                ('203.0.113.7', '203.0.113.7', True), ('203.0.113.7', '203.0.113.8', False),
                ('203.0.113.0/24', '203.0.113.200', True), ('203.0.113.0/24', '203.0.114.1', False),
                ('203.0.113.9/24', '203.0.113.200', True),
                ('2001:db8::/32', '2001:db8:1::5', True), ('2001:db8::5', '2001:DB8:0:0::5', True),
                ('203.0.113.7', '::ffff:203.0.113.7', True), ('2001:db8::5', '[2001:db8::5]', True),
                ('example.org', 'example.org', True), ('example.org', 'a.b.Example.org.', True),
                ('example.org', 'notexample.org', False), ('a.example.org', 'example.org', False),
                ('пример.example', 'xn--e1afmkfd.example', True)):
            with self.subTest(wish=wish, host=host):
                self.assertIs(left_out.wanted_out([host], digests(wish)), expected)

    def test_a_wish_for_half_of_the_internet_or_for_nonsense_is_refused(self):
        for value in ('0.0.0.0/0', '10.0.0.0/8', '::/0', '2001::/16', 'com', 'org.', '', 'a b.example', 'http://x.example/'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                left_out.canonical(value)

    def test_nothing_in_the_list_leaves_everything(self):
        self.assertFalse(left_out.wanted_out(['203.0.113.7'], frozenset()))
        self.assertFalse(left_out.wanted_out([None, '', 'not a host'], digests('example.org')))


class ThePublishedLists(unittest.TestCase):
    def test_a_server_is_found_by_its_address_and_by_the_names_it_uses(self):
        nodes = [links.parse_link(line) for line in (DIRECT, BEHIND, OTHER)]
        for wish, left in (('203.0.113.7', ['198.51.100.9', '192.0.2.4']), ('one.example', ['198.51.100.9', '192.0.2.4']),
                           ('example.net', ['203.0.113.7', '192.0.2.4']), ('example.com', ['203.0.113.7', '192.0.2.4'])):
            with self.subTest(wish=wish):
                self.assertEqual([node.server for node in left_out.keep_nodes(nodes, digests(wish))], left)

    def test_finished_lists_lose_the_server_and_keep_every_other_byte(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            (folder / 'servers').mkdir()
            (folder / 'proxies').mkdir()
            (folder / 'fresh.txt').write_text(f'# signed line\n{DIRECT}\n{BEHIND}\n{OTHER}\n', 'utf-8', newline='')
            (folder / 'servers/DE.txt').write_text(f'{OTHER}\n{DIRECT}\n', 'utf-8', newline='')
            (folder / 'proxies.txt').write_text('http://203.0.113.7:8080\nsocks5://192.0.2.4:1080\n', 'utf-8', newline='')
            (folder / 'proxies/http.txt').write_text('203.0.113.7:8080\n192.0.2.5:3128\n', 'utf-8', newline='')
            (folder / 'fresh.json').write_text('{}', 'utf-8')
            self.assertEqual(left_out.clean(folder, digests('203.0.113.0/24')), 4)
            self.assertEqual((folder / 'fresh.txt').read_bytes().decode(), f'# signed line\n{BEHIND}\n{OTHER}\n')
            self.assertEqual((folder / 'servers/DE.txt').read_bytes().decode(), f'{OTHER}\n')
            self.assertEqual((folder / 'proxies.txt').read_bytes().decode(), 'socks5://192.0.2.4:1080\n')
            self.assertEqual((folder / 'proxies/http.txt').read_bytes().decode(), '192.0.2.5:3128\n')
            self.assertEqual(left_out.clean(folder, digests('203.0.113.0/24')), 0)

    def test_the_collectors_do_not_even_ask_such_a_server(self):
        servers, proxies, seeds = load('fresh_servers'), load('fresh_proxies'), load('seed_servers')
        self.assertIs(servers.left_out, left_out)
        self.assertIs(seeds._left_out(), left_out)
        nodes = tuple(links.parse_link(line) for line in (DIRECT, OTHER))
        asked = []

        def engine(*args, **kwargs):
            asked.extend(args[1])
            raise ValueError('far enough')
        wishes = digests('203.0.113.7')
        found = servers.fresh_sources.Found(nodes, {node.key: ('one',) for node in nodes}, ('one',))
        with (tempfile.TemporaryDirectory() as folder, mock.patch.object(left_out, 'load', return_value=wishes),
              mock.patch('sys.stderr')):
            common = ['--engine', 'none', '--out-dir', folder]
            with (mock.patch.object(servers, 'collect_upstream', mock.AsyncMock(return_value=found)),
                  mock.patch.object(servers, 'run_engine', engine)):
                self.assertEqual(servers.main(common), 1)
            self.assertEqual([node.server for node in asked], ['192.0.2.4'])
            # Nor does such a server stay because the last list still had it.
            asked.clear()
            (Path(folder) / 'fresh.txt').write_text(DIRECT + '\n' + OTHER + '\n', 'utf-8')
            servers.fresh_life.save_life(Path(folder) / 'life.json', {
                node.key[:16]: servers.fresh_life.LifeEntry(5, 1_700_000_000) for node in nodes}, '')
            found = servers.fresh_sources.Found((), {}, ('one',))
            with (mock.patch.object(servers, 'collect_upstream', mock.AsyncMock(return_value=found)),
                  mock.patch.object(servers, 'run_engine', engine)):
                self.assertEqual(servers.main([*common, '--prev-dir', folder]), 1)
            self.assertEqual([node.server for node in asked], ['192.0.2.4'])
            asked.clear()
            rows = [proxies.ProxyCandidate(address=f'{ip}:8080', ip=ip, port=8080, kinds=('http',), country=None,
                                           witnesses=1, quick=False) for ip in ('8.8.4.4', '9.9.9.9')]
            with (mock.patch.object(left_out, 'load', return_value=digests('8.8.4.4')),
                  mock.patch.object(proxies, 'collect_upstream_proxies', mock.AsyncMock(return_value=rows)),
                  mock.patch.object(proxies, 'run_proxy_engine', engine)):
                self.assertEqual(proxies.main(common), 1)
            self.assertEqual([row.ip for row in asked], ['9.9.9.9'])

    def test_the_workflow_cleans_what_it_keeps_before_it_writes_and_signs(self):
        text = (ROOT / '.github/workflows/fresh-servers.yml').read_text('utf-8')
        places = [text.index(part) for part in ('left_out.py clean "$PREV"', 'fresh_readme.py --new-dir', 'fresh_sign.py sign')]
        self.assertEqual(places, sorted(places))


class TheFile(unittest.TestCase):
    def test_it_holds_digests_only_and_the_packed_servers_follow_it(self):
        known = left_out.load()
        for row in json.loads((ROOT / 'proxy_workbench/unblock/seed_servers.json').read_text('utf-8'))['nodes']:
            self.assertFalse(left_out.wanted_out([row['options']['server']], known))

    def test_adding_twice_changes_nothing_and_a_damaged_line_stops_the_work(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'left-out.txt'
            path.write_text('# note', 'utf-8')
            self.assertTrue(left_out.add('203.0.113.9/24', path, '2026-12-24'))
            self.assertFalse(left_out.add('203.0.113.0/24', path))
            text = path.read_text('utf-8')
            self.assertNotIn('203', text.replace(left_out._digest('203.0.113.0/24'), ''))
            self.assertEqual(left_out.load(path), digests('203.0.113.0/24'))
            path.write_text(text + '203.0.113.7\n', 'utf-8')
            with self.assertRaises(ValueError):
                left_out.load(path)


if __name__ == '__main__':
    unittest.main()
