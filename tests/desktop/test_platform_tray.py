"""Windows/Linux tray: options, protocol and the pystray mapping, with fakes only.

No real tray, display, login item or network is touched: the backend is a fake
(or a fake ``pystray``/``PIL`` module), the instance is a real
``desktop.ControlServer`` on a temporary local socket, and every test runs
inside ``offline_network``.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from tests.support.offline_guard import offline_network
from proxy_workbench.desktop import host as desktop, platform_tray as pt


def wait_for(predicate, timeout=40.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class FakeBackend:
    """The four calls of a backend, recording what the tray asked for."""

    name = 'fake'

    def __init__(self, probe='', icon_error=None, run_error=None, confirm=True):
        self._probe = probe
        self.icon_error = icon_error
        self.run_error = run_error
        self.confirm = confirm
        self.loaded = []
        self.updates = []
        self.title = None
        self.items = None
        self.dispatch = None
        self.stopped = threading.Event()
        self.stop_calls = 0

    def probe(self):
        return self._probe

    def load_icon(self, path):
        if self.icon_error:
            raise pt.TrayUnavailable(self.icon_error)
        self.loaded.append(Path(path))
        return ('image', str(path))

    def run(self, image, title, items, dispatch, ready):
        if self.run_error:
            raise self.run_error
        self.image, self.title, self.items, self.dispatch = image, title, items, dispatch
        if self.confirm:
            ready(dict(status_item=True, backend=self.name, items=len(items)))
        self.stopped.wait(10)

    def update(self, title, items):
        self.title, self.items = title, items
        self.updates.append((title, items))

    def stop(self):
        self.stop_calls += 1
        self.stopped.set()

    def click(self, label):
        item = next(item for item in self.items if item['label'] == label)
        assert item['enabled'], f'{label} is disabled'
        return self.dispatch(item['action'])


def host_status(running=False, available=3, autostart=False):
    """What ``DesktopHost.status`` returns, with the menu the real function builds."""
    status = dict(
        ok=True, badge=str(available) if available else '—',
        headline='checking proxies 2/5' if running else f'ready: {available} proxies',
        url='http://127.0.0.1:9/',
        run=dict(running=running, phase='scanning' if running else 'idle'),
        pool=dict(available=available, total=available, in_use=0, expired=0),
        gateway=dict(lan=False), platform={}, vault=dict(state='ready'),
        autostart=dict(supported=True, enabled=autostart), migration=None)
    status['menu'] = desktop.tray_menu(status)
    return status


class Instance:
    """A running instance as far as the tray can tell: a real control socket."""

    def __init__(self, layout):
        self.requests = []
        self.running = False
        self.handler = self.default
        self.server = desktop.ControlServer(layout, self.handle, platform='linux')
        self.address = self.server.start()

    def handle(self, request):
        self.requests.append(request)
        return self.handler(request)

    def default(self, request):
        action = request.get('action')
        if action == 'pause':
            self.running = False
            return dict(host_status(running=False), paused=True, reason='')
        if action == 'resume':
            self.running = True
            return dict(host_status(running=True), resumed=True, reason='')
        if action == 'quit':
            return dict(host_status(running=self.running), bye=True)
        return host_status(running=self.running)


class TrayTestCase(unittest.TestCase):
    def setUp(self):
        guard = offline_network()
        self.attempts = guard.__enter__()
        self.addCleanup(guard.__exit__, None, None, None)
        temporary = tempfile.TemporaryDirectory(prefix='pw-tray-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.layout = desktop.resolve_layout({desktop.DATA_ENV: str(self.root / 'data')})
        desktop.ensure_layout(self.layout)
        self.icon = self.root / 'operator-icon.png'
        self.icon.write_bytes(b'not decoded by the fake backend')
        self.options = pt.TrayOptions(requested=True, icon=self.icon)

    def tearDown(self):
        self.assertEqual(list(self.attempts), [])

    def make(self, backend, address='', token='', **kwargs):
        tray = pt.PlatformTray(self.layout, address, token, options=kwargs.pop('options', self.options),
                               platform=kwargs.pop('platform', 'linux'), backend=backend,
                               poll_s=kwargs.pop('poll_s', 30), **kwargs)
        self.addCleanup(tray.stop)
        return tray


@unittest.skipIf(os.name == 'nt', 'the test instance uses a UNIX control socket')
class ProtocolTests(TrayTestCase):
    def setUp(self):
        super().setUp()
        self.instance = Instance(self.layout)
        self.addCleanup(self.instance.server.stop)
        self.assertTrue(self.instance.address)

    def test_menu_and_title_come_from_the_host_and_actions_reach_it(self):
        backend = FakeBackend()
        tray = self.make(backend, self.instance.address, self.instance.server.token)
        status = tray.start(wait_s=5)
        self.assertTrue(status['running'], status)
        self.assertTrue(status['supported'])
        self.assertEqual(status['pid'], 0)
        self.assertEqual(status['backend'], 'fake')
        self.assertEqual(status['path'], str(self.icon))
        self.assertEqual(status['ready']['status_item'], True)
        self.assertEqual(backend.loaded, [self.icon])
        self.assertEqual(backend.title, 'Proxy Workbench — ready: 3 proxies [3]')
        labels = {item['label']: item for item in backend.items if not item['separator']}
        for label in ('Open the interface', 'Pause the check', 'Start the check', 'Quit'):
            self.assertIn(label, labels)
        self.assertTrue(labels['Open the interface']['default'])
        self.assertFalse(labels['Pause the check']['enabled'], 'nothing is running yet')
        self.assertFalse(labels['ready: 3 proxies']['enabled'])
        self.assertIs(labels['Start at login']['checked'], False)

        backend.click('Start the check').join(5)
        self.assertEqual(self.instance.requests[-1]['action'], 'resume')
        self.assertEqual(self.instance.requests[-1]['token'], self.instance.server.token)
        self.assertTrue(wait_for(lambda: backend.title.startswith('Proxy Workbench — checking')))
        labels = {item['label']: item for item in backend.items if not item['separator']}
        self.assertTrue(labels['Pause the check']['enabled'])

        backend.click('Pause the check').join(5)
        self.assertEqual(self.instance.requests[-1]['action'], 'pause')
        self.assertTrue(wait_for(lambda: backend.title.endswith('ready: 3 proxies [3]')))

        backend.click('Open the interface').join(5)
        self.assertEqual(self.instance.requests[-1]['action'], 'activate')

        backend.click('Quit').join(5)
        self.assertEqual(self.instance.requests[-1]['action'], 'quit')
        self.assertTrue(backend.stopped.is_set())
        self.assertTrue(wait_for(lambda: not tray.status()['running']))
        events = [entry['event'] for entry in desktop.read_journal(self.layout)]
        self.assertIn('tray.ready', events)
        self.assertIn('platform_tray.action', events)

    def test_a_refused_action_is_shown_not_hidden(self):
        def refuse(request):
            if request.get('action') == 'pause':
                return dict(host_status(running=True), paused=False, reason='the interface is not up yet')
            return host_status(running=True)
        self.instance.handler = refuse
        backend = FakeBackend()
        tray = self.make(backend, self.instance.address, self.instance.server.token)
        tray.start(wait_s=5)
        backend.click('Pause the check').join(5)
        self.assertTrue(wait_for(lambda: any(item['label'] == 'the interface is not up yet'
                                             for item in backend.items)))
        notice = next(item for item in backend.items if item['label'] == 'the interface is not up yet')
        self.assertFalse(notice['enabled'])

    def test_the_icon_goes_away_when_the_instance_stops_answering(self):
        backend = FakeBackend()
        tray = self.make(backend, self.instance.address, self.instance.server.token, poll_s=0.05)
        self.assertTrue(tray.start(wait_s=5)['running'])
        self.instance.server.stop()
        self.assertTrue(backend.stopped.wait(5), 'a tray must not outlive the application')
        status = tray.status()
        self.assertFalse(status['running'])
        self.assertTrue(status['reason'])
        self.assertIn('platform_tray.lost', [entry['event'] for entry in desktop.read_journal(self.layout)])

    def test_the_menu_follows_a_connection_on_its_way_more_often(self):
        state, asked = dict(phase='checking'), []

        def answer(request):
            asked.append(time.monotonic())
            return dict(host_status(), open_internet=dict(state))
        self.instance.handler = answer
        tray = self.make(FakeBackend(), self.instance.address, self.instance.server.token, poll_s=60)
        with mock.patch.object(pt, 'BUSY_POLL_S', .05):
            tray.start(wait_s=5)
            self.assertTrue(wait_for(lambda: len(asked) > 5))
            state.update(phase='connected')
            self.assertTrue(wait_for(lambda: tray.last_status['open_internet']['phase'] == 'connected'))
            count = len(asked)
            time.sleep(.4)
            self.assertLessEqual(len(asked) - count, 1, 'a quiet connection is asked about in the usual time')

    def test_wrong_token_is_not_treated_as_a_working_tray(self):
        backend = FakeBackend()
        tray = self.make(backend, self.instance.address, 'wrong-token')
        status = tray.start(wait_s=5)
        self.assertIn('token', status['reason'])
        labels = [item['label'] for item in backend.items]
        self.assertEqual(labels[-1], 'Quit')
        self.assertNotIn('Pause the check', labels)

    def test_real_desktop_host_answers_the_tray(self):
        host = desktop.DesktopHost(self.layout, ['--no-browser'], platform='linux', tray=False)
        vault = dict(state='session', reason='test', references=0)
        with mock.patch.object(host, 'describe_vault', return_value=vault), \
                mock.patch.object(desktop, 'enable_autostart') as enable, \
                mock.patch.object(desktop, 'disable_autostart') as disable:
            self.assertTrue(host.claim())
            self.addCleanup(host.release)
            backend = FakeBackend()
            tray = self.make(backend, host.control.address, host.token)
            status = tray.start(wait_s=5)
            self.assertTrue(status['running'], status)
            labels = {item['label']: item for item in backend.items if not item['separator']}
            self.assertFalse(labels['Open the interface']['enabled'], 'no page yet, so nothing to open')
            self.assertTrue(labels['Quit']['enabled'])
            backend.click('Quit').join(5)
            self.assertTrue(host._quitting)
            self.assertTrue(backend.stopped.is_set())
            enable.assert_not_called()
            disable.assert_not_called()


class AvailabilityTests(TrayTestCase):
    def test_desktop_routes_platform_flags_and_starts_the_selected_backend(self):
        from proxy_workbench import __main__
        for system in ('linux', 'win32'):
            with self.subTest(system=system), mock.patch.object(desktop, 'PlatformObserver'), \
                    mock.patch.object(pt, 'PlatformTray') as factory:
                options = ['--platform-tray', '--tray-icon', str(self.icon), '--background', '--no-browser']
                self.assertEqual(__main__.resolve(options)[0], 'desktop')
                host = desktop.DesktopHost(self.layout, options, platform=system)
                self.assertTrue(host.background)
                self.assertEqual(host.argv, ['--no-browser'])
                host.start_platform()
                factory.assert_called_once()
                self.assertEqual(factory.call_args.kwargs['options'].icon, self.icon)
                factory.return_value.start.assert_called_once_with()
                host = desktop.DesktopHost(self.layout, [*options, '--no-tray'], platform=system)
                host.start_platform()
                self.assertIsNone(host.tray)

    def test_macos_is_left_to_the_native_helper(self):
        backend = mock.Mock()
        tray = self.make(backend, platform='darwin')
        status = tray.start()
        self.assertFalse(status['running'])
        self.assertFalse(status['supported'])
        self.assertTrue(status['reason'])
        backend.probe.assert_not_called()

    def test_not_requested_or_disabled_does_nothing(self):
        backend = mock.Mock()
        tray = self.make(backend, options=pt.TrayOptions())
        self.assertFalse(tray.start()['running'])
        tray = self.make(backend, options=pt.TrayOptions(requested=True, disabled=True))
        self.assertIn('--no-tray', tray.start()['reason'])
        backend.probe.assert_not_called()

    def test_missing_backend_is_a_reason(self):
        backend = FakeBackend(probe='the optional pystray package is unavailable')
        tray = self.make(backend)
        status = tray.start(wait_s=5)
        self.assertEqual(status, dict(status, running=False, supported=False,
                                      reason='the optional pystray package is unavailable'))
        self.assertIsNone(backend.dispatch)
        self.assertIn('platform_tray.unavailable',
                      [entry['event'] for entry in desktop.read_journal(self.layout)])

    def test_missing_icon_names_the_flag(self):
        options = pt.TrayOptions(requested=True, icon=self.root / 'absent.png')
        status = self.make(FakeBackend(), options=options).start(wait_s=5)
        self.assertFalse(status['running'])
        self.assertIn('absent.png', status['reason'])

    def test_undecodable_icon_is_a_reason(self):
        status = self.make(FakeBackend(icon_error='cannot decode')).start(wait_s=5)
        self.assertEqual((status['running'], status['supported'], status['reason']),
                         (False, False, 'cannot decode'))

    def test_backend_crash_is_reported_without_waiting_out_the_timeout(self):
        backend = FakeBackend(run_error=RuntimeError('no notification area'))
        started = time.monotonic()
        status = self.make(backend).start(wait_s=10)
        self.assertLess(time.monotonic() - started, 5)
        self.assertFalse(status['running'])
        self.assertIn('no notification area', status['reason'])

    def test_unconfirmed_icon_is_not_reported_running(self):
        backend = FakeBackend(confirm=False)
        tray = self.make(backend, ready_timeout=0.2)
        status = tray.start(wait_s=5)
        self.assertFalse(status['running'])
        self.assertTrue(status['supported'], 'the backend and icon were fine; the icon never appeared')
        self.assertIn('confirm', status['reason'])

    def test_start_does_not_make_the_interface_wait(self):
        backend = FakeBackend(confirm=False)
        tray = self.make(backend)
        started = time.monotonic()
        status = tray.start()
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertFalse(status['running'])
        self.assertTrue(wait_for(lambda: backend.dispatch is not None))
        self.assertTrue(tray.stop())
        self.assertTrue(backend.stopped.is_set())

    def test_reap_and_event_keep_tray_parity(self):
        seen = []
        tray = self.make(FakeBackend(), on_event=lambda name, body: seen.append((name, body)))
        self.assertFalse(tray.reap(desktop.Instance(1, '', '', tray_pid=4242)))
        self.assertEqual(tray.event('wake', {'slept_s': 3}), 'wake')
        self.assertEqual(seen, [('wake', {'slept_s': 3})])
        self.assertIsNone(tray.process)


class OptionTests(TrayTestCase):
    def test_flags_are_read_and_removed(self):
        options, rest = pt.options_from(['--background', '--platform-tray', '--tray-icon', '~/i.png',
                                         '--port', '0'], environ={})
        self.assertTrue(options.requested)
        self.assertEqual(options.source, 'argv')
        self.assertEqual(options.icon, Path('~/i.png').expanduser())
        self.assertEqual(rest, ['--background', '--port', '0'])
        self.assertTrue(options.wanted('win32'))
        self.assertTrue(options.wanted('linux'))
        self.assertFalse(options.wanted('darwin'))
        options, rest = pt.options_from(['--tray-icon=/x.ico'], environ={})
        self.assertEqual((options.requested, options.icon, rest), (False, Path('/x.ico'), []))
        with self.assertRaises(ValueError):
            pt.options_from(['--tray-icon'], environ={})

    def test_no_tray_wins_and_stays_for_the_host(self):
        options, rest = pt.options_from(['--platform-tray', '--no-tray'], environ={})
        self.assertTrue(options.disabled)
        self.assertFalse(options.wanted('linux'))
        self.assertEqual(rest, ['--no-tray'])

    def test_environment_opt_in(self):
        options, _ = pt.options_from([], environ={pt.TRAY_ENV: 'yes', pt.ICON_ENV: '/e.png'})
        self.assertEqual((options.requested, options.source, options.icon), (True, 'env', Path('/e.png')))
        options, _ = pt.options_from([], environ={pt.TRAY_ENV: '0'})
        self.assertFalse(options.requested)

    def test_stored_preference_starts_tray_for_background_login(self):
        options, _ = pt.options_from(['--background'], environ={}, layout=self.layout)
        self.assertFalse(options.requested)
        entry = pt.remember(self.layout, True, icon=self.icon)
        self.assertEqual(entry['icon'], str(self.icon))
        options, rest = pt.options_from(['--background'], environ={}, layout=self.layout)
        self.assertEqual((options.requested, options.source, options.icon), (True, 'preferences', self.icon))
        self.assertEqual(rest, ['--background'])
        # The other desktop decisions are untouched.
        self.assertEqual(desktop.read_preferences(self.layout)['autostart']['enabled'], False)
        pt.remember(self.layout, False)
        self.assertFalse(pt.options_from([], environ={}, layout=self.layout)[0].requested)

    def test_icon_resolution(self):
        self.assertEqual(pt.resolve_icon(self.icon), self.icon)
        with self.assertRaises(pt.TrayUnavailable):
            pt.resolve_icon(self.root / 'missing.png')
        with mock.patch.object(desktop, 'resource_root', return_value=self.root / 'bundle'), \
                mock.patch.object(pt, 'PACKAGE_ICON', self.root / 'no-package.png'):
            with self.assertRaises(pt.TrayUnavailable) as caught:
                pt.resolve_icon()
            self.assertIn(pt.ICON_FLAG, str(caught.exception))
            packaged = self.root / 'bundle' / 'tray' / 'tray-icon.ico'
            packaged.parent.mkdir(parents=True)
            packaged.write_bytes(b'x')
            self.assertEqual(pt.resolve_icon(), packaged)
        # Every build has the sign of the app beside its modules, a frozen one too.
        with mock.patch.object(desktop, 'resource_root', return_value=self.root / 'empty'):
            self.assertEqual(pt.resolve_icon(), pt.PACKAGE_ICON)
        self.assertTrue(pt.PACKAGE_ICON.is_file())

    def test_title_respects_windows_tooltip_limit(self):
        self.assertEqual(pt.tray_title(dict(headline='h', badge='—')), 'Proxy Workbench — h')
        self.assertEqual(pt.tray_title(dict(headline='h', badge='LAN · 4')), 'Proxy Workbench — h [LAN · 4]')
        self.assertEqual(len(pt.tray_title(dict(headline='x' * 300))), pt.TITLE_MAX)
        self.assertEqual(pt.tray_title(None), 'Proxy Workbench')

    def test_menu_normalization(self):
        items = pt.normalize_menu([dict(separator=True), dict(label='info', enabled=True),
                                   dict(separator=True), dict(separator=True), {'label': ''},
                                   'junk', dict(label='Go', action='activate'),
                                   dict(label='Auto', action='autostart', checked=True, enabled=False),
                                   dict(separator=True)])
        self.assertEqual([(i['label'], i['enabled'], i['checked'], i['default'], i['separator'])
                          for i in items],
                         [('info', False, None, False, False), ('', False, None, False, True),
                          ('Go', True, None, True, False), ('Auto', False, True, False, False)])


class PystrayBackendTests(TrayTestCase):
    def fake_pystray(self, has_menu=True):
        module = types.ModuleType('pystray')

        class MenuItem:
            def __init__(self, text, action, enabled=True, checked=None, default=False):
                self.text, self.action, self.enabled = text, action, enabled
                self.checked, self.default = checked, default

        class Menu:
            SEPARATOR = object()

            def __init__(self, *items):
                self.items = items

            def render(self):
                return self.items[0]() if len(self.items) == 1 and callable(self.items[0]) else self.items

        class Icon:
            HAS_MENU = has_menu

            def __init__(self, name, icon, title, menu):
                self.name, self.icon, self.title, self.menu = name, icon, title, menu
                self.visible = False
                self.menu_updates = 0
                self.done = threading.Event()
                module.created = self

            def run(self, setup=None):
                setup(self)
                self.done.wait(10)

            def update_menu(self):
                self.menu_updates += 1

            def stop(self):
                self.done.set()

        module.MenuItem, module.Menu, module.Icon = MenuItem, Menu, Icon
        return module

    def fake_pil(self, size=(1280, 640)):
        package = types.ModuleType('PIL')
        image_module = types.ModuleType('PIL.Image')

        class Picture:
            def __init__(self, size):
                self.size = size
                self.ops = []

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def load(self):
                self.ops.append('load')

            def convert(self, mode):
                self.ops.append(('convert', mode))
                return self

            def crop(self, box):
                self.ops.append(('crop', box))
                return Picture((box[2] - box[0], box[3] - box[1]))

            def resize(self, size):
                return Picture(size)

        image_module.Image = Picture
        image_module.opened = []

        def open_(path):
            image_module.opened.append(path)
            if Path(path).name == 'broken.png':
                raise OSError('cannot identify image file')
            return Picture(size)

        image_module.open = open_
        package.Image = image_module
        return {'PIL': package, 'PIL.Image': image_module}

    def test_probe_reports_each_missing_piece(self):
        backend = pt.PystrayBackend('linux', environ={})
        self.assertIn('DISPLAY', backend.probe())
        with mock.patch.dict(sys.modules, {'pystray': None}):
            reason = pt.PystrayBackend('win32', environ={}).probe()
        self.assertIn('pystray', reason)
        with mock.patch.dict(sys.modules, {'pystray': self.fake_pystray(has_menu=False)}):
            self.assertIn('menu', pt.PystrayBackend('linux', environ={'DISPLAY': ':0'}).probe())
        self.assertTrue(pt.PystrayBackend('darwin', environ={}).probe())

    def test_gtk_fallback_requires_the_actual_gdk_display_to_use_x11(self):
        fake = self.fake_pystray()
        fake.Icon.__module__ = 'pystray._gtk'
        repository = types.ModuleType('gi.repository')
        repository.Gdk = mock.Mock()
        display = repository.Gdk.Display.get_default.return_value
        env = {'DISPLAY': ':0', 'WAYLAND_DISPLAY': 'wayland-0'}
        with mock.patch.dict(sys.modules, {'pystray': fake, 'gi.repository': repository}):
            display.__gtype__ = types.SimpleNamespace(name='GdkWaylandDisplay')
            self.assertIn('AppIndicator', pt.PystrayBackend('linux', environ=env).probe())
            display.__gtype__.name = 'GdkX11Display'
            self.assertEqual(pt.PystrayBackend('linux', environ=env).probe(), '')
            repository.Gdk.Display.get_default.return_value = None
            self.assertIn('GTK', pt.PystrayBackend('linux', environ=env).probe())

    def test_wayland_waits_for_registration_and_recovers_after_panel_restart(self):
        fake = self.fake_pystray()
        fake.Icon.__module__ = 'pystray._appindicator'
        fake.Icon._appindicator = mock.Mock()
        backend = pt.PystrayBackend('linux', environ={'WAYLAND_DISPLAY': 'wayland-0'})
        backend.registered = False
        backend._pystray = fake
        backend.probe = lambda: ''
        backend.load_icon = lambda path: 'image'
        tray = self.make(backend, request=lambda *args: host_status(), address='test',
                         ready_timeout=0.1)
        state = tray.start(wait_s=5)
        self.assertTrue(wait_for(lambda: fake.created.visible))
        self.assertFalse(state['running'])
        self.assertIn('StatusNotifier', state['reason'])
        signal, notify = fake.Icon._appindicator.connect.call_args.args
        self.assertEqual(signal, 'connection-changed')
        for connected in (True, False, True):
            notify(fake.Icon._appindicator, connected)
            state = tray.status()
            self.assertEqual(state['running'], connected)
            self.assertEqual(state['ready']['status_item'], connected)
            self.assertEqual(bool(state['reason']), not connected)

    def test_icon_is_decoded_cropped_and_scaled(self):
        backend = pt.PystrayBackend('win32', environ={})
        with mock.patch.dict(sys.modules, self.fake_pil()):
            image = backend.load_icon(self.icon)
            self.assertEqual(image.size, (pt.ICON_SIZE, pt.ICON_SIZE))
            with self.assertRaises(pt.TrayUnavailable) as caught:
                backend.load_icon(self.root / 'broken.png')
            self.assertIn('broken.png', str(caught.exception))
        with mock.patch.dict(sys.modules, {'PIL': None}):
            with self.assertRaises(pt.TrayUnavailable) as caught:
                backend.load_icon(self.icon)
            self.assertIn('Pillow', str(caught.exception))

    def test_menu_maps_onto_pystray(self):
        fake = self.fake_pystray()
        clicked = []
        ready = []
        items = pt.normalize_menu(host_status(running=True, autostart=True)['menu'])
        with mock.patch.dict(sys.modules, {'pystray': fake}):
            backend = pt.PystrayBackend('win32', environ={})
            self.assertEqual(backend.probe(), '')
            thread = threading.Thread(target=backend.run,
                                      args=('img', 'title', items, clicked.append, ready.append))
            thread.start()
            self.assertTrue(wait_for(lambda: ready))
            icon = fake.created
            self.assertTrue(icon.visible)
            self.assertEqual((icon.icon, icon.title), ('img', 'title'))
            self.assertTrue(ready[0]['status_item'])
            rendered = icon.menu.render()
            self.assertEqual(len(rendered), len(items))
            self.assertIn(fake.Menu.SEPARATOR, rendered)
            entries = {entry.text: entry for entry in rendered if entry is not fake.Menu.SEPARATOR}
            self.assertTrue(entries['Open the interface'].default)
            self.assertTrue(entries['Pause the check'].enabled)
            self.assertFalse(entries['Start the check'].enabled)
            self.assertTrue(entries['Start at login'].checked(entries['Start at login']))
            self.assertIsNone(entries['Quit'].checked)
            self.assertIsNone(entries['checking proxies 2/5'].action)
            entries['Pause the check'].action(icon, entries['Pause the check'])
            entries['Quit'].action(icon, entries['Quit'])
            self.assertEqual(clicked, ['pause', 'quit'])
            backend.update('new title', items[:1])
            self.assertEqual((icon.title, icon.menu_updates, len(icon.menu.render())), ('new title', 1, 1))
            backend.stop()
            thread.join(5)
            self.assertFalse(thread.is_alive())


class ImportTests(unittest.TestCase):
    def test_import_has_no_side_effects(self):
        code = ('import sys, threading; before = threading.active_count(); '
                'import proxy_workbench.desktop.platform_tray; '
                'assert "pystray" not in sys.modules and "PIL" not in sys.modules, sys.modules.keys(); '
                'assert threading.active_count() == before')
        with tempfile.TemporaryDirectory() as home:
            env = {key: value for key, value in os.environ.items()
                   if key in ('PATH', 'SYSTEMROOT', 'PYTHONPATH', 'TMPDIR', 'TEMP', 'TMP')}
            env.update(HOME=home, USERPROFILE=home, PYTHONUTF8='1')
            result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(os.listdir(home), [], 'importing must not write anything')


if __name__ == '__main__':
    unittest.main()
