"""Compatibility of direct GeoIP updates with the on-disk databases."""
import gzip
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.checks.geography import geo, geoip


class Download(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.live = geoip.default_path(self.home)
        self.live.parent.mkdir()
        self.live.write_bytes(b'previous')
        self.row = b'192.0.2.0,192.0.2.255,NL\n'
        self.body = gzip.compress(self.row)
        transport = httpx.MockTransport(lambda request: httpx.Response(200, stream=httpx.ByteStream(self.body)))
        self.enterContext(patch.object(engine.httpx, 'AsyncClient', return_value=httpx.AsyncClient(transport=transport)))

    async def test_truncated_download_after_valid_prefix_keeps_previous_database(self):
        self.body = gzip.compress(self.row * 100)[:-5]
        with self.assertRaisesRegex(ValueError, 'GEOIP_INVALID'):
            await engine.download_geoip(self.live)
        self.assertEqual(self.live.read_bytes(), b'previous')

    def test_limit_and_gzip_end_apply_past_preview_for_both_databases(self):
        for validate, row in ((geoip.validate_download, self.row),
                              (geoip.validate_asn_download, b'192.0.2.0,192.0.2.255,123,example\n')):
            for body in (gzip.compress(row) + b'junk', gzip.compress(row * 51 + b'x' * 4097),
                         gzip.compress(row * 51 + b'\xff\n')):
                with self.subTest(validator=validate.__name__, size=len(body)), self.assertRaises(ValueError):
                    validate(body)

    async def test_updates_never_write_through_a_leftover_temporary_link(self):
        victim = self.home / 'other'
        victim.write_bytes(b'unchanged')
        for path in (self.live, geo.meta_path(self.live)):
            os.link(victim, path.with_name(path.name + '.tmp'))
        await engine.download_geoip(self.live)
        self.assertEqual(victim.read_bytes(), b'unchanged')
        geo.install_database(self.live, self.body, geo.COUNTRY_DATABASE, '2026-09', geoip.validate_download)
        self.assertEqual(victim.read_bytes(), b'unchanged')
        self.assertEqual(geoip.CountryDB.from_file(self.live).lookup('192.0.2.1'), 'NL')
