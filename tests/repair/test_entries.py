"""Public service requests and the real CLI grammar against an isolated workspace."""
import contextlib
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n, project_sign
from proxy_workbench.unblock.diagnosis.windows_errors import CODES
from proxy_workbench.unblock.service.service import Service
from .test_plan import Fixture


class ServiceActions(Fixture):
    platform = 'linux'

    def setUp(self):
        super().setUp()
        self.service = Service(self.home / 'data')
        self.addCleanup(self.service.close)
        self.enterContext(patch.object(self.service, 'open'))
        self.enterContext(patch('proxy_workbench.repair.host.Host', side_effect=self.host))
        (self.home / '.docker').mkdir()

    def fake(self, *args):
        raise FileNotFoundError

    def test_no_implicit_consent_and_confirmation_is_private_and_single_use(self):
        act = self.service.act
        self.assertEqual('invalid_request', act(dict(action='repair.inspect', port=True))['code'])
        self.assertEqual('invalid_request', act(dict(action='repair.inspect', port=0))['code'])
        review = act(dict(action='repair.inspect', port=8181))
        self.assertTrue(review['ok'], review.get('code'))
        ids = [r['id'] for r in review['rows'] if r.get('change')]
        self.assertEqual(1, len(ids))
        self.assertNotIn('rows', str(self.service.jobs.rows()))
        self.assertNotIn(review['confirm'], str(self.service.jobs.rows()))
        change = dict(action='repair.change', undo=False, selected=ids, confirm=review['confirm'])
        self.assertEqual('invalid_request', act(change)['code'])
        self.assertEqual('confirm_required', act(dict(change, agree=False))['code'])
        self.assertFalse(self.host().directory.exists())
        change.update(agree=True, confirm=act(dict(action='repair.inspect', port=8181))['confirm'])
        self.assertTrue(act(change)['ok'])
        path = self.host().directory / 'docker-proxy.list'
        self.assertIn(':8181', path.read_text(encoding='utf-8'))
        self.assertEqual('confirm_expired', act(change)['code'])
        review = act(dict(action='repair.inspect'))
        self.assertTrue(act(dict(change, confirm=review['confirm'], undo=True))['ok'])
        self.assertFalse(path.exists())

    def test_protection_wins_even_if_enabled_after_preview(self):
        act = self.service.act
        for options in (dict(hide_address=True), dict(kill_switch=True), dict(shield='two'), dict(shield='tor')):
            self.service.private.set(options={})
            review = act(dict(action='repair.inspect'))
            self.service.private.set(options=options)
            ids = [r['id'] for r in review['rows'] if r.get('change')]
            result = act(dict(action='repair.change', undo=False, selected=ids, agree=True, confirm=review['confirm']))
            self.assertEqual('settings_changed', result['code'])
            self.assertEqual('protected', act(dict(action='repair.inspect'))['blocked'])
        self.service.private.set(options={})
        self.service.connection.starting = True
        self.assertFalse(act(dict(action='repair.inspect'))['confirm'])
        self.assertFalse((self.host().directory / 'docker-proxy.list').exists())


class ProxyTools(Fixture):
    def test_proxy_or_port_changed_during_confirmation(self):
        from proxy_workbench.integrations.dev import tools, winhttp
        from tests.integrations.dev.test_emulator import FakeAdb
        from tests.integrations.dev.test_winhttp import FakeNetsh

        serial = 'emulator-5554'
        for kind in ('winhttp', 'emulator'):
            for changed in ('setting', 'port'):
                data = self.home / kind / changed
                fake = FakeNetsh() if kind == 'winhttp' else FakeAdb({serial: ('device', None)})
                endpoint = ('vpn', 8001)

                def confirm(_):
                    nonlocal endpoint
                    if changed == 'port':
                        endpoint = ('vpn', 8002)
                    elif kind == 'winhttp':
                        fake.server = 'localhost:7001'
                    else:
                        fake.devices[serial] = ('device', 'localhost:7001')
                    return 'yes'

                with (self.subTest(kind=kind, changed=changed), patch('subprocess.run', fake),
                      patch.object(tools, 'endpoint', side_effect=lambda *_: endpoint),
                      patch.object(winhttp, '_current_platform', return_value='win32'),
                      patch('builtins.input', side_effect=confirm), contextlib.redirect_stdout(io.StringIO()),
                      contextlib.redirect_stderr(io.StringIO())):
                    extra = ['--serial', serial] if kind == 'emulator' else []
                    status = entry.main(['tools', kind, 'on', '--data', str(data), '--vpn', *extra])
                    self.assertEqual(status, 1)
                    self.assertFalse(any('set' in cmd or 'put' in cmd for cmd in fake.calls))
                    self.assertFalse((data / 'tools').exists())


class ErrorCodes(Fixture):
    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), patch.object(project_sign, 'use')):
            status = entry.main(['diagnose', 'vpn-error', *args, '--data', str(self.home)])
        return status, out.getvalue()

    def test_command_and_shipped_card_agree_in_both_languages(self):
        self.assertEqual(set('628 691 720 789 806 809 868'.split()), set(CODES))
        for lang in ('ru', 'en'):
            with patch.object(i18n, 'LANG', lang):
                catalog = (Path(__file__).resolve().parents[2] / 'frontend' / 'app' / f'{lang}.mjs').read_text(encoding='utf-8')
                keys = dict(re.findall(r"'workspace.unblock.repair\.(\d+)': (.+),", catalog))
                for code in CODES:
                    status, text = self.cli(code, '--json')
                    self.assertEqual(0, status)
                    self.assertEqual(dict(code=code, advice=json.loads(keys[code])), json.loads(text))
        self.assertIn('IPsec', self.cli('809')[1])

    def test_code_is_not_a_command(self):
        for bad in ([], ['809', 'extra'], ['809;echo'], ['999']):
            self.assertEqual(2, self.cli(*bad)[0])

    def test_fix_internet_guides_cover_all_codes_and_rules(self):
        root = Path(__file__).resolve().parents[2]
        for name, help_link in (
            ('fix-internet.md', 'Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'),
            ('fix-internet.ru.md', 'Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'),
        ):
            text = (root / 'docs' / 'start' / name).read_text(encoding='utf-8')
            self.assertIn('\nentrance: both\n', text)
            self.assertIn('\norder: 6.5\n', text)
            self.assertNotIn('\u2014', text)
            for code in CODES:
                self.assertIn(f'**{code}:**', text)
            self.assertTrue(text.rstrip().endswith(help_link))
