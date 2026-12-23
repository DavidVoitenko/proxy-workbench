"""One private purchase from batch import to a timed support report, entirely synthetic."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own import exit_country, desk as personal, check as personal_check
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.providers import purchase_acceptance, purchase_denylist, purchase_history
from tests.support.offline_guard import offline_network


class PurchaseFlow(unittest.TestCase):
    def test_import_check_adjudicate_and_export_without_disclosing_the_access(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        primary = geoip.default_path(home)
        primary.parent.mkdir()
        primary.write_bytes(gzip.compress(b'11.22.33.0,11.22.33.255,DE\n'))
        def local(name, content):
            path = home / name
            path.write_text(content, encoding='utf-8')
            return str(path)
        types = 'network,asn,as_name,network_type,as_type\n12.34.56.0/24,64496,Private-Org,hosting,hosting\n'
        self.enterContext(patch.dict(os.environ, {
            exit_country.ENV_NAME: local('countries.csv', '11.22.33.1,11.22.33.1,DE\n11.22.33.2,11.22.33.2,NL\n'),
            network_facts.ENV_NAME: local('types.csv', types),
            purchase_history.CROSSCHECK_ENV: local('types-2.csv', types.replace('/24', '/25')),
            purchase_denylist.ENV_NAME: local('local.txt', '12.34.56.2\n'),
        }))
        self.addCleanup(network_facts._cached.cache_clear)
        desk = self.enterContext(closing(personal.PersonalDesk(home, system_vault_factory=lambda: None)))
        public = self.enterContext(closing(proxytool.open_db(home / 'public.sqlite3')))
        db.add_member(public, db.PUBLIC_COLLECTION_ID, db.upsert_endpoint(public, 'http://12.34.56.1:8080'))
        since = time.time() - 5
        raw = '\n'.join(f'http://Private-Login:Private-Secret@12.34.56.{n}:8080' for n in (1, 2, 3))
        ticket = desk.handle('preview', {'text': raw})['ticket']
        expires = (datetime.now(timezone.utc) + timedelta(days=2)).date().isoformat()
        batch = desk.handle('import', dict(ticket=ticket, storage='session', provider='Private-Supplier',
                                           expires=expires))
        ids = [row['id'] for row in batch['items']]
        self.assertEqual(len(ids), 3)
        seen = []

        def simulated(endpoint, address, auth, settings):
            def reply(request):
                seen.append(address)
                if address.endswith('.3'):
                    return httpx.Response(407, content=b'Private-Denied')
                return httpx.Response(200, json={'ip': '11.22.33.' + address[-1]})
            return httpx.AsyncClient(transport=httpx.MockTransport(reply))

        with patch.object(personal_check, 'resolve_address', side_effect=lambda endpoint, *, dual=False: endpoint.host), \
                patch.object(personal_check, 'private_client', simulated):
            desk.handle('check', dict(ids=ids, target='https://owner.invalid/ip', exit_lookup=True))
            desk.worker.join(5)
            self.assertFalse(desk.running)
        self.assertCountEqual(seen, ['12.34.56.1', '12.34.56.2', '12.34.56.3'])
        until = time.time()
        query = dict(provider='Private-Supplier', purchased_from=since, purchased_until=until,
                     checks_from=since, checks_until=until, refund_until=until+3600, renewal_days=7,
                     country='DE', network_type='hosting', public_overlap=True, blacklist_overlap=True,
                     acceptance_summary=True, include_timeline=True, traffic_limit_mb=1)
        report = desk.handle('purchase-history', query, public_conn=public)
        self.assertEqual(report['renewal']['due'], 3)
        self.assertEqual(report['renewal']['fault_confirmed'], 0)
        self.assertTrue(3590 < report['refund']['remaining_seconds'] <= 3600)
        self.assertGreater(report['traffic']['total_bytes'], 0)
        self.assertEqual(report['network']['crosscheck']['agreed'], 3)
        self.assertEqual(report['blacklist_overlap']['matched'], 1)
        self.assertEqual(report['public_overlap']['matched'], 1)
        self.assertCountEqual([row['timeline'][0]['status'] for row in report['items']],
                              ['passed', 'passed', 'auth_failed'])
        self.assertEqual({row['country_evidence']['status'] for row in report['items'] if row['country_evidence']},
                         {'confirmed', 'conflict'})
        serialized = json.dumps(report, allow_nan=False)
        for marker in ('Private-', 'owner.invalid', '12.34.56.', '11.22.33.', str(home), *ids):
            self.assertNotIn(marker, serialized)
        verified = purchase_acceptance.evaluate(json.loads(serialized))
        self.assertIn('disputed', [row['checks']['country']['status'] for row in verified['items']])
