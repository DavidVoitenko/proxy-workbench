"""Regression and seeded fuzz tests for untrusted input parsers (`aud-parse`)."""
from __future__ import annotations

import base64
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import struct
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock
import zipfile
import zlib

from proxy_workbench.delivery import portable_wheels
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.sources import adapters, catalog, importer
from proxy_workbench.sites.regions import redirect_report as rr
from proxy_workbench.unblock.nodes import formats, links, model, options, profile, proxy_lines
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.vpn.devices import mobile_kit
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.workspace import yaml as wyaml


def _make_forged_zip(member_name: str, payload: bytes, forged_size: int) -> bytes:
    """Build a deflated ZIP with valid compressed payload and forged uncompressed size."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member_name, payload)
    raw = bytearray(buf.getvalue())
    cd = raw.rfind(b'PK\x01\x02')
    struct.pack_into('<I', raw, 22, forged_size)
    struct.pack_into('<I', raw, cd + 24, forged_size)
    return bytes(raw)


def _make_qr_chunk(ident: str, number: int, total: int, body: bytes) -> str:
    encoded = base64.urlsafe_b64encode(body).decode('ascii').rstrip('=')
    head = f'PWQ1/{ident}/{number}/{total}/'
    crc = f'{zlib.crc32((head + encoded).encode("ascii")):08x}'
    return f'{head}{crc}/{encoded}'


class AuditParseTests(unittest.TestCase):
    def test_geoip_validate_download_refuses_gzip_bomb_bounded(self):
        bomb = gzip.compress(b'A' * (10 * 1024 * 1024), compresslevel=9)
        self.assertLess(len(bomb), 64 * 1024)
        for validator in (geoip.validate_download, geoip.validate_asn_download):
            with self.subTest(validator=validator.__name__):
                tracemalloc.start()
                try:
                    with self.assertRaises(ValueError) as ctx:
                        validator(bomb)
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
                self.assertEqual(str(ctx.exception), 'GEOIP_INVALID')
                self.assertLess(peak, 2 * 1024 * 1024)

    def test_portable_wheels_refuses_forged_file_size_zip_bomb(self):
        raw_zip = _make_forged_zip('a-1.0.dist-info/RECORD', b'a' * (10 * 1024 * 1024), 10)
        tracemalloc.start()
        try:
            with self.assertRaises((portable_wheels.WheelError, zipfile.BadZipFile)):
                portable_wheels._wheel_metadata(raw_zip)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 2 * 1024 * 1024)

    def test_mobile_kit_apk_refuses_forged_file_size_zip_bomb(self):
        payload = b'\x03\x00\x08\x00' + struct.pack('<I', 10 * 1024 * 1024) + b'\x00' * (10 * 1024 * 1024 - 8)
        raw_apk = _make_forged_zip('AndroidManifest.xml', payload, 100)
        digest = hashlib.sha256(raw_apk).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.apk'
            path.write_bytes(raw_apk)
            tracemalloc.start()
            try:
                with self.assertRaises(VpnError) as ctx:
                    mobile_kit._apk(path, digest)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
        self.assertEqual(ctx.exception.code, 'invalid_apk')
        self.assertLess(peak, 2 * 1024 * 1024)

    def test_links_reject_cr_and_crlf_injection_in_sni_path_method_and_credentials(self):
        cases = (
            'vless://11111111-1111-1111-1111-111111111111@1.2.3.4:443?security=tls&sni=evil.com%0dX-Bad&type=ws&path=/ws',
            'vless://11111111-1111-1111-1111-111111111111@1.2.3.4:443?security=tls&sni=ok.example&type=ws&path=/ws%0dX-Hdr:1',
            'vless://11111111-1111-1111-1111-111111111111@1.2.3.4:443?security=tls&sni=a%20b',
            'vless://11111111-1111-1111-1111-111111111111@1.2.3.4:443?security=none&type=tcp&headerType=http&method=GET%20/evil%20HTTP/1.1',
            'http://user%0d%0aX:pass@1.2.3.4:8080',
        )
        for uri in cases:
            with self.subTest(uri=uri):
                with self.assertRaises(model.UnblockError):
                    links.parse_link(uri)

    def test_node_build_rejects_cr_lf_and_c1_controls(self):
        build_cases = (
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p', 'sni': 'a\r\nb'},
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\r'},
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\n'},
        )
        for opts in build_cases:
            with self.subTest(opts=opts):
                with self.assertRaises(model.UnblockError) as ctx:
                    model.Node.build(opts)
                self.assertEqual(ctx.exception.code, 'invalid_field')

        make_cases = (
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\r'},
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\n'},
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\x7f'},
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p\u2028'},
        )
        for opts in make_cases:
            with self.subTest(make_opts=opts):
                with self.assertRaises(model.UnblockError) as ctx:
                    options.make(opts)
                self.assertEqual(ctx.exception.code, 'invalid_field')

    def test_profile_avoids_guest_site_and_case_reserved_name_collisions(self):
        n1 = model.Node.build({'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p'}, 'Guest-0-0')
        n2 = model.Node.build({'type': 'trojan', 'server': '5.6.7.8', 'port': 443, 'password': 'p'}, 'direct')
        cfg = profile.build([n1, n2], profile.Options(guests=(f'aaaaaaaa>!{n2.key}',)), mixed_port=7890)
        names = [item['name'] for item in cfg['proxies']]
        self.assertEqual(len(names), len(set(names)))

        target = model.Node.build({'type': 'trojan', 'server': '5.6.7.8', 'port': 443, 'password': 'p'}, 'n2')
        collider = model.Node.build(
            {'type': 'trojan', 'server': '1.2.3.4', 'port': 443, 'password': 'p'},
            'Site-' + target.key[:16],
        )
        cfg2 = profile.build(
            [collider, target],
            profile.Options(two_paths=True, site_paths=(f'example.com>{target.key[:16]}',)),
            mixed_port=7890,
        )
        group_names = [group['name'] for group in cfg2['proxy-groups']]
        self.assertTrue(any(name.startswith('Site-' + target.key[:16]) for name in group_names))
        self.assertEqual(len(group_names), len(set(group_names)))

    def test_catalog_url_rejects_nat64_alternate_ipv4_metadata_and_local_domains(self):
        bad_urls = (
            'https://[64:ff9b::127.0.0.1]/a',
            'https://[64:ff9b::169.254.169.254]/a',
            'https://127.1/a',
            'https://0x7f000001/a',
            'https://2852039166/latest/meta-data/',
            'https://metadata.goog/a',
            'https://foo.home.arpa/a',
            'https://foo.localdomain/a',
        )
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(catalog.CatalogError):
                    catalog._url(url, 'u')

    def test_formats_clash_rejects_non_list_proxies_quickly(self):
        with self.assertRaises(model.UnblockError) as ctx:
            formats.parse('proxies: "' + 'a' * 500_000 + '"\n')
        self.assertEqual(ctx.exception.code, 'nothing_recognized')
        self.assertEqual(ctx.exception.detail, 'invalid_yaml')

    def test_formats_yaml_rejects_non_dict_merge_parent(self):
        self.assertIsNone(
            formats._yaml(
                'proxies:\n  - <<: [[["type", "trojan"], ["server", "1.2.3.4"], ["port", 443], ["password", "p"]]]\n'
            )
        )
        self.assertIsNone(formats._yaml('proxies:\n  - <<: [["ab"]]\n'))

    def test_formats_read_json_bounds_empty_list_flood(self):
        with self.assertRaises(model.UnblockError) as ctx:
            formats.parse('[' + '[],' * 60_000 + '[]]')
        self.assertEqual(ctx.exception.code, 'nothing_recognized')
        self.assertEqual(ctx.exception.detail, 'too_many_nodes')

    def test_workspace_yaml_rejects_escaped_surrogate_bom_and_huge_int(self):
        for payload in (b'a: "\\ud800"\n', b'a: "\\ufeff"\n', b'a: ' + b'9' * 5000 + b'\n'):
            with self.subTest(payload=payload[:32]):
                with self.assertRaises(wyaml.WorkspaceYamlError):
                    wyaml.loads_yaml(payload)

    def test_handoff_qr_chunks_reject_oversized_chunk_and_invalid_prefix(self):
        big_chunk = _make_qr_chunk('0123456789abcdef', 1, 2, b'x' * (64 * 1024))
        with self.assertRaises(model.UnblockError) as ctx:
            handoff.collect_chunks([big_chunk])
        self.assertEqual(ctx.exception.code, 'chunk_damaged')

        payload = b'{"pwbpool":2,"nodes":[]}'
        ident = hashlib.sha256(payload).hexdigest()[:16]
        bad_prefix_chunk = _make_qr_chunk(ident, 1, 1, b'x' + payload)
        with self.assertRaises(model.UnblockError) as ctx2:
            handoff.join_chunks([bad_prefix_chunk])
        self.assertEqual(ctx2.exception.code, 'chunk_damaged')

    def test_importer_handles_huge_csv_field_deep_json_and_nul_text(self):
        with self.assertRaises(importer.ImportEncodingError):
            importer.ImportSource.from_text('1.2.3.4:8080\x00')

        with self.assertRaises(importer.ImportFormatError):
            importer._parse_csv('host,port\n"' + 'a' * 200_000 + '",8080\n', None, importer.DEFAULT_POLICY)

        deep = '[' * 2000 + ']' * 2000
        with self.assertRaises(importer.ImportFormatError):
            importer._parse_json(deep, None, importer.DEFAULT_POLICY)

        src = importer.ImportSource.from_text(deep)
        importer.detect_format(src)

    def test_redirect_report_read_har_rejects_duplicate_json_keys(self):
        content = (
            '{"log":{"version":"1.2","entries":[],"entries":'
            '[{"request":{"url":"https://example.test/"},"response":{"status":200}}]}}'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dup.har'
            path.write_text(content, encoding='utf-8')
            with self.assertRaises(rr.InputError):
                rr.read_har(path, 1024 * 1024, 'dup')

    def test_seeded_random_inputs_parsers_never_crash_or_hang(self):
        rng = random.Random(20261226)
        schemes = ('vless', 'vmess', 'trojan', 'ss', 'ssr', 'hysteria2', 'tuic', 'wireguard', 'http', 'socks5', 'vpn')
        tokens = (
            ':', '@', '#', '?', '&', '=', '%0d', '%0a', '%00', '\\ud800', '\\ufeff', '\r', '\n', '\x00', '\x7f',
            '\u2028', '[', ']', '{', '}', '<<:', '&a', '*a', 'proxies:', 'outbounds:', '[Interface]', '[Peer]',
            '127.0.0.1', '64:ff9b::127.0.0.1', '0x7f000001', 'PWQ1/', '<table><tr><td>', '</td></tr></table>',
            '"a":1,"a":2', 'a: 1\na: 2\n', 'host,port\n', 'ip,port,protocol\n',
        )
        samples: list[str] = []
        for i in range(48):
            parts = [rng.choice(schemes) + '://'] if i % 4 == 0 else []
            count = rng.randint(4, 24)
            for _ in range(count):
                if rng.random() < 0.65:
                    parts.append(rng.choice(tokens))
                else:
                    parts.append(''.join(rng.choices('abcXYZ01239._-:/+=', k=rng.randint(1, 12))))
            samples.append(''.join(parts))

        # Add a few structured hostile shapes.
        samples.extend([
            '[' * 40 + ']' * 40,
            '{' * 40 + '}' * 40,
            'proxies:\n  - <<: "ab"\n',
            'proxies: "' + 'z' * 4096 + '"\n',
            _make_qr_chunk('0123456789abcdef', 1, 1, b'z' + b'!' * 32),
            '{"log":{"version":"1.2","entries":[{"request":{"url":"https://a.test"},"response":{"status":302}}]}}',
            'a: ' + '9' * 4500 + '\n',
        ])

        started = time.monotonic()
        for sample in samples:
            raw = sample.encode('utf-8', 'replace')
            try:
                links.parse_links(sample)
            except model.UnblockError:
                pass
            try:
                formats.parse(sample)
            except model.UnblockError:
                pass
            proxy_lines.split_plain(sample)
            try:
                wyaml.loads_yaml(raw)
            except wyaml.WorkspaceYamlError:
                pass
            try:
                handoff.join_chunks([sample])
            except model.UnblockError:
                pass
            try:
                geoip.validate_download(raw)
            except ValueError:
                pass
            try:
                src = importer.ImportSource.from_text(sample)
                importer._parse(src, None, None, importer.DEFAULT_POLICY)
            except importer.ImportProblem:
                pass
            for kind in ('line', 'json-records', 'fields', 'html-table'):
                try:
                    adapters.parse_page(raw, {'kind': kind})
                except adapters.AdapterError:
                    pass
            try:
                portable_wheels._wheel_metadata(raw)
            except (portable_wheels.WheelError, zipfile.BadZipFile, zlib.error, ValueError, struct.error):
                pass
            try:
                doc = json.loads(sample)
            except (ValueError, RecursionError):
                doc = None
            if doc is not None:
                try:
                    rr.parse_entries(doc, {'a.test'}, 'fuzz')
                except rr.InputError:
                    pass
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 5.0, f'fuzz took {elapsed:.2f}s')


class AuditParseAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_download_geoip_rejects_private_initial_url(self):
        bad_urls = (
            'https://169.254.169.254/{month}.csv.gz',
            'https://[64:ff9b::127.0.0.1]/{month}.csv.gz',
            'https://metadata.google.internal/{month}.csv.gz',
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'geoip' / geoip.DB_NAME
            for url in bad_urls:
                with self.subTest(url=url):
                    with mock.patch.object(engine.httpx, 'AsyncClient') as client_cls:
                        with self.assertRaises(ValueError) as ctx:
                            await engine.download_geoip(target, timeout=5, url=url)
                    self.assertEqual(str(ctx.exception), 'GEOIP_UNSAFE_REDIRECT')
                    client_cls.return_value.__aenter__.return_value.stream.assert_not_called()


if __name__ == '__main__':
    unittest.main()
