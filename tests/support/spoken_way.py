"""The page "Internet" on a real loopback server with a made-up connection: the way that a screen reader goes.

Chrome without a window uses it, and NVDA and VoiceOver on machines of GitHub. Nothing here opens a connection: the
answers of the service come from the same stand-in as in the tests of the page.
"""
from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
import tempfile
import time
from unittest import mock

from proxy_workbench.unblock.service import service
from proxy_workbench.web.assets import UI_ASSETS
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed

COUNTRIES = (('NL', 5, 3, 40), ('JP', 2, 1, 390), ('DE', 4, 2, 60))        # In the lists, working, milliseconds.


class Way(ExitStack):
    """`url` is the page. The methods do what the network would do meanwhile.

    With `language` every browser gets the page in it, as after a choice in the menu. Otherwise the browser decides.
    """

    def __init__(self, language=None):
        super().__init__()
        self.language = language

    def __enter__(self):
        super().__enter__()
        self.attempts = self.enter_context(offline_network())
        self.enter_context(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', lambda _self: True))
        self.stub, self.broken = Stub(), False
        self.enter_context(mock.patch.object(service, 'handler', lambda _app, payload: self.stub.handle(payload)))
        if self.language:
            first = Path(self.enter_context(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / 'bootstrap.js'
            script, *kind = UI_ASSETS['/bootstrap.js']
            first.write_text(f"localStorage.setItem('proxy-workbench-lang', '{self.language}');\n" + script.read_text('utf-8'), 'utf-8')
            self.enter_context(mock.patch.dict(UI_ASSETS, {'/bootstrap.js': (first, *kind)}))
        server = web_support.ServerFixture(Path(self.enter_context(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))))
        self.callback(server.close)
        self.url = f'http://127.0.0.1:{server.server.server_port}/'
        state = self.stub.state
        state['nodes'] = [node(number, name=f'Free {code}', source='public', country=code, country_checked=True, last=passed(latency))
                          for number, (code, _, _, latency) in enumerate(COUNTRIES, 1)]
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.stub.replies['countries'] = lambda body: dict(
            ok=True, usual=[], chosen=state['options'].get('country', ''), due=False, unnamed=0,
            countries=[dict(country=code, count=count, own=0, working=working, latency_ms=latency)
                       for code, count, working, latency in COUNTRIES])
        self.stub.replies['auto.start'] = self._start
        self.stub.steps = 2
        return self

    def _start(self, body):
        """Look for a way, as the button does it. It takes two looks of the page at the state."""
        state = self.stub.state
        wanted = body.get('country') or state['options'].get('country', '')
        steps = [dict(way='public', state='trying', code=None)]
        state['auto'].update(asked=True, running=True, steps=steps, code=None, country=dict(country=wanted) if wanted else None)
        state['session'].update(running=True, phase='checking', code=None, current=None)

        def done():
            code = 'nothing_worked' if self.broken else None
            steps[0].update(state='failed' if self.broken else 'chosen', code='timeout' if self.broken else None)
            state['auto'].update(running=False, code=code)
            if self.broken:
                return state['session'].update(running=False, phase='stopped', code=code, current=None)
            self.stub.connected()
            row = next(item for item in state['nodes'] if item['country'] == (wanted or 'NL'))
            state['session'].update(way='public', mode='all', sites='connection', current=dict(
                id=row['id'], name=row['name'], latency_ms=row['last']['latency_ms'], source='public', country=row['country'], tool=None))
        return self.stub.job('auto.start', done, dict(way='public'), 'nothing_worked' if self.broken else None)

    def cut(self):
        """The network closes every server. The next search finds nothing."""
        self.broken = True
        self.stub.state['session'].update(running=False, phase='stopped', code='nothing_worked', current=None)
        self.stub.state['auto'].update(running=False, code='nothing_worked', steps=[dict(way='public', state='failed', code='timeout')])

    def repair(self):
        """And now they answer again."""
        self.broken = False

    def loaded(self, seconds=30):
        """The page has asked for the state, so what it shows now is the real beginning."""
        deadline = time.monotonic() + seconds
        while not any(call['action'] == 'state' for call in self.stub.calls):
            if time.monotonic() > deadline:
                raise TimeoutError('the page does not ask for the state')
            time.sleep(.05)

    def searches(self):
        """How many times the page has asked for a way."""
        return sum(call['action'] == 'auto.start' for call in self.stub.calls)

    def phase(self, wanted, *, after=None, seconds=30):
        """Wait for a phase. With `after` the page has to ask for a way first, more often than so many times."""
        deadline = time.monotonic() + seconds
        while self.stub.state['session']['phase'] != wanted or after is not None and (
                self.searches() <= after or self.stub.state['auto']['running']):
            if time.monotonic() > deadline:
                raise TimeoutError(f'the page did not reach {wanted}: {self.stub.state["session"]["phase"]}')
            time.sleep(.05)
