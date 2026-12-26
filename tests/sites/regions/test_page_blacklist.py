"""Offline tests for page_blacklist (idea-239: on-demand DNSBL check with meanings & delist steps)."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as program
from proxy_workbench.sites.regions import page_blacklist
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


class PageBlacklistTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_validate_ip_rejects_private_and_garbage(self):
        self.assertEqual(page_blacklist.validate_ip('8.8.8.8'), '8.8.8.8')
        self.assertEqual(page_blacklist.validate_ip('2001:4860:4860::8888'), '2001:4860:4860::8888')
        for bad in ('', '127.0.0.1', '10.0.0.1', '192.168.1.5', '198.51.100.1', '::1', 'example.com', 'not-an-ip'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                page_blacklist.validate_ip(bad)

    def test_clean_listed_pbl_and_tor(self):
        def clean_resolver(query):
            if query.startswith('2.0.0.127.'):
                return dict(rcode='NOERROR', addresses=('127.0.0.2',))
            return dict(rcode='NXDOMAIN', addresses=())

        clean = page_blacklist.check_blacklist('8.8.8.8', resolver=clean_resolver, check_liveness=True)
        self.assertEqual(clean['verdict'], 'clean')
        self.assertEqual(clean['listed_zones'], [])
        self.assertFalse(clean['tor_exit'])
        self.assertEqual(len(clean['general_steps']), 3)

        def listed_resolver(query):
            if 'zen.spamhaus.org' in query:
                return dict(rcode='NOERROR', addresses=('127.0.0.4',))
            if 'dnsel.torproject.org' in query:
                return dict(rcode='NOERROR', addresses=('127.0.0.2',))
            return dict(rcode='NXDOMAIN', addresses=())

        listed = page_blacklist.check_blacklist('8.8.4.4', resolver=listed_resolver, check_liveness=False)
        self.assertEqual(listed['verdict'], 'listed')
        self.assertEqual(listed['listed_zones'], ['zen.spamhaus.org'])
        self.assertTrue(listed['tor_exit'])

        def pbl_only_resolver(query):
            if 'zen.spamhaus.org' in query:
                return dict(rcode='NOERROR', addresses=('127.0.0.11',))
            return dict(rcode='NXDOMAIN', addresses=())

        pbl = page_blacklist.check_blacklist('1.1.1.1', resolver=pbl_only_resolver, check_liveness=False)
        self.assertEqual(pbl['verdict'], 'clean')
        self.assertEqual(pbl['policy_zones'], ['zen.spamhaus.org'])
        zen_row = next(r for r in pbl['zones'] if r['zone'] == 'zen.spamhaus.org')
        self.assertEqual((zen_row['status'], zen_row['code']), ('policy', 'pbl'))

    def test_blocked_spamhaus_resolver_and_dead_liveness_become_unknown(self):
        def blocked_resolver(query):
            if 'zen.spamhaus.org' in query:
                return dict(rcode='NOERROR', addresses=('127.255.255.254',))
            return dict(rcode='SERVFAIL', addresses=())

        res = page_blacklist.check_blacklist('1.0.0.1', resolver=blocked_resolver, check_liveness=False)
        self.assertEqual(res['verdict'], 'unknown')
        self.assertEqual(res['listed_zones'], [])

        # If test address 127.0.0.2 is NOT listed, zone is considered unavailable (never falsely clean).
        dead = page_blacklist.check_blacklist(
            '9.9.9.9',
            resolver=lambda q: dict(rcode='NXDOMAIN', addresses=()),
            check_liveness=True,
        )
        self.assertEqual(dead['verdict'], 'unknown')
        self.assertTrue(all(row['status'] == 'unknown' for row in dead['zones']))

    def test_ipv6_checks_dronebl_only(self):
        def res_fn(query):
            return dict(rcode='NXDOMAIN', addresses=())

        res = page_blacklist.check_blacklist('2001:4860:4860::8888', resolver=res_fn, check_liveness=False)
        self.assertTrue(res['ipv6_limited'])
        self.assertEqual(res['verdict'], 'clean')
        by_zone = {row['zone']: row['status'] for row in res['zones']}
        self.assertEqual(by_zone['dnsbl.dronebl.org'], 'clear')
        self.assertEqual(by_zone['bl.spamcop.net'], 'not_applicable')

    def test_api_and_cli_blacklist(self):
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)
        fake = dict(status='ok', verdict='clean', ip='8.8.8.8', ip_version=4, ipv6_limited=False,
                    asn=64500, network='ExampleNet', zones=[], listed_zones=[], policy_zones=[],
                    tor_exit=False, general_steps=list(page_blacklist.GENERAL_STEPS), checked_at=1000)
        with patch.object(page_blacklist, 'check_blacklist', return_value=fake) as mock_check:
            reply = fixture.client.post('/api/page-from-countries', json=dict(action='blacklist', ip='8.8.8.8'))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['verdict'], 'clean')
            mock_check.assert_called_once_with(ip='8.8.8.8')
            with redirect_stdout(io.StringIO()) as out:
                code = program.main(['page-from-countries', '--blacklist', '--ip', '8.8.8.8'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.getvalue())['ip'], '8.8.8.8')
        # Invalid IP returns HTTP 400.
        bad = fixture.client.post('/api/page-from-countries', json=dict(action='blacklist', ip='127.0.0.1'))
        self.assertEqual(bad.status_code, 400)


if __name__ == '__main__':
    unittest.main()
