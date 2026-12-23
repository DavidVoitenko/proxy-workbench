"""Public CLI, synthetic source transport and a mock of the operator's own health URL."""
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.proxies.results import test_check_bundle as checks
from tests.proxies.sources import test_source_bundle as sources


class DeclaredRun(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'lists.json'
        self.check = self.home / 'profile.json'
        self.source.write_bytes(sources.document(sources.ROW, sources.ROW))
        self.check.write_bytes(checks._dump(checks._base_bundle()))

    def invoke(self, *args):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            try:
                status = __main__.main(list(args))
            except SystemExit as exc:
                status = exc.code
        return status, stream.getvalue()

    def test_explicit_plugins_use_the_existing_run_pipeline_without_converting_or_editing_settings(self):
        fetched, checked = [], []

        @asynccontextmanager
        async def respond(client, url, allow_private=False, headers=None):
            fetched.append(url)
            transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b'192.0.2.7:8080\n192.0.2.7:8080\n'))
            async with httpx.AsyncClient(transport=transport, trust_env=False) as mock:
                async with mock.stream('GET', url) as response:
                    yield response

        def evaluate(request):
            checked.append(str(request.url))
            return httpx.Response(200, json={'ok': True})

        data = self.home / 'data'
        with patch.object(proxytool, 'normalize', proxytool.normalize_custom), \
                patch.object(proxytool, '_source_stream', respond), checks._fake_http(evaluate):
            code, output = self.invoke('run', '--data', str(data),
                    '--source-bundle', str(self.source), '--check-bundle', str(self.check),
                    '--attempts', '1', '--workers', '1', '--prefilter', '0', '--rate', '0', '--check-as-collected')
        self.assertEqual(code, 0, output)
        self.assertEqual(fetched, [sources.ROW['url']])
        self.assertEqual(checked, ['https://api.service.invalid/api/health'])
        with closing(proxytool.open_db(data / 'proxies.sqlite3')) as conn:
            saved, = conn.execute('SELECT payload FROM results').fetchall()
            self.assertTrue(json.loads(saved[0])['is_working'])
        self.assertFalse((data / 'source-settings.json').exists())

    def test_unrelated_modes_and_conflicting_sources_fail_before_dispatch(self):
        for args in (('collect', '--no-sources', '--source-bundle', str(self.source)),
                     ('run', '--sources', 'list', '--source-bundle', str(self.source)),
                     ('scan', '--source-bundle', str(self.source)),
                     ('test', '--config', 'cfg', '--check-bundle', str(self.check)),
                     ('collect', '--check-bundle', str(self.check))):
            with self.subTest(mode=args[0]), patch.object(proxytool, 'collect_to_size') as dispatch:
                status, _ = self.invoke(*args, '--data', str(self.home / 'empty'))
                self.assertEqual(status, 2)
                dispatch.assert_not_called()

    def test_omitted_bundle_flags_do_not_change_preexisting_resume_keys(self):
        parser = proxytool.parser(defaults=False)
        previous = vars(parser.parse_args(['run']))
        self.assertNotIn('check_bundle', previous)
        self.assertNotIn('source_bundle', previous)
        selected = vars(parser.parse_args(['run', '--source-bundle', 's', '--check-bundle', 'c']))
        self.assertEqual(selected, dict(previous, source_bundle='s', check_bundle='c'))

    def test_public_preview_accepts_both_plugin_types_and_redacts_paths(self):
        for command, path in (('check-bundle', self.check), ('source-bundle', self.source)):
            status, text = self.invoke(command, 'preview', str(path))
            self.assertEqual(status, 0, text)
            self.assertIsInstance(json.loads(text), dict)
            self.assertNotIn(str(path), text)
            self.assertNotIn(sources.MARKER, text)
