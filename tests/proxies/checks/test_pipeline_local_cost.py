"""The streaming feeder already knows the boundaries of ordinary text lines."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_pipeline_support as support


class LocalLineTests(unittest.IsolatedAsyncioTestCase):
    async def test_split_lines_skip_document_parsing_and_resume_without_rechecks(self):
        first, last = pl.synthetic_endpoints(2)
        data = (f'\r\n # comment\n\u2003{first} # tail\r\n{first}\n'.encode()
                + b'bad\xff\n' + last.encode())

        async def fetch():
            for offset in range(0, len(data), 3):
                yield data[offset:offset + 3]

        tokens = []

        def normalize(token):
            tokens.append(token)
            return pl.fixture_normalize(token)

        basic, calls = pl.fixture_runner()
        engine = pl.Pipeline(support.config(
            [pl.SourceSpec('local', fetch)], pl.Runners(basic=basic),
            normalize=normalize, budgets=pl.Budgets(max_inflight=1)))
        with patch.object(engine, '_parse', wraps=engine._parse) as parse_document:
            initial = await engine.run()
            self.assertEqual((initial.counters.rejected, initial.counters.duplicates), (1, 1))
            resumed = await engine.run()
            parse_document.assert_not_called()
        self.assertEqual(tokens, list(pl.parse_lines(data)) * 2)
        self.assertEqual(calls, [first, last])
        self.assertEqual((resumed.state, resumed.counters.resume_skips), ('complete', 3))
