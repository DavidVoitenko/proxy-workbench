"""Opt-in real inference in an isolated Linux guest or macOS sandbox."""
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from proxy_workbench.reports import local_ollama


MODEL = 'smollm2:135m-instruct-q4_0'
MANIFEST = 'dbc9f6c89cb0673427e7215f12b0e71f1bcc716b780ec71da36c8dc6d28ab591'
ENDPOINT = ('127.0.0.1', 11434)


MAC_LAB = sys.platform == 'darwin' and os.getenv('PWB_OLLAMA_MAC_LAB') == '1'
MAC_PROFILE = '''(version 1)
(allow default)
(deny network*)
(allow network-bind network-inbound (local tcp "localhost:*"))
(allow network-outbound (remote tcp "localhost:*"))
(deny file-write*)
(allow file-write* (subpath (param "LAB_HOME")) (literal "/dev/null") (literal "/dev/tty"))
'''


@unittest.skipUnless(MAC_LAB or (sys.platform == 'linux' and os.getenv('PWB_OLLAMA_LAB') == '1'),
                     'requires the isolated Ollama lab')
class OllamaIntegration(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.getuid(), 0)
        if not MAC_LAB:
            self.assertEqual([name for _, name in socket.if_nameindex()], ['lo'])
        with socket.socket() as probe:
            probe.bind(ENDPOINT)  # Refuse to use any pre-existing listener.
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        models = Path(os.environ['OLLAMA_MODELS']).resolve(strict=True)
        manifest = models / 'manifests/registry.ollama.ai/library/smollm2/135m-instruct-q4_0'
        raw = manifest.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), MANIFEST)
        data = json.loads(raw)
        for layer in [data['config'], *data['layers']]:
            digest = layer['digest'].removeprefix('sha256:')
            with (models / 'blobs' / ('sha256-' + digest)).open('rb') as blob:
                self.assertEqual(hashlib.file_digest(blob, 'sha256').hexdigest(), digest)
        self.env = dict(PATH=os.environ['PATH'], HOME=str(home), TMPDIR=str(home),
                        LANG='C.UTF-8', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
        self.sandbox = (['/usr/bin/sandbox-exec', '-D', f'LAB_HOME={home.resolve()}', '-p', MAC_PROFILE]
                        if MAC_LAB else [])
        self.log = home / 'server.log'
        with self.log.open('wb') as log:
            self.server = subprocess.Popen(
                [*self.sandbox, 'ollama', 'serve'], stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=home,
                env=dict(self.env, OLLAMA_MODELS=str(models), OLLAMA_NO_CLOUD='1',
                         OLLAMA_HOST='127.0.0.1:11434', OLLAMA_CONTEXT_LENGTH='1024',
                         OLLAMA_NUM_PARALLEL='1', OLLAMA_NOPRUNE='1'))
        self.addCleanup(self.stop)
        # On macOS Metal discovery can outlast the client timeout after bind.
        markers = [b'Listening on 127.0.0.1:11434']
        if MAC_LAB:
            markers.extend([b'Ollama cloud disabled: true', b'inference compute'])
        for _ in range(1200 if MAC_LAB else 200):
            self.assertIsNone(self.server.poll(), 'Ollama stopped during startup')
            data = self.log.read_bytes()
            if all(marker in data for marker in markers):
                break
            time.sleep(.05)
        else:
            self.fail('Private Ollama did not become ready')

    def stop(self):
        self.server.terminate()
        try:
            self.server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.server.kill()
            self.server.wait(timeout=5)

    def cli(self, lang, *args):
        self.assertIsNone(self.server.poll())
        proc = subprocess.run([*self.sandbox, sys.executable, '-m', 'proxy_workbench', 'explain-local',
                               '--backend', 'ollama', '--model', MODEL, '--lang', lang, '--json', *args],
                              env=self.env, capture_output=True, timeout=30)
        self.assertTrue(proc.stdout, proc.stderr.decode(errors='replace')[-1000:])
        result = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, result['reason'])
        self.assertEqual(result['backend'], 'ollama')
        self.assertEqual(result['lang'], lang)
        self.assertEqual(result['transport'], 'loopback')
        self.assertIs(result['network_used'], True)
        self.assertIs(result['external_network_used'], False)
        self.assertNotIn(MODEL.encode(), proc.stdout)
        return result

    def test_selects_localized_guidance(self):
        cold = self.cli('en', '--status')
        self.assertIs(cold['ok'], False)
        self.assertEqual(cold['reason'], 'ollama_not_running')
        self.assertNotIn(b'/api/generate', self.log.read_bytes())

        # Lab preparation only. A request without a prompt makes the model resident.
        with closing(http.client.HTTPConnection(*ENDPOINT, timeout=45)) as conn:
            conn.request('POST', '/api/generate', json.dumps(dict(model=MODEL, stream=False)),
                         {'Content-Type': 'application/json'})
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response)['done_reason'], 'load')

        ready = self.cli('en', '--status')
        self.assertIs(ready['ok'], True)
        self.assertEqual(ready['reason'], 'ollama_available')
        self.assertEqual(self.log.read_bytes().count(b'/api/generate'), 1)
        for count, lang in enumerate(('en', 'ru'), 2):
            with self.subTest(lang=lang):
                result = self.cli(lang, '--code', 'DNS_TIMEOUT')
                self.assertEqual(result['reason'], 'ollama_ok')
                self.assertIs(result['ok'], True)
                self.assertNotIn('fallback', result)
                self.assertEqual(result['code'], 'DNS_TIMEOUT')
                self.assertEqual(result['category'], 'dns')
                options = local_ollama.options('DNS_TIMEOUT', 'dns', lang)
                self.assertIn(result['explanation'], options.values())
                title = 'DNS не ответил вовремя' if lang == 'ru' else 'DNS did not answer in time'
                self.assertEqual(result['explanation']['probable_cause'], title)
                self.assertEqual(self.log.read_bytes().count(b'/api/generate'), count)
                print(json.dumps(result, ensure_ascii=False))
        for line in self.log.read_text().splitlines():
            if line.startswith('[GIN]') or 'Listening on 127.0.0.1:11434' in line:
                print(line)
