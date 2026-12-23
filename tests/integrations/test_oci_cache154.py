"""One real OCI layer. Only an explicitly selected offline guest may call Docker."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from urllib.parse import urlsplit

from proxy_workbench.integrations import oci_cache as oci
from tests.support.offline_guard import offline_network


NAME = 'ci/build/base'


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def layout(folder):
    """Linux ARM64 scratch image with a single non-executable text file."""
    blobs = folder / 'blobs/sha256'
    blobs.mkdir(parents=True)

    def blob(media, data):
        if isinstance(data, dict):
            data = json.dumps(data, separators=(',', ':')).encode()
        digest = sha(data)
        (blobs / digest[7:]).write_bytes(data)
        return dict(mediaType=media, size=len(data), digest=digest)

    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.USTAR_FORMAT) as archive:
        content = b'Offline OCI pull fixture\n'
        item = tarfile.TarInfo('fixture.txt')
        item.size = len(content)
        archive.addfile(item, io.BytesIO(content))
    diff = sha(raw.getvalue())
    layer = blob(oci.LAYERS[1], gzip.compress(raw.getvalue(), mtime=0))
    config = blob(oci.CONFIG, dict(architecture='arm64', os='linux', config={},
                                   rootfs=dict(type='layers', diff_ids=[diff]),
                                   history=[dict(created_by='fixture')]))
    manifest = blob(oci.MANIFEST, dict(schemaVersion=2, mediaType=oci.MANIFEST,
                                       config=config, layers=[layer]))
    index = dict(schemaVersion=2, mediaType=oci.INDEX, manifests=[manifest])
    (folder / 'index.json').write_text(json.dumps(index), encoding='utf-8')
    (folder / 'oci-layout').write_bytes(b'{"imageLayoutVersion":"1.0.0"}')
    return manifest['digest'], config['digest'], diff


class DockerPullTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.layout = self.home / 'layout'
        self.cache = self.home / 'cache'
        self.digest, self.config, self.diff = layout(self.layout)

    def test_synthetic_image(self):
        with offline_network() as attempts:
            oci.add(self.cache, self.layout, NAME, self.digest)
            routes = oci.routes(self.cache, [NAME + '@' + self.digest])
            self.assertEqual(len(routes), 3)
            config = json.loads((self.cache / self.config[7:]).read_bytes())
            self.assertEqual(config['rootfs']['diff_ids'], [self.diff])
            manifest = json.loads((self.cache / self.digest[7:]).read_bytes())
            layer = self.cache / manifest['layers'][0]['digest'][7:]
            self.assertEqual(sha(gzip.decompress(layer.read_bytes())), self.diff)
        self.assertEqual(attempts, [])

    @unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_DISPOSABLE_OCI') == '1',
                         'only in a disposable offline Linux ARM64 VM with an empty Docker daemon')
    def test_docker_pull(self):
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        self.assertEqual(os.uname().machine, 'aarch64')
        env = dict(PATH=os.environ['PATH'], HOME=str(self.home), DOCKER_CONFIG=str(self.home),
                   DOCKER_HOST='unix:///var/run/docker.sock', PYTHONDONTWRITEBYTECODE='1')
        cli = [sys.executable, '-m', 'proxy_workbench', 'oci-cache']

        def run(*cmd, denied=False):
            result = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=30)
            output = result.stdout + result.stderr
            if denied:
                self.assertNotEqual(result.returncode, 0, output)
                self.assertRegex(output.lower(), 'manifest unknown|manifest_unknown|not found')
            else:
                self.assertEqual(result.returncode, 0, output)
            return result.stdout.strip()

        self.assertEqual(run('docker', 'image', 'ls', '-aq'), '')
        ref = NAME + '@' + self.digest
        for repo in (NAME, 'ci/hidden'):
            run(*cli, 'add', '--layout', self.layout, '--cache', self.cache,
                '--name', repo, '--digest', self.digest)
        self.assertEqual(json.loads(run(*cli, 'verify', '--cache', self.cache,
                                        '--allow', ref))['objects'], 3)
        with subprocess.Popen([*cli, 'serve', '--cache', self.cache, '--allow', ref,
                               '--tag', NAME + ':stable=' + self.digest],
                              env=env, stdout=subprocess.PIPE, text=True) as server:
            try:
                self.assertTrue(select.select([server.stdout], [], [], 10)[0], 'startup timeout')
                ready = json.loads(server.stdout.readline())
                url = urlsplit(ready['url'])
                self.assertEqual(url.hostname, '127.0.0.1')
                prefix = url.netloc + '/'
                for denied in ('ci/hidden@' + self.digest, NAME + ':latest', NAME + '@' + self.config):
                    run('docker', 'pull', prefix + denied, denied=True)
                    print('Manifest refused', denied, flush=True)
                self.assertEqual(run('docker', 'image', 'ls', '-aq'), '')
                for image in (prefix + ref, prefix + NAME + ':stable'):
                    print(run('docker', 'pull', image), flush=True)
                    template = '{{range .RepoDigests}}{{println .}}{{end}}'
                    refs = run('docker', 'image', 'inspect', '--format', template, image)
                    self.assertIn(prefix + ref, refs.splitlines())
                    info, = json.loads(run('docker', 'image', 'inspect', image))
                    self.assertEqual(info['Id'], self.config)
                    self.assertEqual(info['RootFS']['Layers'], [self.diff])
                    self.assertEqual((info['Os'], info['Architecture']), ('linux', 'arm64'))
                    print('Verified', refs, self.config, self.diff, flush=True)
            finally:
                server.terminate()
                server.wait(timeout=5)
        self.assertEqual(run('docker', 'ps', '-aq'), '')
        self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
