"""Use the Desktop application export on macOS without native process lookup."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.vpn import test_vpn_preview as desktop
from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')


class DarwinExport(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.profile = self.home / 'workbench-apps.yaml'
        self.profile.touch(mode=0o600)
        self.owner = parse_exit('http://fixture:example@127.0.0.1:19881', source=Source.OWNER_APPROVED)

    def save(self, raw):
        self.profile.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def test_require_the_reviewed_bytes_an_approved_local_exit_and_the_exact_policy(self):
        raw = routes.render([self.owner], ['curl'], blocked_apps=['nc']).to_bytes()
        digest = self.save(raw)
        self.assertEqual(mac._export_rules(self.profile, digest.upper(), self.owner), (['curl'], ['nc']))
        for wrong in (None, '', digest + ' ', '0' * 64):
            with self.assertRaisesRegex(VpnError, '^profile_mismatch$'):
                mac._export_rules(self.profile, wrong, self.owner)
        self.save(routes.render([self.owner], ['nc']).to_bytes())
        with self.assertRaisesRegex(VpnError, '^profile_mismatch$'):
            mac._export_rules(self.profile, digest, self.owner)
        for other in (parse_exit('http://127.0.0.1:19882', source=Source.OWNER_APPROVED),
                      parse_exit('http://fixture:example@127.0.0.1:19881', source=Source.IMPORT)):
            with self.assertRaisesRegex(VpnError, '^invalid_profile$'):
                mac._export_rules(self.profile, self.save(raw), other)
        for wrong in (b'', b'[]', b'\xff', b' ' * 65537, raw + raw, raw.replace(b'"mode":', b'"mode":"rule","mode":'),
                      raw.replace(b'PROCESS-NAME', b'IN-USER'), raw.replace(b'MATCH,REJECT', b'MATCH,DIRECT'),
                      raw.replace(b'nc,REJECT', b'CURL,REJECT'), raw.replace(b'UDP,REJECT', b'TCP,REJECT'),
                      raw.replace(b'127.0.0.1', b'127.0.0.2'), raw.replace(b'exit-', b'fake-'),
                      routes.render([self.owner], ['curl'], include_credentials=True, confirm=True).to_bytes()):
            with self.assertRaisesRegex(VpnError, '^invalid_profile$'):
                mac._export_rules(self.profile, self.save(wrong), self.owner)
        direct = routes.render([self.owner], ['curl'], direct_apps=['nc'], confirm_direct=True).to_bytes()
        with self.assertRaisesRegex(VpnError, '^direct_unsupported$'):
            mac._export_rules(self.profile, self.save(direct), self.owner)
        for addr in ('127.0.0.1:443', 'example.invalid:19999'):
            remote = parse_exit('http://' + addr, source=Source.OWNER_APPROVED)
            with self.assertRaisesRegex(VpnError, '^local_exit_required$'):
                mac._export_rules(self.profile, self.save(routes.render([remote], ['curl']).to_bytes()), remote)

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS user and private file permissions')
    def test_no_client_or_core_needed_for_refusal(self):
        digest = self.save(routes.render([self.owner], ['curl']).to_bytes())

        def route(path, **options):
            mac.route_export(None, self.owner, None, {}, path, lab.HOST, 19882, sha256=digest, **options)

        with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
            route(self.profile, include_credentials=True)
        link = self.home / 'link'
        link.symlink_to(self.profile)
        with self.assertRaisesRegex(VpnError, '^unsafe_path$'):
            route(link)
        self.profile.chmod(0o644)
        with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'):
            route(self.profile)

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_desktop_export_to_two_real_children(self):
        client = desktop.DesktopPreview.start(self)
        relays = self.enterContext(lab.local_relays(True))
        # As in DesktopPreview.grant, supply synthetic, session-only measurement evidence.
        endpoint = relays.exits[0].entry.endpoint
        ticket = self.desk.handle('preview', dict(text=f'http://fixture:upstream-fixture@{endpoint.host}:{endpoint.port}'))
        item, = self.desk.handle('import', dict(ticket=ticket['ticket'], storage='session', provider='QA'))['items']
        conn = self.desk._db['session']
        now = time.time()
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], 'https://owner.invalid/status',
                                                'passed', 25., now))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=25 WHERE id=?", (now, item['id']))
        selection = [{key: item[key] for key in ('id', 'storage', 'revision')}]
        response = client.post(desktop.URL, json=dict(
            action='app-export', format='clash', selection=selection, confirm=True, apps=['curl'], blocked_apps=['nc'],
            direct_apps=[], confirm_direct=False, include_credentials=False, confirm_credentials=False))
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['filename'], self.profile.name)
        raw = result['content'].encode()
        self.assertNotIn(b'upstream-fixture', raw)
        digest = self.save(raw)
        mac.vpn_distribution.install(self.home / 'data', archive=Path(ARCHIVE))
        self.assertEqual(lab._exercise_export(self.home, relays, self.profile, digest, 'curl', 'nc'),
                         dict(curl=200, nc='app_blocked'))
        self.assertEqual(self.profile.read_bytes(), raw)

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_real_cli_inverts_the_rules_and_denies_an_unlisted_child(self):
        with redirect_stdout(io.StringIO()) as out:
            status = lab.main(['--archive', ARCHIVE, '--macos-export'])
        report = json.loads(out.getvalue())
        self.assertEqual(status, 0, report)
        self.assertEqual(report['macos_export'], dict(
            verified_owners=True, direct_requests=0, core_rule='SRC-PORT',
            checks=[dict(curl=200, nc='app_blocked'), dict(curl='app_blocked', nc=200)]))
        self.assertNotIn('macos_native', report)
