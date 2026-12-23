"""The parts of the laboratory of closed networks that need neither root nor Linux."""
import base64
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1] / 'packaging/closed_networks'


class ClosedNetworksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, 'path', [str(LAB), *sys.path]):
            import lab
            import places
            import servers
        cls.lab, cls.places, cls.servers = lab, places, servers

    def stand(self, folder):
        number = iter(range(1, 250))

        def keys(core, what):
            encode = base64.b64encode if what == 'wg-keypair' else base64.urlsafe_b64encode
            return [encode(bytes([next(number)] * 32)).decode().rstrip('' if what == 'wg-keypair' else '=') for _ in range(2)]

        with patch.object(self.servers, '_keys', keys):
            return self.lab.Lab(folder, Path('core'), folder, folder)

    def test_every_rule_names_its_source(self):
        known = set(re.findall(r'`json:"(\w+)"`', (LAB / 'filter/engine.go').read_text('utf-8')))
        for name in self.lab.PROFILES:
            profile = json.loads((LAB / f'profiles/{name}.json').read_text('utf-8'))
            self.assertEqual(profile['id'], name)
            rules = set(profile['settings']) - {'hops_behind'}
            self.assertLessEqual(rules, known, name)
            #: What belongs to another rule and has its source there.
            part_of = {'approved_nets': 'approved_only', 'hosting_nets': ('freeze_bytes', 'cdn_packets', 'encrypted_nets'), 'cdn_nets': 'cdn_packets',
                       'encrypted_ban_seconds': 'encrypted_share', 'inside_proxies': 'reassembly', 'openvpn': 'quic', 'wireguard': 'quic',
                       'blocked_names': 'name_action', 'name_action': ('blocked_names', 'penalty_seconds')}
            for rule in rules:
                others = part_of.get(rule, ())
                self.assertTrue({rule, *([others] if isinstance(others, str) else others)} & set(profile['sources']), f'{name}: {rule}')

    def test_the_application_reads_its_lists(self):
        from proxy_workbench.unblock.links import parse_links
        from proxy_workbench.unblock.model import Node
        from proxy_workbench.unblock.public_nodes import plain, public_host
        with tempfile.TemporaryDirectory() as folder:
            stand = self.stand(Path(folder))
            living = {row.options['server'] for row in stand.servers if row.kind not in self.servers.PLAIN}
            packed = stand.content('all')
            self.assertLessEqual(living, {row['options']['server'] for row in packed})
            for row in packed:
                node = Node.build(row['options'], row['name'], 'public')
                self.assertTrue(public_host(node.server) and not plain(node), row)
            found = set()
            for source in self.places.catalog():
                text = Path(folder, 'lists', source['id'] + '.txt').read_text('utf-8')
                if source['format'] == 'clash':
                    found.update(row['server'] for row in json.loads(text)['proxies'])
                    continue
                if source['format'] == 'base64':
                    text = base64.b64decode(text).decode()
                found.update(parse_links(line)[0].server for line in text.splitlines())
            self.assertLessEqual(living, found)
            for scenario in ('packed', 'closed', 'none'):
                stand.content(scenario)
                text = ''.join(path.read_text('utf-8') for path in Path(folder, 'lists').iterdir() if path.stem != 'x')
                self.assertFalse(any(name in text for name in living), scenario)

    def test_the_phone_gets_every_file_of_its_package(self):
        with patch.object(sys, 'path', [str(LAB), *sys.path]):
            import press_phone
        files = press_phone.package_files()
        self.assertIn('unblock/public_sources.json', files)
        self.assertTrue(all((self.places.ROOT / 'proxy_workbench' / name).is_file() for name in files))

    def test_the_lists_have_their_hosts(self):
        names = self.places.names()
        for source in self.places.catalog():
            for url in (source['url'], *source.get('mirrors', ())):
                self.assertIn(url.split('/')[2], names)


if __name__ == '__main__':
    unittest.main()
