"""The page opens first: what is loaded before it, what waits behind it and what nobody may see too early."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tests.support import web_support as ws
from proxy_workbench.base import offers
from proxy_workbench.web import app, later

ROOT = Path(__file__).resolve().parents[2]
#: Parts of the program that nobody needs before the page is there. Each of them loads a hundred others or stands for them.
HEAVY = {'proxies.checks.engine', 'proxies.checks.probes', 'proxies.own.desk', 'proxies.jobs.runner',
         'base.storage.db', 'web.api.server', 'gateway.server', 'unblock.service.service', 'vpn.core',
         'vpn.exits', 'vpn.clients.node_port', 'vpn.ssh.port_panel', 'unblock.connection.handover'}
PANELS = ['_node_port', '_ssh_port'] + ([] if sys.platform == 'win32' else ['_wireguard_port'])

# The real desktop host in a folder of its own. It opens loopback ports of the system's choice, and the browser is a function.
START = """
import json, os, sys, threading, webbrowser
from http.client import HTTPConnection
from tests.support.offline_guard import offline_network
from proxy_workbench import __main__ as entry
from proxy_workbench.desktop import host as desktop

report, hosts, build = {}, [], desktop.DesktopHost.__init__


def remember(self, *args, **options):
    hosts.append(self)
    build(self, *args, **options)


def ask(method, path):
    client = HTTPConnection('127.0.0.1', hosts[0].server.server_port, timeout=60)
    client.request(method, path, headers={'X-Workbench-Token': hosts[0].app.token})
    reply = client.getresponse()
    text = reply.read()
    client.close()
    return reply.status, text, dict(reply.getheaders())


def visit():
    try:
        report['page'] = ask('GET', '/')[0]
        report['settings'] = ask('GET', '/api/settings')[0]
        status, text, _ = ask('GET', '/api/state')
        state = json.loads(text)
        report['state'] = [status, bool(state['api']), bool(state['gateway']['address']), state.get('line_check')]
        report['identity'] = 'X-Workbench-Instance' in ask('HEAD', '/')[2]
        report['later'] = later_parts()
        report['jobs'] = hosts[0].app._job_runner is not None
    except Exception as exc:
        report['error'] = repr(exc)
    hosts[0].quit('command')


def later_parts():
    return [name for name in ('_unblock', '_node_port', '_ssh_port', '_wireguard_port')
            if type(vars(hosts[0].app).get(name)).__name__ == 'Offer']


def opened(url):
    report['before'] = [name for name in sys.modules if name.startswith('proxy_workbench.')]
    report['outside'] = [name for name in ('httpx', 'cryptography') if name in sys.modules]
    report['offered'] = later_parts()
    threading.Thread(target=visit).start()
    return True


webbrowser.open = opened
desktop.DesktopHost.__init__ = remember
with offline_network():
    code = entry.main(['--no-tray', '--api-port=0', '--gateway-port=0'])
print('REPORT ' + json.dumps(dict(report, code=code)))
"""


def temporary(test):
    return Path(test.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()


class WholeStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        home = Path(cls.enterClassContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PROXY_WORKBENCH_DATA=str(home / 'data'),
                   PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_UPDATES='0', PYTHONUTF8='1')
        for name in ('PROXY_WORKBENCH_VPN_PREVIEW', 'PROXY_WORKBENCH_HOST_VPN', 'PROXY_WORKBENCH_SYSTEM_PROXY',
                     'PROXY_WORKBENCH_CACHE', 'PROXY_WORKBENCH_LOGS'):
            env.pop(name, None)
        run = subprocess.run([sys.executable, '-c', START], cwd=ROOT, env=env, text=True, encoding='utf-8',
                             capture_output=True, timeout=110)
        line = next((line for line in run.stdout.splitlines() if line.startswith('REPORT ')), None)
        assert line, run.stdout[-2000:] + run.stderr[-3000:]
        cls.report = json.loads(line.removeprefix('REPORT '))

    def test_the_browser_opens_before_the_heavy_parts_are_loaded(self):
        # 90 modules on a Mac, where 368 were loaded before this order. The other systems have a few of their own.
        before = {name.removeprefix('proxy_workbench.') for name in self.report['before']}
        self.assertLessEqual(len(before), 110, sorted(before))
        self.assertEqual(before & HEAVY, set())
        self.assertEqual(self.report['outside'], [])
        self.assertEqual(self.report['offered'], ['_unblock', *PANELS])

    def test_nothing_is_missing_when_the_answers_come(self):
        self.assertNotIn('error', self.report)
        self.assertEqual((self.report['page'], self.report['settings']), (200, 200))
        # The first state names the local API and the gateway: it was not sent before they were there.
        self.assertEqual(self.report['state'], [200, True, True, True])
        self.assertTrue(self.report['identity'])
        self.assertTrue(self.report['jobs'])
        self.assertIsNone(self.report['code'])

    def test_a_panel_that_nobody_opened_stays_an_offer(self):
        self.assertEqual(self.report['later'], PANELS)


class TheWatchers(unittest.TestCase):
    def test_the_listener_of_each_system_is_light(self):
        # Sleep and the network are watched from the first moment, by another file on each system. All of them are read here.
        for name in ('linux_events', 'windows_events', 'macos_events'):
            with self.subTest(name):
                run = subprocess.run([sys.executable, '-c', f'import sys, proxy_workbench.desktop.{name}\nprint(*sys.modules)'],
                                     cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(run.returncode, 0, run.stderr)
                loaded = {item.removeprefix('proxy_workbench.') for item in run.stdout.split() if item.startswith('proxy_workbench.')}
                self.assertEqual(loaded & HEAVY, set())
                self.assertLess(len(loaded), 20, sorted(loaded))


class FirstScreen(unittest.TestCase):
    def test_its_answers_load_nothing_on_their_own(self):
        # Two threads that load modules at once can meet half a module. So these requests must find everything there.
        code = """
import os, sys, tempfile, threading
from http.client import HTTPConnection
from pathlib import Path
from proxy_workbench.web import app, later
with tempfile.TemporaryDirectory() as folder:
    server = app.make_server(Path(folder), 0, defer_start=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        later.load_first_screen()
        assert 'proxy_workbench.proxies.checks.engine' not in sys.modules
        before = set(sys.modules)
        for method, path in sorted(later.FIRST_SCREEN):
            client = HTTPConnection('127.0.0.1', server.server_port, timeout=30)
            client.request(method, path, headers={'X-Workbench-Token': server.app.token})
            reply = client.getresponse()
            assert reply.status == 200, (path, reply.status, reply.read())
            reply.read()
            client.close()
        print(*sorted(name for name in set(sys.modules) - before if name.startswith('proxy_workbench')))
    finally:
        server.shutdown()
        server.app.close()
        server.server_close()
"""
        env = dict(os.environ, PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_VPN_PREVIEW='0', PROXY_WORKBENCH_SYSTEM_PROXY='0')
        run = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), '')

    def test_what_the_page_loads_keeps_a_limit(self):
        # 7.3 million bytes of files on this day. One heavy picture or a second copy of the words would pass the limit.
        with ws_page(self) as fixture:
            page = fixture.client.get('/')
            files = re.findall(r'(?:<script src|<link rel="stylesheet" href)="([^"]+)"', page.text)
            self.assertGreater(len(files), 50)
            self.assertEqual(len(files), len(set(files)))       # Nothing is asked for twice.
            size = len(page.content) + sum(len(fixture.client.get(name).content) for name in files)
        self.assertLess(size, 9_500_000)


class TheCommandLine(unittest.TestCase):
    def test_a_start_that_names_its_folder_does_not_build_the_parser(self):
        from proxy_workbench import __main__ as entry
        with patch.object(entry, 'cli_commands', side_effect=AssertionError('the parser was built')):
            for argv in ([], ['--background', '--data', 'scan'], ['--data', '/some/folder', '--no-browser'],
                         ['--api-port', '0', '--gateway-port', '0'], ['--data=/some/folder']):
                self.assertEqual(entry.resolve(argv)[0], 'desktop', argv)
        # The same answer as the parser gives, which knows that this option takes a value.
        self.assertIn('scan', entry.cli_commands())
        self.assertIn('--data', entry._CLI_VALUE_OPTIONS)
        for argv in (['--data', '/some/folder', 'scan'], ['scan'], ['--background', 'scan']):
            self.assertEqual(entry.resolve(argv)[0], 'cli', argv)


class ws_page:
    def __init__(self, test):
        self.fixture = ws.ServerFixture(temporary(test))

    def __enter__(self):
        return self.fixture

    def __exit__(self, *_):
        self.fixture.close()


class TheGate(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL='', PROXY_WORKBENCH_VPN_PREVIEW='0',
                                     PROXY_WORKBENCH_SYSTEM_PROXY='0'))
        self.server = app.make_server(temporary(self), 0, defer_start=True)
        self.server.gui_instance = 'a' * 32
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.app.close)
        self.addCleanup(self.server.end_early)

    def ask(self, method, path, timeout=30, body=None):
        client = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=timeout)
        self.addCleanup(client.close)
        client.request(method, path, body, {'X-Workbench-Token': self.server.app.token})
        reply = client.getresponse()
        return reply.status, reply.read(), reply

    def test_the_page_answers_at_once_and_the_state_waits_for_the_ports(self):
        self.server.serve_early()
        self.assertEqual(self.ask('GET', '/')[0], 200)
        self.assertEqual(self.ask('GET', '/app.js')[0], 200)
        answers = {}
        waiting = [threading.Thread(target=lambda path=path: answers.update({path: self.ask('GET', path)}))
                   for path in ('/api/state', '/api/settings', '/licences.txt')]
        for thread in waiting:
            thread.start()
        waiting[0].join(.4)
        self.assertEqual(answers, {})
        self.server.gate.screen.set()
        waiting[1].join(20)
        self.assertEqual(set(answers), {'/api/settings'})
        self.server.app.api_url = 'http://127.0.0.1:1'
        self.assertTrue(self.server.start_is_over())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        for thread in waiting:
            thread.join(20)
        self.assertEqual({path: answer[0] for path, answer in answers.items()},
                         {'/api/state': 200, '/api/settings': 200, '/licences.txt': 200})
        self.assertEqual(json.loads(answers['/api/state'][1])['api'], 'http://127.0.0.1:1')

    def test_an_order_that_comes_too_early_is_carried_out_afterwards(self):
        self.server.serve_early()
        done = threading.Event()
        with patch.object(self.server.app, 'save', side_effect=lambda payload: done.set() or {'saved': payload}):
            answer = []
            thread = threading.Thread(target=lambda: answer.append(self.ask('POST', '/api/settings', body=b'{"a": 1}')))
            thread.start()
            self.assertFalse(done.wait(.4))
            self.server.gate.open()
            thread.join(20)
        self.assertEqual((answer[0][0], json.loads(answer[0][1])), (200, {'saved': {'a': 1}}))

    def test_an_update_hears_of_the_new_version_only_when_all_of_it_is_there(self):
        self.server.serve_early()
        with patch('proxy_workbench.web.http.IDENTITY', .2), self.assertRaises((http.client.HTTPException, OSError)):
            self.ask('HEAD', '/')
        self.server.gate.open()
        status, _, reply = self.ask('HEAD', '/')
        self.assertEqual((status, reply.getheader('X-Workbench-Instance')), (200, 'a' * 32))

    def test_a_very_slow_start_answers_before_the_page_gives_up(self):
        self.server.serve_early()
        with patch.object(later, 'PATIENCE', .2):
            self.assertEqual(self.ask('GET', '/api/state')[0], 200)
        self.assertLess(later.PATIENCE, 25)      # `readStateStream` of the page stops then.

    def test_quit_during_the_start_ends_the_application(self):
        self.server.serve_early()
        self.server.shutdown()
        self.assertFalse(self.server.start_is_over())

    def test_a_stop_of_the_system_ends_the_early_page_without_a_noise(self):
        noise = []
        with patch.object(threading, 'excepthook', noise.append):
            self.server.service_actions = Mock(side_effect=app._RequestedStop)
            self.server.serve_early()
            self.server._early.join(10)
        self.assertEqual(noise, [])


class TheOffer(unittest.TestCase):
    class Application:
        _unblock = offers.Later()

        def __init__(self, deferred):
            self.start_deferred = deferred

    def test_without_a_deferred_start_everything_is_built_at_once(self):
        application = self.Application(False)
        offers.offer(application, '_unblock', 'host', lambda host: [host])
        self.assertEqual(vars(application)['_unblock'], ['host'])
        plain = SimpleNamespace()
        offers.offer(plain, '_unblock', 'host', lambda host: [host])
        self.assertEqual(plain._unblock, ['host'])

    def test_an_offer_is_built_once_and_only_by_a_reader(self):
        application = self.Application(True)
        self.assertIsNone(getattr(application, '_unblock', None))
        calls = []
        offers.offer(application, '_unblock', 'host', lambda host: calls.append(host) or SimpleNamespace(closed=False))
        self.assertFalse(offers.seen(application, '_unblock').closed)
        self.assertIsNone(offers.built(application, '_unblock'))
        self.assertEqual(calls, [])
        found = []
        threads = [threading.Thread(target=lambda: found.append(application._unblock)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((calls, len({id(part) for part in found})), (['host'], 1))
        self.assertIs(offers.built(application, '_unblock'), found[0])

    def test_an_application_that_ends_does_not_build_it_any_more(self):
        application = self.Application(True)
        offers.offer(application, '_unblock', 'host', lambda host: self.fail('built'))
        offers.seen(application, '_unblock').close()
        self.assertTrue(offers.seen(application, '_unblock').closed)
        self.assertIsNone(application._unblock)


class TheTrial(unittest.TestCase):
    def options(self, on_trial):
        from proxy_workbench.desktop import host as desktop
        host = desktop.DesktopHost.__new__(desktop.DesktopHost)
        host.updater = SimpleNamespace(on_trial=on_trial)
        with patch.object(app, 'make_server', return_value=Mock()) as make, patch.object(host, 'adopt'), host.gui_handle():
            app.make_server('data', 0, execute_jobs=True, defer_start=True)
        return make.call_args.kwargs

    def test_a_version_that_was_just_installed_loads_everything_first(self):
        # It says "I am here" when its page is ready. A part that cannot be loaded has to stop it before that word.
        self.assertIs(self.options(True)['defer_start'], False)
        self.assertIs(self.options(False)['defer_start'], True)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TheWait(unittest.TestCase):
    """What a person sees between the page and the first answer of the connection."""

    def setUp(self):
        from tests.unblock.servers.test_unblock_ui import Desktop
        self.held, self.until = [], lambda condition: Desktop.until(self, condition)
        self.answer = lambda route: Desktop.route(self, route)
        Desktop.setUp(self)

    def route(self, route):
        if route.request.url == self.url + 'api/unblock' and self.held is not None:
            return self.held.append(route)
        self.answer(route)

    def shown(self):
        return self.page.evaluate("""() => [...document.querySelectorAll('#page-unblock > :not(.page-heading), #ob-state')]
            .filter(node => node.checkVisibility({visibilityProperty: true})).map(node => node.id)""")

    def test_a_slow_start_is_named_and_shows_no_single_section(self):
        self.page.goto(self.url + '#unblock', wait_until='domcontentloaded')
        self.until("document.querySelector('#page-unblock').classList.contains('active')")
        self.until("getComputedStyle(document.querySelector('#ob-state')).visibility === 'visible'")
        self.assertEqual(self.shown(), ['ob-state'])
        self.assertEqual(self.page.locator('#ob-state').inner_text(), 'Checking the state…')
        held, self.held = self.held, None
        for route in held:
            self.answer(route)
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.assertIn('ob-main', self.shown())


if __name__ == '__main__':
    unittest.main()
