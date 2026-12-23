"""Opt-in Desktop downloads and subscription bytes exercised by both local macOS cores."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from http.client import RemoteDisconnected
from pathlib import Path
from unittest.mock import patch

import httpx

from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from tests.project import test_country323 as presets
from tests.vpn import test_country_browser134 as browser
from tests.proxies.own import test_country_export_flow134 as flow
from tests.proxies.checks import test_personal_browser as desktop
from tests.vpn.test_vpn_restore_browser import TRUST

_ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'
_ALLOWED = ('shop.invalid', 'news.invalid', *presets.DIRECT)
_DENIED = ('unknown.invalid', 'sub.bank.invalid', 'sub.shop.invalid', 'optional.example.ru', 'private.invalid')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(_ARCHIVE) and os.environ.get(_SING)
                     and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                     'requires local macOS Mihomo, pinned sing-box and opt-in Chrome')
class NativeDirectCountries(unittest.TestCase):
    button = staticmethod(browser.CountryBrowser.button)
    choose = browser.CountryBrowser.choose
    request = browser.CountryBrowser.request
    read = browser.CountryBrowser.read
    record = flow.CountryExportFlow.record

    def setUp(self):
        desktop.PersonalBrowser.setUp(self)
        self.reader = self.enterContext(httpx.Client(timeout=3, trust_env=False, follow_redirects=False))
        self.panel = self.page.locator('#vpn-preview')
        self.link = self.panel.locator('input[type=password][readonly]')
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import verify_app_routes as lab
        self.lab = lab
        self.relays = relays = self.enterContext(lab.local_relays(True))
        relays.trap.tunnel = True
        self.desk = self.server.app.personal
        self.entries = []
        self.now = time.time()
        for i, (relay, provider, code) in enumerate(((relays.first, 'Alpha', 'DE'), (relays.second, 'Beta', 'NL'))):
            proxy = f'http://fixture:upstream-fixture@{lab.HOST}:{relay.server_port}'
            ticket = self.desk.handle('preview', {'text': proxy})['ticket']
            rows = self.desk.handle('import', {'ticket': ticket, 'storage': 'session', 'provider': provider})['items']
            self.entries.append(next(row for row in rows if row['provider'] == provider))
            self.record(i, code)

    def profiles(self, kind):
        from playwright.sync_api import expect

        save = self.choose(kind, 'Save device profile')
        presets.apply_preset(self)
        trust = self.panel.get_by_label(TRUST)
        passwords = self.panel.get_by_role('checkbox', name='Include passwords', exact=True)
        self.page.on('dialog', lambda d: d.accept())
        trust.check()
        passwords.check()
        with self.request('country-export') as reply, self.page.expect_download() as downloaded:
            save.click()
        self.assertEqual(reply.value.status, 200)
        profile = downloaded.value.path().read_bytes()
        self.assertIn(b'upstream-fixture', profile)
        trust.check()
        passwords.check()
        self.panel.get_by_label('Include DIRECT in this local subscription').check()
        with self.request('issue') as issuance:
            self.button(self.panel, 'Create local subscription').click()
        self.assertEqual(issuance.value.status, 200)
        expect(self.link).to_be_visible()
        url = self.link.input_value()
        self.assertEqual(self.read(url).encode(), profile)
        self.assertEqual(self.read(url).encode(), profile)
        # A changed observation must terminate the original subscription.
        self.record(0, 'FR', age=1)
        self.read(url, revoked=True)
        return profile

    def test_mihomo(self):
        self.exercise('clash')

    def test_sing_box(self):
        self.exercise('sing-box')

    def exercise(self, kind):
        lab, relays = self.lab, self.relays
        profile = self.profiles(kind)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env = {key: str(home) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        options = {'cwd': home, 'env': env, 'umask': 0o077}
        sandbox = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(home), '-p']
        runtime = json.loads(profile)
        # Same reachable address for permitted and blocked names. Neither
        # client gets to use an external resolver. Keep every profile rule.
        names = dict.fromkeys(_ALLOWED + _DENIED, lab.HOST)
        suffix = ':' + str(relays.trap.server_port)
        with vpn_core.reserve_ports() as ports:
            if kind == 'clash':
                data = home / 'data'
                vpn_distribution.install(data, archive=Path(os.environ[_ARCHIVE]))
                core, _, _ = vpn_distribution.resolve_pinned(data)
                run = [core, '-d', home, '-f', '-']
                check = [*run, '-t']
                runtime.update({'port': ports.mixed_port, 'bind-address': lab.HOST, 'log-level': 'info',
                                'authentication': ['workbench:' + ports.password], 'tun': {'enable': False},
                                'hosts': names, 'dns': {'enable': False}, 'geo-auto-update': False})
            else:
                core = Path(os.environ[_SING])
                self.assertEqual(hashlib.sha256(core.read_bytes()).hexdigest(), os.environ[_SING + '_SHA256'])
                version = subprocess.check_output([*sandbox, lab.PROFILE, core, 'version'], timeout=5, **options)
                self.assertIn(('sing-box version ' + os.environ[_SING + '_VERSION']).encode(), version)
                run = [core, 'run', '-c', 'stdin']
                check = [core, 'check', '-c', 'stdin']
                runtime.update(log={'level': 'debug', 'disabled': False},
                               inbounds=[{'type': 'http', 'listen': lab.HOST, 'listen_port': ports.mixed_port,
                                          'users': [{'username': 'workbench', 'password': ports.password}]}],
                               dns={'servers': [{'type': 'hosts', 'tag': 'fixture', 'predefined': names}]})
                runtime['route']['default_domain_resolver'] = 'fixture'
                for server, name in zip((relays.first, relays.second), _ALLOWED[:2], strict=True):
                    server.target = name + suffix
        # Check the downloaded bytes first, before adding test-only listener
        # and name resolution settings to a disposable in-memory copy.
        check = subprocess.run([*sandbox, lab.PROFILE, *check], input=profile,
                               capture_output=True, check=False, timeout=15, **options)
        self.assertEqual(check.returncode, 0, check.stderr[:700])
        command = [*sandbox, lab.PROFILE + relays.sandbox_additions(), *run]
        with tempfile.TemporaryFile(dir=home) as log:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log, **options)
            try:
                with child.stdin:
                    child.stdin.write(json.dumps(runtime).encode())
                self.probe(child, ports, suffix)
            finally:
                lab._stop(child)
            log.seek(0)
            output = log.read()
        tags = ['exit-' + row.id for row in relays.exits] + ['DIRECT'] * len(presets.DIRECT)
        for name, tag in zip(_ALLOWED, tags, strict=True):
            decision = (f'{name}{suffix} match Domain({name}) using {tag}' if kind == 'clash'
                        else f'domain={name} => route({tag})')
            self.assertTrue(decision.encode() in output, name)
        # A refusal should be an explicit policy decision. A failed DNS
        # lookup or an unavailable test server cannot substitute for it.
        rejection = b'match Match using REJECT' if kind == 'clash' else b'] => reject'
        self.assertEqual(output.count(rejection), len(_DENIED) + 1)

    def probe(self, child, ports, suffix):
        lab, relays = self.lab, self.relays
        servers = (relays.first, relays.second, relays.trap)
        for name, server in zip(_ALLOWED, (*servers, relays.trap), strict=True):
            self.assertEqual(lab._macos_request(child, ports, name + suffix), (200, server.marker), name)

        def rejected(name):
            try:
                code, _ = lab._macos_request(child, ports, name + suffix)
            except (RemoteDisconnected, ConnectionResetError):
                return
            self.assertEqual(code, 502, name)

        for name in (*_DENIED, lab.HOST):
            rejected(name)
        self.assertFalse(any(server.invalid for server in servers))
        relays.first.expected = 'disabled'
        rejected(_ALLOWED[0])
        self.assertTrue(relays.first.invalid)
        self.assertFalse(relays.second.invalid or relays.trap.invalid)
        self.assertEqual([server.seen for server in servers], [1, 1, 2])
        self.assertIsNone(child.poll())
