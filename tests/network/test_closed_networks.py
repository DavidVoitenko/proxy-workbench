"""The parts of the laboratory of closed networks that need neither root nor Linux."""
import base64
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[2] / 'packaging/closed_networks'


class ClosedNetworksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = ('lab', 'places', 'report', 'servers', 'press_phone')
        saved = {name: sys.modules.pop(name) for name in names if name in sys.modules}
        try:
            with patch.object(sys, 'path', [str(LAB), *sys.path]):
                import lab
                import places
                import press_phone
                import report
                import servers
        finally:
            for name in names:
                sys.modules.pop(name, None)
            sys.modules.update(saved)
        cls.lab, cls.places, cls.servers, cls.report, cls.press_phone = lab, places, servers, report, press_phone

    def stand(self, folder):
        number = iter(range(1, 250))

        def keys(core, what):
            encode = base64.b64encode if what == 'wg-keypair' else base64.urlsafe_b64encode
            return [encode(bytes([next(number)] * 32)).decode().rstrip('' if what == 'wg-keypair' else '=') for _ in range(2)]

        with patch.object(self.servers, '_keys', keys):
            return self.lab.Lab(folder, Path('core'), folder, folder)

    def test_every_rule_names_its_source(self):
        known = set(re.findall(r'`json:"(\w+)"`', (LAB / 'filter/engine.go').read_text('utf-8')))
        for name in (*self.lab.PROFILES, self.lab.MEMORY):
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
        from proxy_workbench.unblock.nodes.links import parse_links
        from proxy_workbench.unblock.nodes.model import Node
        from proxy_workbench.unblock.nodes.public_nodes import plain, public_host
        with tempfile.TemporaryDirectory() as folder:
            stand = self.stand(Path(folder))
            living = {row.options['server'] for row in stand.servers if row.listed and row.kind not in self.servers.PLAIN}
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
            lists = {path.name: path.read_bytes() for path in Path(folder, 'lists').iterdir() if path.is_file()}
            self.assertEqual(stand.content('strict'), packed)
            self.assertEqual({path.name: path.read_bytes() for path in Path(folder, 'lists').iterdir() if path.is_file()}, lists)
            for scenario in ('packed', 'closed', 'none'):
                stand.content(scenario)
                text = ''.join(path.read_text('utf-8') for path in Path(folder, 'lists').iterdir() if path.stem != 'x')
                self.assertFalse(any(name in text for name in living), scenario)

    def test_the_second_day_has_other_servers_of_the_same_companies(self):
        from proxy_workbench.unblock.nodes import public_nodes
        from proxy_workbench.unblock.nodes.links import parse_links
        with tempfile.TemporaryDirectory() as folder:
            stand, days = self.stand(Path(folder)), []
            for day in (1, 2):
                stand.content('remembers', day)
                files = json.loads(Path(folder, 'files.json').read_text('utf-8'))
                text = Path(files[public_nodes.FRESH.url.removeprefix('https://')]).read_text('utf-8')
                days.append([parse_links(line)[0] for line in text.splitlines()])
                others = [url for source in self.places.catalog() for url in (source['url'], *source.get('mirrors', ()))]
                self.assertFalse(any(Path(files[url.removeprefix('https://')]).exists() for url in others))
            first, second = ({node.server for node in day} for day in days)
            self.assertFalse(first & second)
            nets = [{server.rpartition('.')[0] for server in day} for day in (first, second)]
            self.assertEqual(nets[0], nets[1])
            self.assertEqual(len(nets[0]), 3)
            # The living ones do not stand at the beginning, or any order would find them.
            self.assertFalse(any(node.server.startswith(self.servers.GOOD_NET) for node in days[1][:60]))
            self.assertRegex(days[0][0].name, r' AS\d+$')

    @staticmethod
    def pressed(app='phone', scenario='all', **more):
        return dict(dict(app=app, profile='open', scenario=scenario, connected=True, seconds=3.2, way='public', pages_open=True,
                         big_whole=True, address_hidden=True), **more)

    def test_a_way_that_passes_no_longer_is_named(self):
        report = self.report
        kinds = dict(app='kinds', profile='open', scenario='all', kinds={
            'tuic · rare': dict(answers=True, big=True), 'http · rare': dict(answers=True, big=False), 'vless · rare': dict(answers=False)})
        before = report.summary([self.pressed(), self.pressed(scenario='none', address_hidden=False), kinds])
        self.assertEqual(before['kinds']['open'], {'tuic · rare': 'yes', 'http · rare': 'cut', 'vless · rare': 'no'})
        self.assertEqual(report.lost(before, before), [])
        now = report.summary([self.pressed(connected=False), dict(kinds, kinds={
            'tuic · rare': dict(answers=False), 'http · rare': dict(answers=True, big=True), 'new · rare': dict(answers=False)})])
        self.assertEqual(report.lost(now, before), ['open: a server tuic · rare: was "yes" and is "no"', 'open: phone, all: was "yes" and is "no"'])
        self.assertEqual(report.gained(now, before), ['open: a server http · rare: was "cut" and is "yes"'])
        self.assertEqual(report.lost(before, report.last(Path('no such table'))), [])

    def test_missing_runs_fail_strict_report(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        report = self.report
        kinds = dict(app='kinds', profile='open', scenario='all', kinds={'tuic · rare': dict(answers=True, big=True)})
        before = report.summary([self.pressed(app='phone'), self.pressed(app='computer-with-core'), kinds])
        partial = report.summary([self.pressed(app='phone')])
        self.assertEqual(report.missing(partial, before), [
            'open: a server tuic · rare: missing from this run',
            'open: computer, all: missing from this run'])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            last_file = root / 'last.json'
            last_file.write_text(json.dumps(dict(schema=1, date='2027-01-02', **before)), 'utf-8')
            out_file = root / 'out.json'
            out_file.write_text('{"keep": true}\n', 'utf-8')
            (root / 'phone--open--all.json').write_text(json.dumps(self.pressed(app='phone')), 'utf-8')
            stderr = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
                report.main([str(root), '--last', str(last_file), '--write', str(out_file), '--strict'])
            self.assertEqual(caught.exception.code, 1)
            self.assertIn('missing from this run', stderr.getvalue())
            self.assertEqual(out_file.read_text('utf-8'), '{"keep": true}\n')

    def test_the_two_days_say_how_soon_a_server_works(self):
        def row(name, *took):
            return dict(app='computer-with-core', profile='one-hosting', scenario=name, connected=took[-1] is not None,
                        days=[dict(connected=one is not None, seconds=one) for one in took])
        lines = self.report.days([row('remembers', 9.0, 3.0), row('remembers', 7.0, 5.0), row('forgets', 9.0, None), row('forgets', 8.0, 12.0)])
        self.assertEqual(lines[3:], [
            '- remembers, first day: 7.0, 9.0 (middle 8.0)', '- remembers, next day, other servers of the same companies: 3.0, 5.0 (middle 4.0)',
            '- forgets, first day: 8.0, 9.0 (middle 8.5)', '- forgets, next day, other servers of the same companies: 12.0, 1 times nothing'])
        self.assertEqual(self.report.days([self.pressed()]), [])

    def test_a_page_lost_to_a_reset_counts_only_where_the_filter_resets(self):
        def opens(profile, *pages):
            row = self.pressed(pages=dict(zip('abcd', pages)), pages_open=False) | dict(profile=profile)
            return self.report.summary([row])['presses'][profile]['phone']['all']['opens']
        self.assertEqual(opens('reassembling', '2/3', '3/3', '2/3', '3/3'), 'yes')
        self.assertEqual(opens('reassembling', '2/3', '2/3', '2/3', '3/3'), 'partly')
        self.assertEqual(opens('names-and-freeze', '2/3', '3/3', '3/3', '3/3'), 'partly')
        for name in self.lab.PROFILES:
            settings = json.loads((LAB / f'profiles/{name}.json').read_text('utf-8'))['settings']
            self.assertEqual('foreign_name_resets' in settings, name in self.report.RESETS, name)

    def test_a_seen_address_is_always_a_fault(self):
        report, seen = self.report, self.pressed(address_hidden=False)
        table = report.summary([seen])
        self.assertEqual(report.lost(table, table), ['open: phone, all: a site has seen the address'])
        self.assertEqual(report.lost(report.summary([dict(seen, scenario='none')]), table), [])
        # An ordinary press may end without any server. That way promises nothing about the address.
        self.assertEqual(report.lost(report.summary([dict(seen, way='without_server')]), table), [])

    def test_the_last_table_knows_every_filter(self):
        found = self.report.last()
        self.assertEqual(set(found['kinds']), set(self.lab.PROFILES))
        self.assertEqual(set(found['presses']), set(self.lab.PROFILES))
        for profile, apps in found['presses'].items():
            self.assertLessEqual({'phone', 'computer-with-core'}, set(apps))
            approved = json.loads((LAB / f'profiles/{profile}.json').read_text('utf-8'))['settings'].get('approved_only', False)
            for app in ('phone', 'computer-with-core'):
                self.assertEqual(set(apps[app]), {name for name in self.lab.SCENARIOS if name != 'strict' or approved}, profile)
        self.assertEqual(self.report.lost(found, found), [])

    def test_the_phone_gets_every_file_of_its_package(self):
        files = self.press_phone.package_files()
        self.assertIn('unblock/public_sources.json', files)
        self.assertTrue(all((self.places.ROOT / 'proxy_workbench' / name).is_file() for name in files))
        extras = press_phone.extra_assets(Path('seat'), Path('built'))
        names = {path.name for path in extras}
        self.assertEqual(names, {'seed_servers.json', 'proxy_lists.json', 'direct_sites.json', 'contacts.json', 'help_tree.json'})
        for name in ('contacts.json', 'help_tree.json'):
            path = next(item for item in extras if item.name == name)
            self.assertTrue(path.is_file(), path)

    def test_lab_start_closes_log_handle(self):
        opened = []
        real_open = open

        def tracked_open(file, *args, **kwargs):
            handle = real_open(file, *args, **kwargs)
            if str(file).endswith('test.log'):
                opened.append(handle)
            return handle

        with tempfile.TemporaryDirectory() as folder:
            stand = self.stand(Path(folder))
            fake_proc = type('P', (), {'terminate': lambda self: None, 'wait': lambda self, timeout=None: 0, 'kill': lambda self: None})()
            with patch('builtins.open', tracked_open), patch.object(self.lab.subprocess, 'Popen', return_value=fake_proc):
                stand.start('demo', ['true'], 'test.log')
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed, 'Lab.start log handle must be closed in parent after Popen')

    def test_press_kinds_closes_log_and_waits_for_core(self):
        import io
        from contextlib import redirect_stdout
        with patch.object(sys, 'path', [str(LAB), *sys.path]):
            import press_kinds
        opened, calls = [], []
        real_open = open

        def tracked_open(file, *args, **kwargs):
            handle = real_open(file, *args, **kwargs)
            if str(file).endswith('core.log'):
                opened.append(handle)
            return handle

        class FakeProc:
            def terminate(self):
                calls.append('terminate')

            def wait(self, timeout=None):
                calls.append(('wait', timeout))
                return 0

            def kill(self):
                calls.append('kill')

        with tempfile.TemporaryDirectory() as folder:
            seat = Path(folder)
            (seat / 'order.json').write_text(json.dumps({'sites': ['example.com']}), 'utf-8')
            (seat / 'servers.json').write_text(json.dumps([{'label': 'vless · rare', 'options': {'type': 'vless'}}]), 'utf-8')
            with patch('builtins.open', tracked_open), \
                    patch.dict(sys.modules['os'].environ, {'LAB_CORE': 'core'}), \
                    patch.object(sys, 'argv', ['press_kinds.py', str(seat)]), \
                    patch.object(press_kinds.subprocess, 'Popen', return_value=FakeProc()), \
                    patch.object(press_kinds.time, 'sleep'), \
                    patch.object(press_kinds.measure, 'ask', return_value={'status': 204, 'whole': True, 'bytes': 1 << 20}), \
                    redirect_stdout(io.StringIO()):
                press_kinds.main()
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed, 'core.log handle must be closed after Popen')
        self.assertEqual(calls[0], 'terminate')
        self.assertTrue(any(isinstance(c, tuple) and c[0] == 'wait' for c in calls), f'core.wait() missing: {calls}')

    def test_press_computer_program_closes_on_startup_failure(self):
        with patch.object(sys, 'path', [str(LAB), *sys.path]):
            import press_computer
        opened, calls = [], []
        real_open = open

        def tracked_open(file, *args, **kwargs):
            handle = real_open(file, *args, **kwargs)
            if str(file).endswith('application.log'):
                opened.append(handle)
            return handle

        class DeadProc:
            def poll(self):
                return 1

            def send_signal(self, sig):
                calls.append(('signal', sig))

            def wait(self, timeout=None):
                calls.append(('wait', timeout))
                return 1

            def kill(self):
                calls.append('kill')

        with tempfile.TemporaryDirectory() as folder:
            seat = Path(folder)
            data = seat / 'data'
            data.mkdir()
            with patch('builtins.open', tracked_open), \
                    patch.object(press_computer.subprocess, 'Popen', return_value=DeadProc()), \
                    self.assertRaises(SystemExit):
                press_computer.Program(seat, data)
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed, 'application.log must be closed on startup failure')
        self.assertTrue(any(isinstance(c, tuple) and c[0] == 'wait' for c in calls), f'process must be waited on failure: {calls}')

    def test_the_lists_have_their_hosts(self):
        names = self.places.names()
        for source in self.places.catalog():
            for url in (source['url'], *source.get('mirrors', ())):
                for copy in (url, *self.places.copies(url)):
                    self.assertIn(copy.split('/')[2], names)

    def test_the_replaced_class_is_still_where_the_app_has_it(self):
        replaced = [path.relative_to(LAB / 'phone/replaced') for path in (LAB / 'phone/replaced').rglob('*.java')]
        self.assertEqual([path.name for path in replaced], ['CoreProcess.java'])
        for path in replaced:
            theirs = (self.places.ROOT / 'native/android-vpn/src' / path).read_text('utf-8')
            ours = (LAB / 'phone/replaced' / path).read_text('utf-8')
            for method in re.findall(r'^    public [^(;=]*?(\w+)\(', theirs, re.MULTILINE):
                self.assertRegex(ours, rf'public [^(;=]*\b{method}\(', path)

    def test_strict_workflow_pipes_enable_pipefail(self):
        for name in ('closed-networks.yml', 'client-apps.yml'):
            text = (LAB.parents[1] / '.github/workflows' / name).read_text('utf-8')
            for block in re.split(r'\n\s+- ', text):
                if '--strict' in block and '| tee' in block:
                    self.assertRegex(block, r'set\s+-[a-z]*o\s+pipefail|set\s+-[euo]*o\s+pipefail', name)


if __name__ == '__main__':
    unittest.main()
