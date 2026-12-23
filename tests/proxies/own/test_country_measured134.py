"""Private checks over real loopback TLS/CONNECT followed by desktop country export."""
import gzip
import json
import os
import ssl
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import exit_country, check as personal_check
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_country_export_flow134 as export
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.vpn.test_vpn_preview import URL


class MeasuredCountryExport(unittest.TestCase):
    _serve = echo.ExitSampleTLSTests._serve
    start = export.CountryExportFlow.start
    assert_routes = export.CountryExportFlow.assert_routes

    def setUp(self):
        # The existing fixture creates a temporary CA, enables offline_network
        # and terminates TLS inside the loopback CONNECT server itself.
        echo.ExitSampleTLSTests.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.dict(os.environ, {exit_country.ENV_NAME: str(self.db),
                                                  'PROXY_WORKBENCH_NETWORK_FACTS': '',
                                                  'PROXY_WORKBENCH_EXIT_DENYLIST': ''}))
        self.client = self.start()
        self.listeners = [self._serve([(200, json.dumps(dict(ip=address)).encode())] * 2)
                          for address in (echo.IP_A, echo.IP_B)]
        self.ports = {host: server.server_port for host, server in zip(export.HOSTS[:2], self.listeners, strict=True)}
        lines = '\n'.join(f'http://{host}:{port}' for host, port in self.ports.items())
        plan = self.desk.handle('preview', dict(text=lines))
        saved = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session'))
        by_proxy = {row['proxy']: row for row in saved['items']}
        self.selection = [{key: by_proxy[f'http://{host}:{port}'][key] for key in ('id', 'revision', 'storage')}
                          for host, port in reversed(self.ports.items())]
        primary = geoip.default_path(self.desk.path.parent)
        primary.parent.mkdir(exist_ok=True)
        primary.write_bytes(gzip.compress(echo.DBIP_CSV.encode()))
        self.secondary = f'{echo.IP_A},{echo.IP_A},DE\n{echo.IP_B},{echo.IP_B},NL\n'
        self.db.write_text(self.secondary)

    def check(self, expected_calls):
        async def resolve(endpoint, *, dual=False):
            self.assertEqual(self.ports[endpoint.host], endpoint.port)
            return '127.0.0.1'

        # Use the normal pinned HTTPX client and verify the exact echo's
        # certificate against only the fixture CA. No system trust changes.
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_verify_locations(cafile=self.ca)
        client = personal_check.private_client

        def scoped(endpoint, address, auth, config):
            return client(endpoint, address, auth, config, target_context=tls, target_url=echo.ECHO_URL)

        with patch.object(personal_check, 'resolve_address', resolve), patch.object(personal_check, 'private_client', scoped):
            self.desk.handle('check', dict(ids=[row['id'] for row in self.selection],
                                           target=echo.ECHO_URL, exit_lookup=True))
            self.desk.worker.join(10)
        self.assertFalse(self.desk.running)
        for server in self.listeners:
            self.assertEqual([path for path, _ in server.tunnels], ['echo.example.test:443'] * expected_calls)
            self.assertEqual([path for path, _ in server.requests], ['/ip'] * expected_calls)
        items = self.desk.handle('list', {})['items']
        self.assertEqual([row['status'] for row in items], ['passed', 'passed'])
        text = json.dumps(items) + '\n'.join(self.desk._db['session'].iterdump())
        for marker in (echo.IP_A, echo.IP_B, self.db.name, str(self.home)):
            self.assertNotIn(marker, text)
        return {row['id']: row['history']['country_evidence'] for row in items}

    def export(self, kind, *, denied=False):
        result = self.client.post(URL, json=dict(action='country-export', format=kind, selection=self.selection,
                                  country_routes=export.ROUTES, confirm=True,
                                  include_credentials=False, confirm_credentials=False))
        self.assertEqual(result.status_code, 400 if denied else 200)
        self.assertIn('no-store', result.headers['cache-control'])
        for marker in (echo.IP_A, echo.IP_B, 'echo.example.test', self.db.name, str(self.home)):
            self.assertNotIn(marker, result.text)
        if denied:
            self.assertEqual(result.json()['code'], 'country_unverified')
            self.assertNotIn('content', result.json())
            for marker in (*export.HOSTS, *export.EXPECTED):
                self.assertNotIn(marker, result.text)
        else:
            self.assert_routes(kind, json.loads(result.json()['content']), False)

    def test_real_measurement_then_country_conflict_never_falls_back_to_old_success(self):
        measured = self.check(1)
        for row, country in zip(self.selection, ('NL', 'DE'), strict=True):
            self.assertEqual(measured[row['id']], dict(status='confirmed', primary=country, secondary=country))
        self.export('clash')
        self.export('sing-box')
        self.db.write_text(self.secondary.replace(',NL', ',FR'))
        measured = self.check(2)
        self.assertEqual(measured[self.selection[0]['id']], dict(status='conflict', primary='NL', secondary='FR'))
        self.assertEqual(measured[self.selection[1]['id']]['status'], 'confirmed')
        self.db.write_text(self.secondary)  # Editing a database cannot alter an existing observation.
        self.export('clash', denied=True)
        self.export('sing-box', denied=True)
        self.assertEqual([len(server.requests) for server in self.listeners], [2, 2])
