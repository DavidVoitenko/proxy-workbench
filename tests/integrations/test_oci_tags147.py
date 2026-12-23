"""Local tag bindings over the real OCI listener, with synthetic image bytes."""
from contextlib import contextmanager, redirect_stdout
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.support.offline_guard import offline_network
from tests.integrations.test_oci_cache140 import encode, sha


@contextmanager
def listening(server, serve=oci.BoundedLocalHTTPServer.serve_forever):
    """Run the real listener even when the CLI test intercepts its foreground loop."""
    thread = threading.Thread(target=serve, args=(server, .02), daemon=True)
    thread.start()
    try:
        def request(path, method='GET', **headers):
            client = HTTPConnection('127.0.0.1', server.server_port, timeout=5)
            try:
                client.request(method, '/v2/' + path, headers=headers)
                response = client.getresponse()
                return response.status, response.headers, response.read()
            finally:
                client.close()
        yield request
    finally:
        server.shutdown()
        thread.join(5)


class TagTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cache, self.layout = base / 'cache', base / 'layout'
        blobs = self.layout / 'blobs/sha256'
        blobs.mkdir(parents=True)
        (self.layout / 'oci-layout').write_bytes(encode(dict(imageLayoutVersion='1.0.0')))
        self.data = {}

        def blob(raw, media):
            digest = sha(raw)
            self.data[digest] = raw
            (blobs / digest[7:]).write_bytes(raw)
            return dict(mediaType=media, digest=digest, size=len(raw))

        config = blob(b'{}', oci.CONFIG)
        image = blob(encode(dict(schemaVersion=2, mediaType=oci.MANIFEST,
                                 config=config, layers=[])), oci.MANIFEST)
        index = encode(dict(schemaVersion=2, mediaType=oci.INDEX, manifests=[image]))
        (self.layout / 'index.json').write_bytes(index)
        self.index = sha(index)
        self.data[self.index] = index
        self.image, self.config = image['digest'], config['digest']
        self.ref = 'ci/base@' + self.image
        self.rule = 'ci/base:Build_1.2-rc=' + self.image

    def test_cli_scopes_tags_and_preserves_manifest_and_index_headers(self):
        oci.add(self.cache, self.layout, 'ci/base', self.image)
        oci.add(self.cache, self.layout, 'ci/tools', self.index)
        longest = '_' + 'x' * 127
        args = ['oci-cache', 'serve', '--cache', str(self.cache),
                '--allow', self.ref, '--allow', 'ci/tools@' + self.index,
                '--tag', self.rule, '--tag', 'ci/tools:Build_1.2-rc=' + self.index,
                '--tag', f'ci/base:{longest}={self.image}']

        def visit(server):
            with listening(server) as request:
                for path, digest, media in (
                    ('ci/base/manifests/Build_1.2-rc', self.image, oci.MANIFEST),
                    ('ci/base/manifests/' + longest, self.image, oci.MANIFEST),
                    ('ci/base/manifests/' + self.image, self.image, oci.MANIFEST),
                    ('ci/tools/manifests/Build_1.2-rc', self.index, oci.INDEX),
                ):
                    for method in ('GET', 'HEAD'):
                        status, headers, body = request(path, method)
                        self.assertEqual(status, 200)
                        self.assertEqual(headers['Docker-Content-Digest'], digest)
                        self.assertEqual(headers['Content-Type'], media)
                        self.assertEqual(int(headers['Content-Length']), len(self.data[digest]))
                        self.assertEqual(body, b'' if method == 'HEAD' else self.data[digest])
                (self.cache / self.image[7:]).write_bytes(b'X' * len(self.data[self.image]))
                for method in ('GET', 'HEAD'):
                    self.assertEqual(request('ci/base/manifests/Build_1.2-rc', method)[0], 500)

        out = io.StringIO()
        with patch.object(oci.BoundedLocalHTTPServer, 'serve_forever', visit), redirect_stdout(out):
            self.assertEqual(__main__.main(args), 0)
        self.assertEqual(json.loads(out.getvalue())['bound_tags'], 3)

    def test_only_unique_aliases_for_exact_approved_roots(self):
        oci.add(self.cache, self.layout, 'ci/base', self.index)
        oci.add(self.cache, self.layout, 'ci/tools', self.image)
        allow = ['ci/base@' + self.index, 'ci/tools@' + self.image]
        binding = 'ci/base:stable=' + self.index
        rulesets = [[binding, binding], [self.rule], ['ci/base:stable=' + self.config],
                    ['ci/base:stable=ci/tools@' + self.image], ['ci/base:stable=latest'],
                    ['ci/base:stable=' + self.index.upper()], ['ci/base=' + self.index]]
        for tag in ('', '.test', '-test', 'a:1', 'a/b', 'a%20', 'a?', 'ß', 'x' * 129):
            rulesets.append([f'ci/base:{tag}={self.index}'])
        for rules in rulesets:
            with self.subTest(rules=rules), self.assertRaises(oci.VpnError):
                self.enterContext(oci.server(self.cache, allow, tags=rules))
        oci.add(self.cache, self.layout, 'ci/base', self.image)
        with self.assertRaises(oci.VpnError):
            self.enterContext(oci.server(self.cache, allow + [self.ref],
                                         tags=[binding, 'ci/base:stable=' + self.image]))

    def test_cli_rejects_unapproved_binding_before_creating_cache_or_listener(self):
        out = io.StringIO()
        with patch.object(oci, 'BoundedLocalHTTPServer') as listener, redirect_stdout(out):
            status = __main__.main(['oci-cache', 'serve', '--cache', str(self.cache),
                                    '--allow', self.ref, '--tag', 'ci/other:stable=' + self.image,
                                    '--gateway-port', '8080', '--upstream',
                                    self.ref + '=https://registry.example.org'])
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(out.getvalue()), dict(ok=False, code='invalid_tag_binding'))
        listener.assert_not_called()
        self.assertFalse(self.cache.exists())

    def test_only_an_explicit_pinned_miss_can_fill_the_cache(self):
        calls = []
        data = self.data

        async def download(job, path, digest, size=None, media=None):
            calls.append((job.prefix, digest))
            path.write_bytes(data[digest])
            path.chmod(0o600)
            return dict(digest=digest, size=len(data[digest]), mediaType=media or oci.MANIFEST)

        with patch.object(oci._Pull, 'download', download), oci.server(
            self.cache, [self.ref], tags=[self.rule], gateway_port=8080,
            upstream=[self.ref + '=https://registry.example.org'],
        ) as server, listening(server) as request:
            path = 'ci/base/manifests/Build_1.2-rc'
            for unknown in ('ci/base/manifests/latest', path.lower(), path + '?x', path + '/',
                            path.replace('Build', '%42uild'), 'ci/tools/manifests/Build_1.2-rc',
                            'ci/base/blobs/Build_1.2-rc', 'ci/base/tags/list'):
                self.assertEqual(request(unknown)[0], 404)
            self.assertEqual(request(path, Referer='http://localhost/')[0], 403)
            self.assertEqual(request(path, 'PUT')[0], 405)
            self.assertEqual(calls, [])
            status, headers, body = request(path, 'HEAD')
            self.assertEqual((status, headers['Docker-Content-Digest'], body), (200, self.image, b''))
            self.assertEqual(request(path)[2], data[self.image])
            self.assertEqual(request('ci/base/manifests/' + self.image)[2], data[self.image])
            self.assertEqual(calls, [('https://registry.example.org/v2/ci/base/', key)
                                     for key in (self.image, self.config)])
        with oci.server(self.cache, [self.ref]) as server, listening(server) as request:
            self.assertEqual(request(path)[0], 404)
            self.assertEqual(request('ci/base/manifests/' + self.image)[0], 200)
