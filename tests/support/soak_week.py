"""One real desktop session with a synthetic route, controller, browser and clock."""
from contextlib import ExitStack, closing, contextmanager, nullcontext
from functools import partial
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
import webbrowser

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import control, host, profile
from proxy_workbench.desktop.autostart import AutostartStatus
from proxy_workbench.proxies.jobs import schedule, schedule_runtime
from proxy_workbench.unblock.connection import controller, runtime, runtime_spare, runtime_wake
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.service import service, wake
from tests.unblock.connection.test_unblock_wake import FakeClock, FakeController, FakeCore

CYCLE_SECONDS = 180
DAY = 24 * 3600 // CYCLE_SECONDS
WEEK = 7 * DAY


class Core(FakeCore):
    secret = '-'

    def __init__(self, _cores):
        super().__init__(SimpleNamespace(port=12345), started=runtime.time.monotonic())

    def load(self, nodes, options, **kwargs):
        names = tuple(node.name for node in nodes)
        group = controller.Group(runtime.OPEN, 'select', (*names, runtime.REJECT), names[0])
        self.controller = FakeController(dict(zip(names, (10, 20))), {runtime.OPEN: group})
        self.controller.traffic = self.controller.warnings = lambda closer: ()

    def listen(self, port):
        pass


class Pulse(threading.Event):
    """Wait for the supervisor to finish each turn before moving the clock."""

    def __init__(self):
        super().__init__()
        self.idle = threading.Event()
        self.poll = False

    def wait(self, timeout=None):
        if self.poll:
            self.poll = False
            return super().wait(timeout)
        self.idle.set()
        return super().wait()

    def idle_cpu(self, session):
        # Include a real timer tick between two turns of the supervisor.
        started, cpu = time.monotonic(), time.process_time()
        self.poll = True
        session.look()
        self.settled(session, 'on')
        return round(100 * (time.process_time() - cpu) / (time.monotonic() - started), 3)

    def settled(self, session, expected):
        if not self.idle.wait(30):
            raise TimeoutError('supervisor did not settle')
        self.idle.clear()
        state = session.state()
        if state['state'] != expected or not state['kill_switch'] or state['system_proxy'] is not None:
            raise RuntimeError('unexpected connection state')
        if any(row['event'] == 'supervisor_error' for row in state['events']):
            raise RuntimeError('supervisor error')
        return state


class FirstAnswer(threading.Event):
    def wait(self, timeout=30):
        if not super().wait(timeout):
            raise TimeoutError('session did not answer')
        return True


class Window(control.ControlServer):
    """Wait for the local control socket to close before counting descriptors."""

    def _session(self, connection):
        self.worker = threading.current_thread()
        super()._session(connection)

    def activate(self):
        answer = control.control_request(self.address, self.token, dict(action='activate'))
        if not answer.get('ok'):
            raise RuntimeError('window activation failed')
        self.worker.join(30)
        if self.worker.is_alive():
            raise TimeoutError('window socket still open')
        return answer


def servers(index):
    return [Node.build(dict(type='socks5', server=f'192.0.2.{n}', port=8000 + index),
                       f'node-{n}', 'public') for n in (1, 2)]


@contextmanager
def desktop(home, ahead=0):
    """Only for a temporary profile inside offline_network(). An earlier one goes on `ahead` virtual seconds later."""
    clock, pulse = FakeClock(wall=1_700_000_000.0 + ahead), Pulse()
    routes = ['192.0.2.10']
    layout = profile.Layout(home, home / 'cache', home / 'logs', 'environment', home, 'soak')
    opened = 0

    def browser(url):
        nonlocal opened
        if url != desk.url:
            raise RuntimeError('unexpected page')
        opened += 1
        return True

    with ExitStack() as stack:
        for module in (host, profile, runtime, runtime_spare, runtime_wake, service, wake):
            stack.enter_context(patch.object(module, 'time', clock))
        stack.enter_context(patch.object(runtime, 'Core', Core))
        stack.enter_context(patch.object(runtime, '_past_the_adapter', lambda on: None))
        stack.enter_context(patch.object(host, 'network_fingerprint', lambda: tuple(routes)))
        stack.enter_context(patch.object(host, 'autostart_status', lambda *a, **kw: AutostartStatus('test', False, False)))
        stack.enter_context(patch.object(webbrowser, 'open', browser))
        stack.enter_context(patch.object(schedule_runtime, '_RUNTIMES', {}))
        stack.enter_context(patch.object(schedule, 'Scheduler', partial(schedule.Scheduler, clock=clock.time)))
        stack.enter_context(patch.object(schedule, 'read_system_signal', schedule.PowerSignal))
        connection, _ = db.open_db(home)
        with closing(connection):
            endpoints = [db.upsert_endpoint(connection, f'http://192.0.2.{n}:8080') for n in (1, 2)]
        desk = host.DesktopHost(layout, tray=False)
        desk.url = 'http://127.0.0.1:1/'
        desk.describe_vault = lambda: dict(state='session')
        owner = stack.enter_context(closing(service.Service(home)))
        owner.network = lambda: ' '.join(routes)
        owner._store = Store(home, clock=clock.time, vault=SimpleNamespace(is_enabled=lambda: False))
        owner.open()
        # Jumping over active minutes isn't a sleep. The host signals the actual wakes.
        session = runtime.Session(home, timing=runtime.Timing(wake=CYCLE_SECONDS), route=lambda: tuple(routes),
                                  on_event=owner._session_event, cores=lambda: nullcontext(object()),
                                  device=False, transferable=False)
        session._kick, session._first = pulse, FirstAnswer()
        owner.connection.session = session
        stack.callback(setattr, owner.connection, 'session', None)
        stack.callback(session.stop)
        panel = SimpleNamespace(service=owner, closed=False, brief=owner.connection.view)
        desk.app = SimpleNamespace(_unblock=panel, state=lambda: {})
        window = Window(layout, desk.handle)
        stack.callback(window.stop)
        if not window.start():
            raise RuntimeError('local control socket unavailable')
        session.start(servers(0), Options(allow_public=True))
        pulse.settled(session, 'on')
        start = clock.time()

        def cycle():
            index = opened + 1
            if index > WEEK:
                raise ValueError('week complete')
            clock.advance(120)
            if owner.store.save_public(servers(index)) != 2:
                raise RuntimeError('list replacement failed')
            session.reload(owner.store.nodes())
            pulse.settled(session, 'on')
            session.select('node-2')
            if pulse.settled(session, 'on')['current']['name'] != 'node-2':
                raise RuntimeError('selection failed')
            routes.clear()
            desk.on_network(current=(), source='path', status='offline')
            # The supervisor confirms each changed route on a second observation.
            pulse.settled(session, 'on')
            session.look()
            pulse.settled(session, 'offline')
            if desk.on_sleep()['errors']:
                raise RuntimeError('sleep failed')
            clock.advance(0, wall_extra=60)
            routes.append(f'192.0.2.{10 + index % 20}')
            session._core.controller.health['node-2'] = 'timeout'
            resumed = desk.on_wake(slept_s=60)
            if resumed['jobs']['errors'] or resumed['schedules'].get('at') != clock.time():
                raise RuntimeError('wake failed')
            pulse.settled(session, 'offline')
            session.look()
            state = pulse.settled(session, 'on')
            if state['current']['name'] != 'node-1' or session._core.controller.flushed_dns != 1:
                raise RuntimeError('failed to switch after an outage')
            if owner.store.record(state['nodes'], network=owner.network()) != 2:
                raise RuntimeError('missing probe results')
            with closing(db.connect(home)) as conn:
                db.remove_member(conn, db.PUBLIC_COLLECTION_ID, endpoints[1 - index % 2])
                db.add_member(conn, db.PUBLIC_COLLECTION_ID, endpoints[index % 2], now=clock.time())
                members = db.collection_members(conn, db.PUBLIC_COLLECTION_ID)
                if [member['id'] for member in members] != [endpoints[index % 2]]:
                    raise RuntimeError('database did not replace the list')
            desk.speak(str(index), 'en')
            answer = window.activate()
            if opened != index or answer['open_internet']['phase'] != 'connected':
                raise RuntimeError('window did not show the recovered session')
            return int(clock.time() - start)

        yield cycle, partial(pulse.idle_cpu, session)


def sizes(home):
    return dict(database_bytes=db.database_bytes(home / db.DB_FILENAME),
                journal_bytes=(home / profile.JOURNAL_NAME).stat().st_size,
                list_bytes=(home / 'unblock' / 'nodes.json').stat().st_size)
