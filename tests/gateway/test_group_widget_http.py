"""Integration tests for opt-in /widgets.json and /widgets/<pseudonym>.json endpoints."""
from contextlib import closing, redirect_stderr
import http.client, io, json, shutil, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.gateway import server as gateway, group_metrics as gm, group_metrics_http as gm_http, group_ports
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import scope
from tests.gateway.test_group_badges import assorted, names
from tests.gateway.test_group_metrics import DAY, IDS, NOW, SECRETS, config, group
from tests.gateway.rotation.test_pool_alerts import rows
FORBIDDEN = (*SECRETS, 'aaaaaaaaaaaaaaa', 'Germany', '@', 'Python', 'team proxies', '8901',
             'limit_bytes', 'used_bytes', 'remaining_bytes', '1000000', '250000', 'Traceback', 'ValueError')
PRIVATE_HDRS = (('Cache-Control', 'no-store, max-age=0'), ('Pragma', 'no-cache'), ('X-Content-Type-Options', 'nosniff'),
                ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'"),
                ('Cross-Origin-Resource-Policy', 'same-origin'), ('Connection', 'close'))


class GroupWidgetHttpTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home, self.root = (Path(self.enterContext(tempfile.TemporaryDirectory())) for _ in range(2))
        self.working, self.name, self.clock = self.root / 'working.json', names(), SimpleNamespace(wall=float(NOW), mono=100.0)
        self.save(assorted())

    def save(self, doc): (self.home / group_ports.CONFIG).write_text(json.dumps(doc), encoding='utf-8')

    def save_working(self, groups, raw=None):
        doc = dict(schema=1, groups={k: dict(working=c, checked_at=t) for k, (c, t) in groups.items()})
        self.working.write_text(raw if raw is not None else json.dumps(doc), encoding='utf-8')

    def publish(self):
        items = [dict(r, checked_at=int(self.clock.wall) - 300 + i * 20, valid_until=int(self.clock.wall) + 1800)
                 for i, r in enumerate(rows(*([3600] * 5)))]
        art = exportsvc.write_snapshot(self.home / 'exports', items, scope=scope(), now=int(self.clock.wall) - 60,
                                       options=exportsvc.ExportOptions(readonly=False, set_ttl_seconds=9000))
        exportsvc.publish(art, self.home / 'exports', confirm=True)

    def start_server(self, **kwargs):
        srv = gm_http.GroupMetricsServer(self.home, clock=lambda: self.clock.wall, monotonic=lambda: self.clock.mono, **kwargs)
        self.addCleanup(srv.close)
        return srv.start(poll_interval=0.02)

    def req(self, port, path, *, method='GET', host=None, headers=()):
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=5.0)) as conn:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host is not False:
                conn.putheader('Host', f'127.0.0.1:{port}' if host is None else host)
            for k, v in headers:
                conn.putheader(k, v)
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, dict(resp.getheaders()), resp.read()

    def jget(self, port, path):
        st, hdrs, body = self.req(port, path)
        self.assertEqual(st, 200, path)
        self.assertEqual((hdrs['Content-Type'], int(hdrs['Content-Length'])), ('application/json; charset=utf-8', len(body)))
        self.assert_private(hdrs)
        self.assert_clean(body)
        return json.loads(body), len(body)

    def head_ok(self, port, path, size):
        st, hdrs, body = self.req(port, path, method='HEAD')
        self.assertEqual((st, body, int(hdrs['Content-Length'])), (200, b'', size))
        self.assert_private(hdrs)

    def assert_private(self, hdrs):
        for k, v in PRIVATE_HDRS:
            self.assertEqual(hdrs[k], v)
        self.assertFalse([k for k in hdrs if k.lower().startswith('access-control')] or 'Location' in hdrs or 'Set-Cookie' in hdrs)

    def assert_clean(self, raw):
        text = raw.decode('utf-8', 'replace') if isinstance(raw, bytes) else raw
        self.assertFalse(any(m in text for m in (*FORBIDDEN, str(self.home), str(self.root))))

    def assert_row(self, row, state, working, assigned, age):
        self.assertEqual((set(row), row['state']), ({'state', 'working', 'assigned', 'age_seconds'}, state))
        for key, exp in (('working', working), ('assigned', assigned), ('age_seconds', age)):
            self.assertIsNone(row[key], key) if exp is None else self.assertEqual((type(row[key]), row[key]), (int, exp))

    def test_get_head_schema_zero_vs_null_and_no_leaks(self):
        self.save_working({self.name['settled']: (2, NOW - 600), self.name['unlimited']: (0, NOW), self.name['rolled']: (1, NOW - 3601)})
        stderr_buf = io.StringIO()
        with redirect_stderr(stderr_buf):
            srv = self.start_server(working_path=self.working, label='team proxies')
            self.assertEqual(srv._server.socket.getsockname()[0], '127.0.0.1')
            doc, size = self.jget(srv.port, '/widgets.json')
            self.assertEqual((set(doc), type(doc['schema']), doc['schema'], set(doc['groups'])),
                             ({'schema', 'groups'}, int, 1, set(self.name.values())))
            for key, args in (('settled', ('working', 2, 3, 600)), ('unlimited', ('down', 0, 2, 0)),
                              ('held', ('reserved', None, None, None)), ('rolled', ('metered', None, None, None)),
                              ('spent', ('exhausted', None, 1, None))):
                self.assert_row(doc['groups'][self.name[key]], *args)
            self.head_ok(srv.port, '/widgets.json', size)
            for pseudo, row in doc['groups'].items():
                got, rsize = self.jget(srv.port, f'/widgets/{pseudo}.json')
                self.assertEqual(got, row)
                self.head_ok(srv.port, f'/widgets/{pseudo}.json', rsize)
            self.assertEqual((self.req(srv.port, '/group-dashboard.json')[0], self.req(srv.port, f"/shields/{self.name['settled']}.json")[0]), (200, 200))
        self.assertEqual(stderr_buf.getvalue(), '')
        srv.close()
        # An empty selection is not a valid group. Unknown membership
        # and a measured zero are different states.
        self.save(config(group('settled', 8901, tag='', pool_id='', selection=[])))
        damaged = self.start_server()
        url = f"/widgets/{self.name['settled']}.json"
        self.assertEqual(self.req(damaged.port, url)[0], 503)
        self.save(config(group('settled', 8901, tag='', pool_id='', selection=None, limit_bytes=1000)))
        self.assert_row(self.jget(self.start_server().port, url)[0], 'metered', None, None, None)

    def test_publication_expiry_and_damage(self):
        key = b'k' * 32
        self.save(config(group('settled', 8901, protocol='all', country='DE', max_latency=0, tag='',
                               pool_id='', selection=None, limit_bytes=1_000_000, period='day', used_bytes=250_000, period_start=DAY)))
        self.publish()
        srv = self.start_server(key=key, working_from_publication=True, max_age=600, cache_seconds=1.5)
        keyed = gm.pseudonym(IDS['settled'], key)
        row, _ = self.jget(srv.port, f'/widgets/{keyed}.json')
        self.assertTrue(type(row['age_seconds']) is int and row['age_seconds'] >= 0)
        self.assert_row(row, 'working', 5, None, row['age_seconds'])
        self.assertEqual(self.req(srv.port, f"/widgets/{self.name['settled']}.json")[0], 404)
        self.clock.wall, self.clock.mono = self.clock.wall + 700, self.clock.mono + 0.1
        self.assert_row(self.jget(srv.port, '/widgets.json')[0]['groups'][keyed], 'metered', None, None, None)
        self.publish()
        self.assertEqual(self.jget(srv.port, f'/widgets/{keyed}.json')[0]['working'], 5)
        (self.home / 'exports' / 'current.json').write_text('{broken', encoding='utf-8')
        self.assert_row(self.jget(srv.port, f'/widgets/{keyed}.json')[0], 'metered', None, None, None)

    def test_cache_stale_replacement_and_503_fail_closed(self):
        self.save_working({self.name['settled']: (2, int(self.clock.wall))})
        with patch.object(gm, 'read_snapshot', wraps=gm.read_snapshot) as read_snap:
            srv = self.start_server(working_path=self.working, max_age=60, cache_seconds=1.5)
            self.jget(srv.port, '/widgets.json')
            self.clock.mono += 0.5
            self.assertEqual(self.jget(srv.port, f"/widgets/{self.name['settled']}.json")[0]['working'], 2)
            self.assertEqual(read_snap.call_count, 1)
            self.clock.mono += 1.5
            self.jget(srv.port, '/widgets.json')
            self.assertEqual(read_snap.call_count, 2)
        self.clock.wall, self.clock.mono = self.clock.wall + 61, self.clock.mono + 0.1
        self.assert_row(self.jget(srv.port, f"/widgets/{self.name['settled']}.json")[0], 'metered', None, 3, None)
        self.save_working({}, raw='{bad')
        self.assert_row(self.jget(srv.port, f"/widgets/{self.name['settled']}.json")[0], 'metered', None, 3, None)
        self.save(config(*[item for item in assorted()['groups'] if item['id'] != IDS['spent']]))
        self.assertEqual(len(self.jget(srv.port, '/widgets.json')[0]['groups']), 4)
        self.assertEqual(self.req(srv.port, f"/widgets/{self.name['spent']}.json")[0], 404)
        (self.home / group_ports.CONFIG).write_text('{corrupt', encoding='utf-8')
        for path in ('/widgets.json', f"/widgets/{self.name['settled']}.json"):
            st, hdrs, body = self.req(srv.port, path)
            self.assertEqual(st, 503, path); self.assert_private(hdrs); self.assert_clean(body)
        self.save(assorted()); self.jget(srv.port, '/widgets.json'); shutil.rmtree(self.home)
        for path in ('/widgets.json', f"/widgets/{self.name['settled']}.json"): self.assertEqual(self.req(srv.port, path)[0], 503, path)

    def test_guards_host_origin_methods_and_paths(self):
        srv = self.start_server()
        p, w = srv.port, f"/widgets/{self.name['settled']}.json"
        def chk(path, expected, **kw):
            st, hdrs, body = self.req(p, path, **kw)
            self.assertEqual((st, body), (expected, b''), (path, kw))
            self.assert_private(hdrs)
            return hdrs
        for host in (f'localhost:{p}', '127.0.0.1', 'evil.invalid', '', False): chk('/widgets.json', 403, host=host)
        for hdr in ([('Host', f'127.0.0.1:{p}')], [('Origin', 'http://evil.invalid')], [('Origin', f'http://127.0.0.1:{p}')],
                    [('Origin', 'null')], [('Sec-Fetch-Site', 'cross-site')]): chk(w, 403, headers=hdr)
        for m in ('POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'):
            for path in ('/widgets.json', w): self.assertEqual(chk(path, 405, method=m, headers=[('Origin', 'http://127.0.0.1')])['Allow'], 'GET, HEAD')
        for bad in ('/widgets.json?x=1', '/widgets.json#frag', f'{w}?x=1', '//widgets.json', '/widgets/../widgets.json',
                    f"/widgets/./{self.name['settled']}.json", f"/widgets/%67{self.name['settled'][1:]}.json",
                    '/widgets\\g' + '0' * 16 + '.json', f'http://127.0.0.1:{p}/widgets.json'): chk(bad, 400)
        for missing in ('/widgets', '/widgets/', f"/widgets/{'g' + 'f' * 16}.json", f"/widgets/{self.name['settled'].upper()}.json", f'{w}/'): chk(missing, 404)


if __name__ == '__main__':
    unittest.main()
