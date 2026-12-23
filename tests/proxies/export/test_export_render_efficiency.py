"""Batch rendering must keep format bytes, redaction and the exact admission."""
import csv
import hashlib
import io
import json
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as es


NOW = 1_800_000_000
SCOPE = es.ExportScope(core.Scope('fixture', 'profile', 1))


class ExportRenderTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = home.name

    def write(self, rows, *, options=None, **kwargs):
        client = es.ResolvedClientTarget(es.singbox_target('1.10.0'), source='options')
        return es.write_snapshot(self.home, rows, scope=SCOPE, client=client, now=NOW,
                                 options=options or es.ExportOptions(readonly=False), **kwargs)

    def test_published_revision_keeps_its_own_admission_after_sort_and_projection(self):
        good = dict(endpoint_id='same', proxy='http://192.0.2.1:8080', collection_id='fixture',
                    profile_id='profile', profile_revision=1, network_id='default', access_id='public',
                    access_revision=1, checked_at=NOW - 20, valid_until=NOW + 200, min_target_reliability=1)
        other = dict(good, endpoint_id='second', proxy='http://192.0.2.2:8080')
        for checked, until in [(NOW - 190, NOW + 5), (NOW - 20, NOW + 200)]:
            for first in (True, False):
                rejected = dict(good, access_revision=2, checked_at=checked, valid_until=until)
                ordered = [good, rejected] if first else [rejected, good]
                selection = core.select([*ordered, other], SCOPE.identity, core.Access('public', 1),
                                        core.Policy(), NOW, published_at=NOW)
                self.assertEqual(selection.counts, {'E_CONFLICT_ACCESS_REVISION': 1})
                # The engine strips the public identity from the chosen rows.
                page = [{k: v for k, v in row.items() if k not in ('access_id', 'access_revision')}
                        for row in reversed(selection.admitted)]
                artifact = self.write(page, selection=selection)
                exported = json.loads((artifact.directory / 'ranked.json').read_bytes())
                self.assertEqual([r['endpoint_id'] for r in exported], ['second', 'same'])
                actual = exported[1]
                self.assertTrue(actual['admitted'])
                self.assertEqual((actual['admission_reason'], actual['checked_at'], actual['valid_until'],
                                  actual['age_seconds']), ('OK', NOW - 20, NOW + 200, 20))
                self.assertEqual(actual['detail'], {})
                self.assertNotIn('access_id', actual)
                self.assertEqual(artifact.status.as_dict()['admission_counts'], selection.counts)

    def test_shared_preparation_matches_standalone_renderers_and_manifest(self):
        rows = [dict(proxy=f'http://192.0.2.1:{10000 + i}', country='DE', tags=['first', 'second'],
                     provider='α,β', history={'checks': 4, 'passes': 3}, token='PRIVATE-fixture',
                     samples=[dict(attempt=1, target=0, ok=True, status=200)]) for i in range(320)]
        rows.extend([dict(proxy='https://service.invalid:443'), dict(proxy='socks5h://[2001:db8::1]:1080'),
                     dict(rows[0]), dict(proxy='socks4://192.0.2.2:8080', access_id='ref', access_revision=3)])
        options = es.ExportOptions(readonly=False, client_target='1.10.0', credentials='reference',
                                   limits={'txt': 10, 'clash': 7, 'singbox': 6, 'pac': 8})
        with self.assertRaises(es.ExportError):
            self.write(rows, options=options)
        grant = es.SecretGrant(allowed=True, scope_digest=SCOPE.digest())
        with patch.object(es, 'redact_row', wraps=es.redact_row) as redact, \
                patch.object(es, '_endpoint', wraps=es._endpoint) as parse:
            artifact = self.write(rows, options=options, grant=grant)
        self.assertEqual(redact.call_count, len(rows))
        self.assertLessEqual(parse.call_count, 2 * len(rows))
        self.assertEqual(rows[0]['token'], 'PRIVATE-fixture')
        expected = es.attach_admission(rows, None)
        expected[-1].update(access_ref='access:ref@3', credentials_state='reference', direct_auth_uri=None)
        files = {'proxies.txt': es.render_txt(expected), 'hostport.txt': es.render_hostport(expected),
                 'ranked.json': es.render_json(expected), 'ranked.csv': es.render_csv(expected),
                 'proxychains.txt': es.render_proxychains(expected), 'proxy.pac': es.render_pac(expected, options),
                 'clash.yaml': es.render_clash(expected, options), **es.render_protocol_files(expected),
                 'singbox.json': es.render_singbox(expected, options=options),
                 'snapshot.txt': es.render_snapshot_txt(expected, status=artifact.status.as_dict())}
        self.assertEqual(artifact.files, (*files, 'status.json'))
        self.assertEqual(tuple(artifact.manifest), tuple(files))
        for name, value in files.items():
            raw = (artifact.directory / name).read_bytes()
            self.assertEqual(raw, value.encode('utf-8'), name)
            self.assertNotIn(b'PRIVATE-fixture', raw)
            self.assertEqual(artifact.manifest[name], dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))

    def test_custom_csv_columns_keep_order_duplicates_and_whitelist(self):
        row = dict(proxy='http://192.0.2.1:8080', provider='α,β', score=None, token='PRIVATE',
                   samples=[{'status': 200}], speed={'bytes': 42}, extra='not a column')
        fields = ['provider', 'proxy', 'token', 'score', 'samples', 'speed_bytes', 'extra', 'proxy']
        text = es.render_csv([row], fields)
        self.assertEqual(list(csv.reader(io.StringIO(text))),
                         [fields, ['α,β', row['proxy'], '', '', '', '', '', row['proxy']]])
        self.assertEqual(text.count('\r\n'), 2)
