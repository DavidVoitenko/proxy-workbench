"""Select prior judge observations through the 0.3.2 CLI and Python queue."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from tests.project import test_brokercli210 as commands
from tests.proxies.jobs import test_health218 as transfers
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate


class _Echo(BaseHTTPRequestHandler):
    """The three proxy fixtures answer only these two absolute requests. No forwarding."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        if self.path == self.server.echo:
            reply = self.server.reply
        elif self.path == self.server.service:
            reply = b'OK'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length', str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


class SavedJudge(unittest.TestCase):
    cli = commands.QueuePrefix.cli
    serve = transfers.LiveTransfers.serve

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(proxytool.Workbench(self.home)).conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        self.calls = []
        self.judge = 'http://127.0.0.1:{}/PRIVATE/echo?format=json'
        self.service = 'http://127.0.0.1:9150/PRIVATE/check'
        self.uris = []
        for reply in (b'{"origin":"192.0.2.23"}', b'{"origin":"192.0.2.24"}',
                      b'{"origin":"192.0.2.25","Via":"1.1 relay"}', b'no echo here'):
            server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Echo))
            server.calls = self.calls
            server.reply = reply
            server.service = self.service
            self.serve(server)
            if not self.uris and '{}' in self.judge:
                self.judge = self.judge.format(server.server_port)
                server.echo = '/PRIVATE/echo?format=json'
                continue
            server.echo = self.judge
            uri = f'http://127.0.0.1:{server.server_port}'
            self.uris.append(uri)
            add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
        self.conn.commit()
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(out):
            code = __main__.main(['scan', '--data', str(self.home), '--collection', self.group,
                                  '--url', self.service, '--judge-url', self.judge, '--attempts', '1',
                                  '--prefilter', '0', '--workers', '1', '--rate', '0'])
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual(len(self.calls), 7)
        self.addCleanup(self.assertEqual, self.calls, self.calls.copy())
        (profile,) , = self.conn.execute('SELECT DISTINCT profile_id FROM results')
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, profile, 1)
        self.options = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '1',
                        '--profile', profile, '--profile-revision', '1', '--confirm-owner']
        self.other = self.judge.replace('json', 'txt')

    def test_cli_and_legacy_launch(self):
        before = list(self.conn.iterdump())
        out, err = self.cli('--log', 'DEBUG', 'find', *self.options, '--judge', self.judge,
                            '-p', 'HTTP', '-s', '--legacy-output', '-f', 'JSON', '--show-stats')
        self.assertEqual({item['port'] for item in json.loads(out)}, {int(u.rsplit(':', 1)[1]) for u in self.uris[:2]})
        self.assertIn('selected 2', err)
        self.assertNotIn('192.0.2.', out + err)
        for other in (self.other, self.service, self.judge.replace('http:', 'https:'), self.judge + '/'):
            self.assertEqual(self.cli('--judge', other, 'find', *self.options), ('', ''))
        self.assertEqual(self.cli('--judge', self.other, self.judge, 'grab', *self.options, '-i', '-',
                                  data=self.uris[0] + '\n'), (self.uris[0] + '\n', ''))
        path = self.home / 'owner.py'
        path.write_text(f"""import asyncio
from proxybroker.api import Broker
async def run():
    q = asyncio.Queue()
    b = Broker(q, judges=[{self.judge!r}])
    await b.find(['HTTP'], [{self.uris[0]!r}])
    item = await q.get()
    if item is not None:
        print(item.uri)
        assert await q.get() is None
    assert q.empty()
asyncio.run(run())
""")
        self.assertEqual(self.cli('run', *self.options, path), (self.uris[0] + '\n', ''))
        self.assertEqual(self.cli('run', *self.options, '--judge', self.other, path), ('', ''))
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_evidence_cursor_and_native_queue(self):
        page = [*self.options, '--page-size', '1']
        first = json.loads(self.cli('--judge', self.judge, 'find', *page)[0])
        rest = [*page, '--cursor', first['next_cursor']]
        last = json.loads(self.cli('grab', *rest, '--judge', self.judge)[0])
        self.assertIsNone(last['next_cursor'])
        self.assertNotEqual(first['items'][0]['port'], last['items'][0]['port'])
        self.cli('find', *rest, error='invalid_cursor')
        self.cli('find', *rest, '--judge', self.judge, self.other, error='invalid_cursor')
        uri = self.uris[0]
        saved = json.loads(self.conn.execute('SELECT payload FROM results WHERE proxy=?', (uri,)).fetchone()[0])
        echo = saved['anonymity']
        options = dict(source=self.source, confirm_owner=True)

        async def run():
            judges = [self.judge]
            native = proxybroker.Broker(None, 8, 200, 3, judges, **options)
            judges.clear()
            with proxybroker.local_proxybroker(**options, judges=self.judge) as mod:
                legacy = mod.Broker()
                for producer in (native, legacy):
                    await producer.find(data=[uri])
                    item = producer.queue.get_nowait()
                    self.assertEqual(item.uri, uri)
                    self.assertIsNone(item._judge)
                    self.assertIsNone(producer.queue.get_nowait())
                for changed in (None, dict(echo, confirmed=False), dict(echo, signals=['real_ip']),
                                dict(echo, code='JUDGE_INVALID'), dict(echo, checked_at=time.time() + 200),
                                dict(echo, checked_at=saved['checked_at'] - 1), dict(echo, observation=None),
                                *(dict(echo, observation=dict(echo['observation'], **fields)) for fields in
                                  (dict(status=407), dict(baseline=False), dict(bytes=0), dict(bytes=True)))):
                    payload = dict(saved, anonymity=changed)
                    self.conn.execute('UPDATE results SET payload=? WHERE proxy=?', (json.dumps(payload), uri))
                    self.conn.commit()
                    for producer in (native, legacy):
                        await producer.grab(data=[uri])
                        self.assertIsNone(producer.queue.get_nowait())
                        self.assertTrue(producer.queue.empty())
        asyncio.run(run())
        self.cli('find', *rest, '--judge', self.judge, error='invalid_cursor')

    def test_bad_inputs_and_wrong_revision(self):
        path = self.home / 'never.json'
        for value in ('', 'PRIVATE', 'https://user:PRIVATE@host/', self.judge + '#PRIVATE',
                      self.judge + '&token=PRIVATE', self.judge + '\n'):
            self.cli('find', *self.options, '--judge', value, '-o', path, error='invalid_arguments')
        self.assertFalse(path.exists())
        self.cli('--judge', self.judge, 'find', *self.options[:-1], error='owner_confirmation_required')
        self.cli('find', *self.options, '--judge', self.judge, '--profile-revision', '2', error='scope_unavailable')
        self.cli('find', *self.options, '--judge', self.judge, '--collection-revision', '2',
                 error='collection_revision_changed')
        self.cli('find', '--file', path, '--judge', self.judge, error='unsupported_mode')
        self.cli('--judge', self.judge, 'serve', '--data', self.home, '--list-accounts', error='invalid_arguments')
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.anonymity.judge_url',?)", (self.other,))
        self.conn.commit()
        self.assertEqual(self.cli('find', *self.options, '--judge', self.other), ('', ''))
