"""Only synthetic local layouts. Exercise actual HTTP requests on IPv4 loopback."""
from contextlib import contextmanager, redirect_stdout
import hashlib
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.support.offline_guard import offline_network


def encode(obj):
    return json.dumps(obj, separators=(',', ':')).encode()


def sha(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


class LayoutFixture(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='private runner '))).resolve()
        self.layout = self.base / 'input'
        self.cache = self.base / 'cache'
        self.blobs = self.layout / 'blobs/sha256'
        self.blobs.mkdir(parents=True)
        (self.layout / 'oci-layout').write_bytes(encode(dict(imageLayoutVersion='1.0.0')))
        self.layer = self.blob(b'synthetic shared layer', oci.LAYERS[0])
        self.config = self.blob(encode(dict(architecture='arm64', os='linux')), oci.CONFIG)
        self.other = self.blob(b'not in graph', oci.LAYERS[0])
        self.one = self.image(self.config, self.layer)
        self.two = self.image(self.blob(encode(dict(architecture='amd64', os='linux')), oci.CONFIG),
                              self.layer, self.other)
        self.index(self.one, self.two)

    def blob(self, content, media):
        digest = sha(content)
        (self.blobs / digest[7:]).write_bytes(content)
        return dict(mediaType=media, size=len(content), digest=digest)

    def image(self, config, *layers):
        return self.blob(encode(dict(schemaVersion=2, mediaType=oci.MANIFEST,
                                     config=config, layers=layers)), oci.MANIFEST)

    def index(self, *children):
        raw = encode(dict(schemaVersion=2, mediaType=oci.INDEX, manifests=children))
        (self.layout / 'index.json').write_bytes(raw)
        return sha(raw)

    def cli(self, *args, ok=True, cache=None):
        out = io.StringIO()
        with redirect_stdout(out):
            status = __main__.main(['oci-cache', *map(str, args), '--cache', str(cache or self.cache)])
        self.assertNotIn(str(self.base), out.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(status, 0 if ok else 1, result)
        self.assertIs(result['ok'], ok)
        return result

    def add(self, desc, name='ci/team/base', ok=True):
        return self.cli('add', '--layout', self.layout, '--name', name, '--digest', desc['digest'], ok=ok)


class CacheTests(LayoutFixture):
    @contextmanager
    def serving(self, *allow):
        with oci.server(self.cache, list(allow)) as server:
            self.assertEqual(server.server_address[0], '127.0.0.1')
            thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02})
            thread.start()
            try:
                def request(path, method='GET', **headers):
                    client = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
                    try:
                        client.request(method, path, headers=headers)
                        response = client.getresponse()
                        return response.status, response.headers, response.read()
                    finally:
                        client.close()
                yield request
            finally:
                server.shutdown()
                thread.join(5)
                self.assertFalse(thread.is_alive())

    def test_explicit_graph_endpoints_deduplication_and_no_fallback(self):
        first = self.add(self.one)
        self.assertEqual(first['objects'], 3)
        self.assertEqual(first['added_bytes'], first['bytes'])
        self.assertEqual(self.add(self.one)['added_bytes'], 0)
        self.assertEqual(self.add(self.two, 'ci/other')['reused_bytes'], self.layer['size'])
        allow = 'ci/team/base@' + self.one['digest']
        self.assertEqual(self.cli('verify', '--allow', allow)['objects'], 3)
        self.assertFalse(self.cli('verify', '--allow', 'ci/other@' + self.one['digest'], ok=False)['ok'])
        second = 'ci/other@' + self.two['digest']
        with self.serving(allow, second) as request:
            self.assertEqual(request('/v2/ci/other/blobs/' + self.other['digest'])[0], 200)
            self.assertEqual(request('/v2/ci/team/base/blobs/' + self.other['digest'])[0], 404)
        shutil.rmtree(self.layout)
        base = '/v2/ci/team/base/'
        with self.serving(allow) as request:
            self.assertEqual(request('/v2/')[0], 200)
            for desc, endpoint in ((self.one, 'manifests'), (self.config, 'blobs'), (self.layer, 'blobs')):
                path = base + endpoint + '/' + desc['digest']
                for method in ('GET', 'HEAD'):
                    status, headers, body = request(path, method)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers['Docker-Content-Digest'], desc['digest'])
                    self.assertEqual(int(headers['Content-Length']), desc['size'])
                    if endpoint == 'manifests':
                        self.assertEqual(headers['Content-Type'], oci.MANIFEST)
                    if method == 'GET':
                        self.assertEqual(sha(body), desc['digest'])
                    else:
                        self.assertEqual(body, b'')
            for path in (base + 'manifests/latest', base + 'blobs/' + self.other['digest'],
                         base + 'manifests/' + self.layer['digest'], base + 'blobs/' + self.one['digest'],
                         '/v2/ci/other/manifests/' + self.two['digest'], base + 'tags/list'):
                self.assertEqual(request(path)[0], 404)
            for method in ('PUT', 'POST', 'PATCH', 'DELETE'):
                self.assertEqual(request(base + 'blobs/' + self.layer['digest'], method)[0], 405)
            for headers in ({'Host':'example.invalid'}, {'Origin':'https://example.invalid'}, {'Cookie':'test'}):
                self.assertEqual(request('/v2/', **headers)[0], 403)

    def test_top_and_nested_index(self):
        inner = self.blob(encode(dict(schemaVersion=2, manifests=[self.one, self.two])), oci.INDEX)
        digest = self.index(inner)
        self.assertEqual(self.add(dict(digest=digest))['objects'], 8)
        with self.serving('ci/team/base@' + digest) as request:
            for index in (digest, inner['digest']):
                status, headers, body = request('/v2/ci/team/base/manifests/' + index)
                self.assertEqual((status, headers['Content-Type'], sha(body)), (200, oci.INDEX, index))
            self.assertEqual(request('/v2/ci/team/base/manifests/' + self.two['digest'])[0], 200)

    def test_refuses_partial_or_changed_graph_and_external_descriptors(self):
        for changed in (dict(self.layer, size=self.layer['size'] + 1),
                        dict(self.layer, urls=['https://example.invalid/layer']),
                        dict(self.layer, data='ignored'), dict(self.layer, size=True)):
            bad = self.image(self.config, changed)
            self.index(bad)
            self.add(bad, ok=False)
        self.index(self.one)
        self.add(self.two, ok=False)
        path = self.blobs / self.layer['digest'][7:]
        path.write_bytes(b'X' * self.layer['size'])
        self.assertEqual(self.add(self.one, ok=False)['code'], 'digest_mismatch')
        path.unlink()
        self.add(self.one, ok=False)
        self.assertFalse(list(self.cache.iterdir()))

    def test_changed_cache_is_not_served(self):
        self.add(self.one)
        allow = 'ci/team/base@' + self.one['digest']
        with self.serving(allow) as request:
            path = self.cache / self.layer['digest'][7:]
            path.write_bytes(b'X' * self.layer['size'])
            status, _, body = request('/v2/ci/team/base/blobs/' + self.layer['digest'])
            self.assertEqual(status, 500)
            self.assertNotIn(b'XXXX', body)
        self.cli('verify', '--allow', allow, ok=False)
        self.add(self.one, ok=False)

    def test_rejects_bad_names_and_sensitive_config(self):
        for name in ('../outside', 'CI/Base', 'ci/a:tag', 'bad//name', 'registry:5000/app'):
            self.add(self.one, name, ok=False)
        cfg = self.blob(encode({'config':{'Env':['TOKEN=synthetic-fixture']}}), oci.CONFIG)
        bad = self.image(cfg, self.layer)
        self.index(bad)
        self.assertEqual(self.add(bad, ok=False)['code'], 'sensitive_metadata')
        self.assertFalse(list(self.cache.iterdir()))

    @unittest.skipUnless(os.name == 'posix', 'needs local links')
    def test_link_does_not_import(self):
        file = self.blobs / self.layer['digest'][7:]
        moved = file.rename(self.base / 'other')
        file.symlink_to(moved)
        self.add(self.one, ok=False)
        self.assertFalse(list(self.cache.iterdir()))
