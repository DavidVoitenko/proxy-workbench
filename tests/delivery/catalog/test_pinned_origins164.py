"""A signed release on pinned GitHub and CDN trees plus independent fallbacks."""
import json
import os
import socket
import sys
import unittest
from unittest.mock import patch

from cryptography import x509

from proxy_workbench.delivery.catalog import mirrors, panel as asset_catalog_panel
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.checks.geography import test_mirrors155 as local


REV = 'a3' * 20
TREE = 'Team-A/Distribution.assets@' + REV
ROOTS = ['github:' + TREE, 'jsdelivr:' + TREE, 'https://downloads.team.example/releases',
         's3:private-backup', 'gcs:final-backup']
HOSTS = ['raw.githubusercontent.com', 'cdn.jsdelivr.net', 'downloads.team.example',
         's3.amazonaws.com', 'storage.googleapis.com']
PREFIXES = ['/Team-A/Distribution.assets/' + REV, '/gh/' + TREE, '/releases',
            '/private-backup', '/final-backup']


class SignedRoots(unittest.TestCase):
    def test_validate_the_whole_list_offline(self):
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError):
            for bad in (ROOTS + ['s3:extra-root'], [], ['github'], ['github:' + TREE[:-1]],
                        ['github:' + TREE.replace(REV, 'main')], ['github:' + TREE.replace(REV, REV.upper())],
                        [ROOTS[0] + '?secret=private'], [ROOTS[0] + '#frag'], [ROOTS[0] + '/subpath'],
                        [ROOTS[0].replace('Team-A', 'a--b')], [ROOTS[0], ROOTS[0].lower()],
                        [ROOTS[0], 'https://' + HOSTS[0] + PREFIXES[0].lower()],
                        ['https://' + HOSTS[0] + PREFIXES[0], ROOTS[0]]):
                with self.subTest(bad=bad), self.assertRaises(VpnError) as refused:
                    mirrors.sources(bad)
                self.assertEqual(refused.exception.code, 'invalid_mirrors')
            self.assertEqual(mirrors.sources(ROOTS), mirrors.sources(ROOTS, assets=True))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class PrivateRelease(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = local.MirrorGroup()
        self.addCleanup(fixture.doCleanups)
        # One loopback server and one short-lived CA. Only the test certificate
        # names and the address mapping change; the client's TLS checks stay on.
        leaf = local.tls._leaf_cert
        alternative = x509.SubjectAlternativeName

        def issue(root, _):
            names = alternative([x509.DNSName(name) for name in HOSTS])
            with patch.object(x509, 'SubjectAlternativeName', return_value=names):
                return leaf(root, HOSTS[0])

        with patch.object(local.tls, '_leaf_cert', side_effect=issue):
            fixture.setUp()
        self.enterContext(patch.object(mirrors, '_address', side_effect={h: '127.0.0.1' for h in HOSTS}.__getitem__))
        self.paths = []
        get = local.Mirror.do_GET

        def record(request):
            self.paths.append((request.headers['Host'], request.path))
            get(request)

        self.enterContext(patch.object(local.Mirror, 'do_GET', record))
        self.plans(ROOTS)

    def plans(self, roots):
        fx = self.fixture.fx
        for path, plan in ((fx.assets_path, fx.assets), (fx.software_path, fx.software)):
            path.write_text(json.dumps(dict(plan, mirrors=roots)))

    def test_github_first_then_all_four_backups_via_desktop(self):
        fx = self.fixture
        # The catalog comes from GitHub, its signature from jsDelivr.
        # An independently missing object takes the other three routes.
        fx.unavailable = {(HOSTS[0], 'catalog.sig'), (HOSTS[1], 'check_bundle.json'),
                          (HOSTS[2], 'check_bundle.json'), (HOSTS[3], 'check_bundle.json')}
        approved = fx.approval(local.SERIAL)
        self.assertEqual(self.paths, [])
        ready = fx.post(approved, 'updates_cached')
        self.assertEqual(set(ready['verified']), {'core', 'desktop', 'data_set'})
        self.assertEqual([(h, n) for h, n, *_ in fx.calls[:7]],
                         [(HOSTS[0], 'catalog.json'), (HOSTS[0], 'catalog.sig'), (HOSTS[1], 'catalog.sig'),
                          *((h, 'check_bundle.json') for h in HOSTS[1:])])
        self.assertEqual({host for host, _ in self.paths}, set(HOSTS))
        for host, path in self.paths:
            self.assertTrue(path.startswith(PREFIXES[HOSTS.index(host)] + '/'), (host, path))
        self.assertIn((HOSTS[0], PREFIXES[0] + '/proxy-workbench/assets/v7/catalog.json'), self.paths)
        self.assertIn((HOSTS[0], PREFIXES[0] + f'/proxy-workbench/desktop/v{fx.fx.desktop.version}/updates.json'),
                      self.paths)
        self.assertTrue(any('/mihomo/' in path and path.endswith('/' + fx.archive) for _, path in self.paths))
        fx.unchanged()

    def test_changed_commit_requires_new_approval_and_wrong_bytes_stop(self):
        fx = self.fixture
        old = fx.approval(local.SERIAL)
        self.plans([ROOTS[0][:-1] + 'f', *ROOTS[1:]])
        fx.post(old, 'download_plan_mismatch')
        self.assertFalse(self.paths)
        fx.files['catalog.sig'] = bytes(64)
        fx.post(fx.approval(local.SERIAL), 'invalid_catalog_signature')
        self.assertEqual({host for host, _ in self.paths}, {HOSTS[0]})
        fx.unchanged()

    def test_desktop_can_review_five_long_paths_without_network(self):
        roots = [f'https://downloads.team.example/{i}/' + 'a' * 463 for i in range(5)]
        self.plans(roots)
        self.assertGreater(self.fixture.fx.assets_path.stat().st_size, 2048)
        plan, _ = asset_catalog_panel._mirror_source(self.fixture.fx.data)
        self.assertEqual(list(plan['mirrors']), roots)
        self.assertEqual(self.paths, [])
