"""Desktop country routing, checked against the actual exported client rules."""
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import personal as vpn_personal
from tests.vpn import test_vpn_preview as preview


ROUTES = [dict(domain='shop.invalid', country='DE'), dict(domain='news.invalid', country='NL')]
HOSTS = ('first-exit.invalid', 'second-exit.invalid', 'unselected-exit.invalid')
EXPECTED = {'shop.invalid': HOSTS[0], 'news.invalid': HOSTS[1]}


class CountryExportFlow(unittest.TestCase):
    # DesktopPreview installs offline_network and opens a real ServerFixture
    # with the preview enabled and no system credential backend.
    start = preview.DesktopPreview.start

    def setUp(self):
        preview.DesktopPreview.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.client = self.start()
        lines = [f'http://fixture-login-{i}:fixture-password-{i}@{host}:8080' for i, host in enumerate(HOSTS)]
        plan = self.client.post('/api/personal/preview', json=dict(text='\n'.join(lines)))
        self.assertEqual(plan.status_code, 200)
        saved = self.client.post('/api/personal/import', json=dict(ticket=plan.json()['ticket'],
                                 storage='session', note='private-note'))
        self.assertEqual(saved.status_code, 200)
        rows = {item['proxy']: item for item in saved.json()['items']}
        self.entries = [{k: rows[f'http://{host}:8080'][k] for k in ('id', 'revision', 'storage')} for host in HOSTS]
        self.selection = self.entries[:2]
        self.now = time.time()

    def record(self, index, country, *, evidence='confirmed', age=2):
        entry = self.entries[index]
        stamp = self.now - age
        proof = (evidence, country, country if evidence == 'confirmed' else None) if evidence else None
        with self.desk.lock:
            conn = self.desk._db['session']
            self.assertTrue(personal_history.record(
                conn, entry['id'], entry['revision'], 'https://echo.invalid/check', 'passed', 10, stamp,
                country=country, family=4, country_evidence=proof))
            conn.execute("UPDATE personal SET checked_at=?, status='passed', country=?, latency_ms=10 WHERE id=?",
                         (stamp, country, entry['id']))

    def export(self, kind, *, denied=False, **changes):
        request = dict(action='country-export', selection=self.selection, confirm=True, format=kind,
                       include_credentials=False, confirm_credentials=False, country_routes=ROUTES)
        request.update(changes)
        reply = self.client.post(preview.URL, json=request)
        self.assertEqual(reply.status_code, 400 if denied else 200)
        self.assertIn('no-store', reply.headers['cache-control'])
        for marker in ('private-note', 'echo.invalid', HOSTS[2], 'fixture-password-2', 'fixture-login-2',
                       'sec_', 'pwg_', str(self.home), *(item['id'] for item in self.entries)):
            self.assertNotIn(marker, reply.text)
        if denied or not request['include_credentials']:
            for marker in ('fixture-login-', 'fixture-password-'):
                self.assertNotIn(marker, reply.text)
        if denied:
            for marker in (*HOSTS, *EXPECTED, 'content', 'filename'):
                self.assertNotIn(marker, reply.text)
            return
        answer = reply.json()
        self.assertEqual(set(answer), {'filename', 'content'})
        self.assertTrue(answer['filename'].endswith('.yaml' if kind == 'clash' else '.json'))
        self.assert_routes(kind, json.loads(answer['content']), request['include_credentials'])

    def assert_routes(self, kind, doc, credentials):
        # Resolve emitted tags independently of selection order. A shared
        # fallback, direct route or multi-member selector would change the exit.
        if kind == 'clash':
            members = doc['proxies']
            aliases = doc.get('proxy-groups', [])
            key, children = 'name', 'proxies'
            rules = doc['rules']
            self.assertEqual((rules[0], rules[-1]), ('NETWORK,UDP,REJECT', 'MATCH,REJECT'))
            routes = []
            for rule in rules[1:-1]:
                match, domain, name = rule.split(',')
                self.assertEqual(match, 'DOMAIN')
                routes.append((domain, name))
        else:
            members = [row for row in doc['outbounds'] if 'server' in row]
            aliases = [row for row in doc['outbounds'] if 'server' not in row]
            key, children = 'tag', 'outbounds'
            self.assertNotIn('final', doc['route'])
            rules = doc['route']['rules']
            self.assertEqual(rules[0], dict(network='udp', action='reject'))
            self.assertEqual(rules[-1], dict(action='reject'))
            routes = []
            for rule in rules[1:-1]:
                self.assertEqual(set(rule), {'action', 'domain', 'outbound'})
                self.assertEqual(rule['action'], 'route')
                domain, = rule['domain']
                routes.append((domain, rule['outbound']))
        self.assertCountEqual([row['server'] for row in members], HOSTS[:2])
        by_name = {row[key]: row['server'] for row in members}
        self.assertEqual(len(by_name), 2)
        for group in aliases:
            self.assertEqual(group['type'], 'select' if kind == 'clash' else 'selector')
            member, = group[children]
            self.assertNotIn(group[key], by_name)
            by_name[group[key]] = by_name[member]
        self.assertCountEqual([(host, by_name[tag]) for host, tag in routes], list(EXPECTED.items()))
        for row in members:
            if credentials:
                i = HOSTS.index(row['server'])
                self.assertEqual((row['username'], row['password']), (f'fixture-login-{i}', f'fixture-password-{i}'))
            else:
                self.assertTrue({'username', 'password'}.isdisjoint(row))

    def test_exact_routes_survive_selection_order_and_consent_is_per_export(self):
        self.record(0, 'DE')
        self.record(1, 'NL')
        for kind in ('clash', 'sing-box'):
            with self.subTest(kind=kind):
                self.export(kind, selection=self.selection[::-1])
                self.export(kind, include_credentials=True, confirm_credentials=True)
                self.export(kind, denied=True, include_credentials=True)
                self.export(kind, denied=True, confirm=False, include_credentials=True, confirm_credentials=True)
                self.export(kind)
        status = self.client.post(preview.URL, json=dict(action='status'))
        self.assertEqual(status.status_code, 200)
        for marker in (*HOSTS, *EXPECTED, 'fixture-login-', 'fixture-password-', 'private-note', 'echo.invalid'):
            self.assertNotIn(marker, status.text)
        self.assertFalse(status.json()['devices']['listening'])

    def test_missing_duplicate_or_ambiguous_routes_never_export_a_partial_profile(self):
        self.record(0, 'DE')
        self.record(1, 'NL')
        self.record(2, 'DE')
        self.export('clash', denied=True, selection=self.selection[:1])
        self.export('sing-box', denied=True, selection=self.entries)
        for extra in (dict(domain='shop.invalid', country='NL'), dict(domain='SHOP.invalid.', country='DE'),
                      dict(domain='missing.invalid', country='FR')):
            self.export('clash', denied=True, country_routes=[*ROUTES, extra])
        for kind in ('links', 'base64'):
            self.export(kind, denied=True)

    def test_new_country_cannot_silently_substitute_an_unselected_exit(self):
        self.record(0, 'DE')
        self.record(1, 'NL')
        self.record(2, 'NL')
        self.export('sing-box')
        self.record(1, 'FR', age=1)
        for kind in ('clash', 'sing-box'):
            self.export(kind, denied=True, include_credentials=True, confirm_credentials=True)

    def test_unconfirmed_or_stale_country_blocks_the_entire_selection(self):
        self.record(0, 'DE')
        self.record(1, 'NL', age=vpn_personal.MAX_AGE + 1)
        self.export('clash', denied=True)
        self.record(1, 'NL', evidence=None, age=2)
        self.export('sing-box', denied=True)
        self.record(1, 'NL', evidence='single', age=1)
        self.export('clash', denied=True)
