"""Offline synthetic tests for corporate PAC review and fail-closed route selection."""
from __future__ import annotations

import builtins
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request

from proxy_workbench.network.corporate import pac
from proxy_workbench.proxies.export import formats
from proxy_workbench.gateway import recovery as gateway_recovery
from tests.support.offline_guard import offline_network


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _LoopbackProxyHandler(BaseHTTPRequestHandler):
    hits: list[tuple[str, str]] = []

    def do_GET(self):
        self.__class__.hits.append((self.command, self.path))
        payload = json.dumps({'proxied': True}).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


class CorporatePACTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def _write_pac(self, name: str, content: str | bytes) -> tuple[Path, str]:
        path = self.home / name
        raw = content if isinstance(content, bytes) else content.encode('utf-8')
        path.write_bytes(raw)
        return path, sha256_bytes(raw)

    def _run_cli(self, *argv: str, forbidden_markers: tuple[str, ...] = ()) -> tuple[int, dict]:
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = pac.main(list(argv))
        self.assertEqual(err.getvalue(), '')
        output = out.getvalue()
        defaults = (
            str(self.home),
            'secret-path',
            'secret-token',
            'FindProxyForURL',
            'private-target.invalid',
            'corp-secret-user',
        )
        for marker in defaults + forbidden_markers:
            self.assertNotIn(marker, output)
        return status, json.loads(output)

    def test_real_corporate_pac_dialect_and_redacted_preview_vs_confirmed_reveal(self):
        pac_text = (
            '// Corporate gateway policy\n'
            'const CORP_HTTP = "PROXY proxy-eu.private-corp.invalid:8080";\n'
            'var CORP_HTTPS = "HTTPS [2001:db8::10]:8443";\n'
            'function FindProxyForURL(url, host) {\n'
            '  /* Local intranet stays direct */\n'
            '  var DIRECT_RULE = "DIRECT";\n'
            '  if (isPlainHostName(host) || localHostOrDomainIs(host, "intranet.private-corp.invalid")) {\n'
            '    return DIRECT_RULE;\n'
            '  } else if (dnsDomainIs(host, ".private-corp.invalid") && !shExpMatch(url, "https://*/admin/*")) {\n'
            '    return CORP_HTTPS;\n'
            '  } else if (shExpMatch(url, "https://partner.example/api/*") && (host === "partner.example" || false)) {\n'
            '    return CORP_HTTP;\n'
            '  }\n'
            '  return "PROXY 127.0.0.1:8888";\n'
            '}\n'
        )
        pac_path, pac_sha = self._write_pac('corp.pac', pac_text)

        # 1. Preview without approved proxy: target and proxy are both redacted.
        status, report = self._run_cli(
            '--pac', str(pac_path),
            '--url', 'https://partner.example/api/v1/secret-path?token=secret-token',
            '--reveal-proxy',
            forbidden_markers=('proxy-eu.private-corp.invalid', 'partner.example', '8080'),
        )
        self.assertEqual(status, 0)
        self.assertEqual(report['ok'], True)
        self.assertEqual(report['decision'], 'proxy')
        self.assertEqual(report['code'], 'preview_proxy')
        self.assertIs(report['applied'], False)
        self.assertIs(report['target_redacted'], True)
        self.assertIs(report['fallback_disabled'], True)
        self.assertIs(report['proxy_approved'], False)
        self.assertIs(report['proxy_redacted'], True)
        self.assertNotIn('proxy', report)
        self.assertEqual(report['pac_sha256'], pac_sha)
        self.assertEqual(report['rule_line'], 12)
        self.assertEqual(report['condition_lines'], [7, 9, 11])
        self.assertEqual(report['upstream_scheme'], 'http')

        # 2. Confirmed with SHA-256 and approved proxy, default hides proxy address.
        status, report_hidden = self._run_cli(
            '--pac', str(pac_path),
            '--url', 'https://app.private-corp.invalid/secret-path',
            '--confirm-sha256', pac_sha.upper(),
            '--approved-proxy', 'https://[2001:db8:0:0::10]:8443',
            forbidden_markers=('2001:db8', 'app.private-corp.invalid', '8443'),
        )
        self.assertEqual(status, 0)
        self.assertEqual(report_hidden['code'], 'approved_proxy')
        self.assertIs(report_hidden['applied'], True)
        self.assertIs(report_hidden['proxy_approved'], True)
        self.assertIs(report_hidden['proxy_redacted'], True)
        self.assertNotIn('proxy', report_hidden)
        self.assertEqual(report_hidden['rule_line'], 10)
        self.assertEqual(report_hidden['upstream_scheme'], 'https')

        # 3. Confirmed with --reveal-proxy reveals ONLY verified corporate proxy, never target URL.
        status, report_revealed = self._run_cli(
            '--pac', str(pac_path),
            '--url', 'https://app.private-corp.invalid/secret-path',
            '--confirm-sha256', pac_sha,
            '--approved-proxy', 'https://[2001:db8::10]:8443',
            '--reveal-proxy',
            forbidden_markers=('app.private-corp.invalid',),
        )
        self.assertEqual(status, 0)
        self.assertIs(report_revealed['proxy_redacted'], False)
        self.assertEqual(report_revealed['proxy'], 'https://[2001:db8::10]:8443')

        # 4. Explicit DIRECT branch.
        status, direct_report = self._run_cli(
            '--pac', str(pac_path),
            '--url', 'http://intranet/secret-path',
            '--confirm-sha256', pac_sha,
            forbidden_markers=('intranet',),
        )
        self.assertEqual(status, 0)
        self.assertEqual(direct_report['decision'], 'direct')
        self.assertEqual(direct_report['code'], 'approved_direct')
        self.assertIs(direct_report['applied'], True)
        self.assertEqual(direct_report['rule_line'], 8)
        self.assertEqual(direct_report['condition_lines'], [7])

    def test_compatibility_with_generated_workbench_pacs(self):
        exported_pac = formats.pac(['http://127.0.0.1:8080'])
        path1, sha1 = self._write_pac('exported.pac', exported_pac)
        res1 = pac.review(
            path1,
            'https://private-target.invalid/path',
            approved_proxies=('http://127.0.0.1:8080',),
            confirm_sha256=sha1,
            reveal_proxy=True,
        )
        self.assertTrue(res1['ok'])
        self.assertEqual(res1['proxy'], 'http://127.0.0.1:8080')

        recovery_pac = gateway_recovery.local_profile(9090, 'pac')
        path2, sha2 = self._write_pac('recovery.pac', recovery_pac)
        res2 = pac.review(
            path2,
            'https://private-target.invalid/path',
            approved_proxies=('http://127.0.0.1:9090',),
            confirm_sha256=sha2,
            reveal_proxy=True,
        )
        self.assertTrue(res2['ok'])
        self.assertEqual(res2['proxy'], 'http://127.0.0.1:9090')

    def test_exact_condition_boundaries_for_all_builtins(self):
        pac_text = (
            'function FindProxyForURL(url, host) {\n'
            '  if (isPlainHostName(host)) return "DIRECT";\n'
            '  if (dnsDomainIs(host, ".corp.example")) return "PROXY 127.0.0.1:8081";\n'
            '  if (dnsDomainIs(host, "partner.example")) return "PROXY 127.0.0.1:8082";\n'
            '  if (localHostOrDomainIs(host, "portal.internal.example")) return "PROXY 127.0.0.1:8083";\n'
            '  if (shExpMatch(url, "https://api.example/v?/item+1*")) return "PROXY 127.0.0.1:8084";\n'
            '  return "PROXY 127.0.0.1:8089";\n'
            '}\n'
        )
        pac_path, sha = self._write_pac('boundaries.pac', pac_text)
        approved = tuple(f'http://127.0.0.1:{p}' for p in (8081, 8082, 8083, 8084, 8089))

        cases = [
            ('http://buildhost/a', 'direct', None, 2),
            ('http://127.0.0.1/a', 'proxy', 'http://127.0.0.1:8089', 7),
            ('http://[::1]/a', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://APP.CORP.EXAMPLE/x', 'proxy', 'http://127.0.0.1:8081', 3),
            ('https://corp.example/x', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://evilcorp.example/x', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://partner.example/x', 'proxy', 'http://127.0.0.1:8082', 4),
            ('https://sub.partner.example/x', 'proxy', 'http://127.0.0.1:8082', 4),
            ('https://evilpartner.example/x', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://portal.internal.example/x', 'proxy', 'http://127.0.0.1:8083', 5),
            ('https://portal.internal/x', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://api.example/v2/item+100', 'proxy', 'http://127.0.0.1:8084', 6),
            ('https://api.example/v2/Item+100', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://api.example/v2/itemXXXX100', 'proxy', 'http://127.0.0.1:8089', 7),
            ('https://API.EXAMPLE/v2/item+100', 'proxy', 'http://127.0.0.1:8084', 6),
        ]
        for url, decision, expected_proxy, expected_line in cases:
            with self.subTest(url=url):
                report = pac.review(
                    pac_path,
                    url,
                    approved_proxies=approved,
                    confirm_sha256=sha,
                    reveal_proxy=True,
                )
                self.assertEqual(report['decision'], decision)
                self.assertEqual(report['rule_line'], expected_line)
                self.assertEqual(report.get('proxy'), expected_proxy)

        # localHostOrDomainIs plain-host match vs prefix boundary.
        local_pac, local_sha = self._write_pac(
            'local.pac',
            'function FindProxyForURL(url, host) {\n'
            '  if (localHostOrDomainIs(host, "portal.corp.example")) return "DIRECT";\n'
            '  return "PROXY 127.0.0.1:8080";\n'
            '}\n',
        )
        self.assertEqual(
            pac.review(local_pac, 'http://portal/home', confirm_sha256=local_sha)['decision'],
            'direct',
        )
        self.assertEqual(
            pac.review(
                local_pac,
                'http://port/home',
                approved_proxies=('http://127.0.0.1:8080',),
                confirm_sha256=local_sha,
            )['decision'],
            'proxy',
        )

    def test_rejects_untrusted_constructs_and_never_executes_scripts(self):
        bad_scripts = [
            ('eval_dead_branch', 'function FindProxyForURL(url, host) { if (false && eval("1")) return "DIRECT"; return "DIRECT"; }', 'unsupported_function'),
            ('eval_stmt', 'function FindProxyForURL(url, host) { if (false) { eval("1"); } return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('dns_resolve', 'function FindProxyForURL(url, host) { if (true || dnsResolve(host)) return "DIRECT"; }', 'unsupported_function'),
            ('my_ip_address', 'function FindProxyForURL(url, host) { if (myIpAddress()) return "DIRECT"; }', 'unsupported_function'),
            ('my_ip_address_cmp', 'function FindProxyForURL(url, host) { if (myIpAddress() == "127.0.0.1") return "DIRECT"; }', 'invalid_pac_syntax'),
            ('is_in_net', 'function FindProxyForURL(url, host) { if (isInNet(host, "10.0.0.0", "255.0.0.0")) return "DIRECT"; }', 'unsupported_function'),
            ('is_resolvable', 'function FindProxyForURL(url, host) { if (isResolvable(host)) return "DIRECT"; }', 'unsupported_function'),
            ('weekday_range', 'function FindProxyForURL(url, host) { if (weekdayRange("MON", "FRI")) return "DIRECT"; }', 'unsupported_function'),
            ('date_range_str', 'function FindProxyForURL(url, host) { if (dateRange("JAN", "DEC")) return "DIRECT"; }', 'unsupported_function'),
            ('date_range_num', 'function FindProxyForURL(url, host) { if (dateRange(1, 31)) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('time_range_str', 'function FindProxyForURL(url, host) { if (timeRange("09", "17")) return "DIRECT"; }', 'unsupported_function'),
            ('time_range_num', 'function FindProxyForURL(url, host) { if (timeRange(9, 17)) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('alert_call', 'function FindProxyForURL(url, host) { if (alert(host)) return "DIRECT"; }', 'unsupported_function'),
            ('helper_func', 'function helper() { return "DIRECT"; } function FindProxyForURL(u, h) { return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('member_access', 'function FindProxyForURL(url, host) { if (host.length == "1") return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('indexing', 'function FindProxyForURL(url, host) { if (host[0] == "a") return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('for_loop', 'function FindProxyForURL(url, host) { for (;;) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('while_loop', 'function FindProxyForURL(url, host) { while (true) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('try_catch', 'function FindProxyForURL(url, host) { try { return "DIRECT"; } catch (e) { return "DIRECT"; } }', 'unsupported_pac_syntax'),
            ('nested_function', 'function FindProxyForURL(url, host) { function f() {} return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('ternary', 'function FindProxyForURL(url, host) { return true ? "DIRECT" : "DIRECT"; }', 'unsupported_pac_syntax'),
            ('template_literal', 'function FindProxyForURL(url, host) { return `DIRECT`; }', 'unsupported_pac_syntax'),
            ('regex_literal', 'function FindProxyForURL(url, host) { if (/corp/.test(host)) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('var_inside_if', 'function FindProxyForURL(url, host) { if (true) { var x = "DIRECT"; return x; } }', 'unsupported_pac_syntax'),
            ('return_host', 'function FindProxyForURL(url, host) { return host; }', 'untrusted_return_expression'),
            ('return_url', 'function FindProxyForURL(url, host) { return url; }', 'untrusted_return_expression'),
            ('truthy_string_cond', 'function FindProxyForURL(url, host) { if (host) return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('asi_return', 'function FindProxyForURL(url, host) {\n  return\n  "DIRECT";\n}', 'ambiguous_return'),
            ('dangling_else', 'function FindProxyForURL(url, host) { if (true) if (false) return "DIRECT"; else return "DIRECT"; }', 'unsupported_pac_syntax'),
            ('hex_escape', 'function FindProxyForURL(url, host) { return "\\x44IRECT"; }', 'unsupported_pac_syntax'),
            ('unicode_escape', 'function FindProxyForURL(url, host) { return "\\u0044IRECT"; }', 'unsupported_pac_syntax'),
            ('dynamic_pattern', 'function FindProxyForURL(url, host) { if (shExpMatch(url, host)) return "DIRECT"; }', 'dynamic_pattern_forbidden'),
            ('bad_domain_pattern', 'function FindProxyForURL(url, host) { if (dnsDomainIs(host, "*")) return "DIRECT"; }', 'invalid_domain_pattern'),
            ('extra_trailing', 'function FindProxyForURL(url, host) { return "DIRECT"; } var x = "DIRECT";', 'unsupported_pac_syntax'),
        ]

        for name, content, expected_code in bad_scripts:
            with self.subTest(name=name):
                path, _ = self._write_pac(f'{name}.pac', content)
                with (
                    patch.object(builtins, 'eval', side_effect=AssertionError('eval must not be called')),
                    patch.object(builtins, 'exec', side_effect=AssertionError('exec must not be called')),
                    patch.object(builtins, 'compile', side_effect=AssertionError('compile must not be called')),
                    patch.object(subprocess, 'Popen', side_effect=AssertionError('subprocess must not be called')),
                    self.assertRaises(pac.CorporatePACError) as ctx,
                ):
                    pac.review(path, 'https://private-target.invalid/path')
                self.assertEqual(ctx.exception.code, expected_code)

    def test_directive_fail_closed_never_falls_back_to_direct(self):
        bad_directives = [
            ('fallback_direct', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:8080; DIRECT"; }', 'multiple_routes_forbidden'),
            ('fallback_second_proxy', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:8080; PROXY 127.0.0.1:8081"; }', 'multiple_routes_forbidden'),
            ('direct_then_proxy', 'function FindProxyForURL(u, h) { return "DIRECT; PROXY 127.0.0.1:8080"; }', 'multiple_routes_forbidden'),
            ('trailing_semicolon', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:8080;"; }', 'multiple_routes_forbidden'),
            ('socks5', 'function FindProxyForURL(u, h) { return "SOCKS5 127.0.0.1:1080"; }', 'unsupported_proxy_directive'),
            ('socks', 'function FindProxyForURL(u, h) { return "SOCKS 127.0.0.1:1080"; }', 'unsupported_proxy_directive'),
            ('credentials_in_pac', 'function FindProxyForURL(u, h) { return "PROXY corp-secret-user:pw@127.0.0.1:8080"; }', 'proxy_credentials_forbidden'),
            ('bad_port_zero', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:0"; }', 'invalid_proxy_directive'),
            ('bad_port_leading_zero', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:08080"; }', 'invalid_proxy_directive'),
            ('bad_port_range', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1:65536"; }', 'invalid_proxy_directive'),
            ('missing_port', 'function FindProxyForURL(u, h) { return "PROXY 127.0.0.1"; }', 'invalid_proxy_directive'),
            ('no_matching_rule', 'function FindProxyForURL(u, h) { if (false) return "DIRECT"; }', 'no_matching_rule'),
        ]
        for name, content, expected_code in bad_directives:
            with self.subTest(name=name):
                path, _ = self._write_pac(f'{name}.pac', content)
                status, report = self._run_cli('--pac', str(path), '--url', 'https://private-target.invalid/path')
                self.assertEqual(status, 1)
                self.assertFalse(report['ok'])
                self.assertEqual(report['decision'], 'refused')
                self.assertEqual(report['code'], expected_code)
                self.assertIs(report['applied'], False)
                self.assertIs(report['fallback_disabled'], True)

    def test_limits_and_file_safety(self):
        # Empty file, oversized file, non-UTF-8, NUL, bidi spoofing.
        empty_path, _ = self._write_pac('empty.pac', b'')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(empty_path, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_empty')

        big_path, _ = self._write_pac('big.pac', b'//' + b'a' * pac.MAX_PAC_BYTES)
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(big_path, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_too_large')

        bad_utf8, _ = self._write_pac('utf8.pac', b'\xff\xfe')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(bad_utf8, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_invalid_encoding')

        bidi_path, _ = self._write_pac('bidi.pac', 'function FindProxyForURL(u, h) { // \u202e\n return "DIRECT"; }')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(bidi_path, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'invalid_pac_syntax')

        # Relative, UNC, symlink file, symlink parent.
        for bad_path in ('relative.pac', '//server/share/a.pac', '\\\\server\\share\\a.pac', str(self.home / '..' / 'a.pac')):
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.review(bad_path, 'https://private-target.invalid/')
            self.assertEqual(ctx.exception.code, 'local_pac_required')

        target_pac, _ = self._write_pac('real.pac', 'function FindProxyForURL(u, h) { return "DIRECT"; }')
        symlink_pac = self.home / 'link.pac'
        symlink_pac.symlink_to(target_pac)
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(symlink_pac, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'local_pac_required')

        real_dir = self.home / 'realdir'
        real_dir.mkdir()
        (real_dir / 'p.pac').write_text('function FindProxyForURL(u, h) { return "DIRECT"; }', encoding='utf-8')
        link_dir = self.home / 'linkdir'
        link_dir.symlink_to(real_dir)
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(link_dir / 'p.pac', 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'local_pac_required')

        # Structural limits: lines, nesting, wildcards, string length, approved proxies, eval complexity.
        too_many_lines, _ = self._write_pac(
            'lines.pac',
            '\n' * pac.MAX_LINES + 'function FindProxyForURL(u, h) { return "DIRECT"; }',
        )
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(too_many_lines, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_too_many_lines')

        deep_cond = '!' * (pac.MAX_NESTING_DEPTH + 1) + 'true'
        deep_pac, _ = self._write_pac('deep.pac', f'function FindProxyForURL(u, h) {{ if ({deep_cond}) return "DIRECT"; }}')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(deep_pac, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_nesting_too_deep')

        many_stars = '*'.join(['a'] * (pac.MAX_PATTERN_WILDCARDS + 2))
        star_pac, _ = self._write_pac('stars.pac', f'function FindProxyForURL(u, h) {{ if (shExpMatch(u, "{many_stars}")) return "DIRECT"; }}')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(star_pac, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pattern_too_complex')

        long_str = 'a' * (pac.MAX_STRING_LEN + 1)
        long_pac, _ = self._write_pac('long.pac', f'function FindProxyForURL(u, h) {{ return "{long_str}"; }}')
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(long_pac, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_string_too_long')

        # Bounded shExpMatch handles worst-case backtracking input quickly at the wildcard limit.
        worst_pat = '*' + '*a' * (pac.MAX_PATTERN_WILDCARDS - 2) + '*'
        worst_pac, sha_w = self._write_pac(
            'worst.pac',
            f'function FindProxyForURL(url, host) {{ if (shExpMatch(url, "{worst_pat}")) return "DIRECT"; return "PROXY 127.0.0.1:8080"; }}',
        )
        res = pac.review(
            worst_pac,
            'https://private-target.invalid/' + 'a' * 120 + 'b',
            approved_proxies=('http://127.0.0.1:8080',),
            confirm_sha256=sha_w,
        )
        self.assertEqual(res['decision'], 'direct')

        too_many_approved = [f'http://127.0.0.1:{1000 + i}' for i in range(pac.MAX_APPROVED_PROXIES + 1)]
        with self.assertRaises(pac.CorporatePACError) as ctx:
            pac.review(worst_pac, 'https://private-target.invalid/', approved_proxies=too_many_approved)
        self.assertEqual(ctx.exception.code, 'too_many_approved_proxies')

    def test_toctou_pac_changed_during_read(self):
        pac_path, _ = self._write_pac('toctou.pac', 'function FindProxyForURL(u, h) { return "DIRECT"; }')
        real_fstat = os.fstat

        def fake_fstat(fd):
            st = real_fstat(fd)
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid, st.st_size + 1, st.st_atime, st.st_mtime, st.st_ctime))

        with patch.object(os, 'fstat', side_effect=fake_fstat):
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.review(pac_path, 'https://private-target.invalid/')
        self.assertEqual(ctx.exception.code, 'pac_changed')

    def test_ignores_environment_and_sockets_and_enforces_pin_consent_and_dispatch(self):
        pac_path, pac_sha = self._write_pac(
            'apply.pac',
            'function FindProxyForURL(url, host) {\n'
            '  if (dnsDomainIs(host, "private-target.invalid")) return "PROXY 127.0.0.1:8080";\n'
            '  return "DIRECT";\n'
            '}\n',
        )
        poisoned_env = {
            'HTTP_PROXY': 'http://127.0.0.1:19999',
            'HTTPS_PROXY': 'http://127.0.0.1:19999',
            'WPAD': 'http://wpad.invalid/wpad.dat',
            'USERNAME': 'corp-secret-user',
            'USERDOMAIN': 'CORP-SECRET',
        }
        with (
            patch.dict(os.environ, poisoned_env, clear=False),
            patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')),
            patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')),
        ):
            # Missing SHA-256 pin for select_route.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.select_route('https://app.private-target.invalid/x', pac.PACPolicy(path=pac_path, confirm_sha256='bad'))
            self.assertEqual(ctx.exception.code, 'pac_pin_required')

            # Wrong SHA-256 pin.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.select_route(
                    'https://app.private-target.invalid/x',
                    pac.PACPolicy(path=pac_path, confirm_sha256='0' * 64, approved_proxies=('http://127.0.0.1:8080',)),
                )
            self.assertEqual(ctx.exception.code, 'pac_pin_mismatch')

            # Missing approved_proxies when PAC chooses a proxy.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.select_route(
                    'https://app.private-target.invalid/x',
                    pac.PACPolicy(path=pac_path, confirm_sha256=pac_sha, approved_proxies=()),
                )
            self.assertEqual(ctx.exception.code, 'proxy_approval_required')

            # Unapproved proxy returned by PAC.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.select_route(
                    'https://app.private-target.invalid/x',
                    pac.PACPolicy(path=pac_path, confirm_sha256=pac_sha, approved_proxies=('http://127.0.0.1:9999',)),
                )
            self.assertEqual(ctx.exception.code, 'proxy_not_approved')

            # URL credentials forbidden.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.select_route(
                    'https://corp-secret-user:pw@app.private-target.invalid/x',
                    pac.PACPolicy(path=pac_path, confirm_sha256=pac_sha, approved_proxies=('http://127.0.0.1:8080',)),
                )
            self.assertEqual(ctx.exception.code, 'url_credentials_forbidden')

    def test_loopback_dispatch_single_attempt_and_first_refusal_launches_nothing(self):
        _LoopbackProxyHandler.hits = []
        server = HTTPServer(('127.0.0.1', 0), _LoopbackProxyHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            proxy_url = f'http://127.0.0.1:{server.server_port}'
            pac_path, pac_sha = self._write_pac(
                'loopback.pac',
                f'function FindProxyForURL(url, host) {{\n'
                f'  if (dnsDomainIs(host, "loopback.invalid")) return "PROXY 127.0.0.1:{server.server_port}";\n'
                f'  if (dnsDomainIs(host, "unapproved.invalid")) return "PROXY 127.0.0.1:19998";\n'
                f'  return "DIRECT";\n'
                f'}}\n',
            )
            policy = pac.PACPolicy(
                path=pac_path,
                confirm_sha256=pac_sha,
                approved_proxies=(proxy_url,),
                allow_direct=False,
            )

            # 1. Refusal launches nothing at all.
            launches: list[pac.RouteSelection] = []
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.dispatch_route(
                    'https://app.unapproved.invalid/secret',
                    policy,
                    lambda sel: launches.append(sel),
                )
            self.assertEqual(ctx.exception.code, 'proxy_not_approved')
            self.assertEqual(launches, [])

            # 2. Disallowed DIRECT launches nothing.
            with self.assertRaises(pac.CorporatePACError) as ctx:
                pac.dispatch_route(
                    'https://other.invalid/secret',
                    policy,
                    lambda sel: launches.append(sel),
                )
            self.assertEqual(ctx.exception.code, 'direct_not_allowed')
            self.assertEqual(launches, [])

            # 3. Approved route runs launcher exactly once against local 127.0.0.1 mock proxy.
            def run_through_loopback(selection: pac.RouteSelection) -> dict:
                launches.append(selection)
                self.assertEqual(selection.verified_upstream, proxy_url)
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': selection.verified_upstream}))
                with closing(opener.open('http://app.loopback.invalid/check', timeout=5)) as resp:
                    return json.loads(resp.read().decode('utf-8'))

            body = pac.dispatch_route('http://app.loopback.invalid/check', policy, run_through_loopback)
            self.assertEqual(body, {'proxied': True})
            self.assertEqual(len(launches), 1)
            self.assertEqual(_LoopbackProxyHandler.hits, [('GET', 'http://app.loopback.invalid/check')])

            # 4. First failure inside launcher does not retry or fall back to DIRECT.
            attempts = 0

            def failing_launcher(selection: pac.RouteSelection):
                nonlocal attempts
                attempts += 1
                self.assertEqual(selection.verified_upstream, proxy_url)
                raise RuntimeError('upstream_connect_failed')

            with self.assertRaises(RuntimeError):
                pac.dispatch_route('http://app.loopback.invalid/check', policy, failing_launcher)
            self.assertEqual(attempts, 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_bare_not_comparisons_refuse_without_dispatch(self):
        for condition in ('!host === "abc"', '!!host !== "abc"', '!"abc" != host',
                          '! /* gap */ url == "https://abc/"', 'false && !host === "abc"'):
            with self.subTest(condition=condition):
                path, sha = self._write_pac('compare.pac', f"""
                    function FindProxyForURL(url, host) {{
                        if ({condition}) return "DIRECT";
                        return "HTTPS private-target.invalid:8080";
                    }}
                """)
                policy = pac.PACPolicy(path, sha, ('https://private-target.invalid:8080',))
                with self.assertRaisesRegex(pac.CorporatePACError, '^unsupported_pac_syntax$'):
                    pac.dispatch_route('https://private-target.invalid/', policy, self.fail)

    def test_comparison_precedence_and_wildcard_in_target(self):
        path, sha = self._write_pac('compare.pac', """
            function FindProxyForURL(url, host) {
                if (!(host !== "abc") || host == "xyz" && shExpMatch(url, "https://xyz/*"))
                    return "HTTPS first.invalid:8080";
                return "PROXY second.invalid:8080";
            }
        """)
        first = 'https://first.invalid:8080'
        second = 'http://second.invalid:8080'
        policy = pac.PACPolicy(path, sha, (first, second))
        for url, upstream in (('https://abc/', first), ('https://xyz/*path', first),
                              ('http://xyz/', second), ('https://xyza/', second)):
            with self.subTest(url=url):
                self.assertEqual(pac.select_route(url, policy).verified_upstream, upstream)

    def test_validate_inactive_routes_and_reserved_bindings(self):
        for script, code in (
            ('if(false) return "PROXY private-target.invalid:80; DIRECT";', 'multiple_routes_forbidden'),
            ('if(false) return "PROXY corp-secret-user:x@corp.invalid:80";', 'proxy_credentials_forbidden'),
            ('if(false) return "DıRECT";', 'invalid_proxy_directive'),
            ('if(false) return "PROXY [::1%приватный]:80";', 'invalid_proxy_directive'),
            ('if(false) return "HTTPS 127.1:8080";', 'invalid_proxy_directive'),
            ('if(false) return "PROXY [::1%zone]:80";', 'invalid_proxy_directive'),
            ('if(isPlainHostName(url)) return "DIRECT";', 'unsupported_pac_syntax'),
            ('if(shExpMatch(host, "[ab].example")) return "DIRECT";', 'unsupported_pac_syntax'),
            ('var FindProxyForURL = "DIRECT";', 'duplicate_identifier'),
        ):
            with self.subTest(script=script):
                path, sha = self._write_pac('dead.pac',
                    f'function FindProxyForURL(url,host){{{script} return "DIRECT";}}')
                status, report = self._run_cli('--pac', str(path), '--url', 'https://private-target.invalid/',
                                               '--confirm-sha256', sha)
                self.assertEqual((status, report['decision'], report['code']), (1, 'refused', code))

    def test_reject_ambiguous_urls_instead_of_plain_host_direct(self):
        path, _ = self._write_pac('plain.pac', """
            function FindProxyForURL(u,h) {
                if (isPlainHostName(h)) return "DIRECT";
                return "PROXY corp.invalid:8080";
            }
        """)
        for value in ('0x7f000001', '2130706433', '127.1', '0177.0.0.1', '[::1%25zone]',
                      'corp.invalid/p/../x', 'corp.invalid/%2e%2E/x', 'corp.invalid/path%'):
            with self.subTest(value=value), self.assertRaisesRegex(pac.CorporatePACError, '^invalid_url$'):
                pac.review(path, 'https://' + value)

    def test_raw_pin_and_reveal_require_explicit_verification(self):
        path, sha = self._write_pac('pin.pac',
            '\ufefffunction FindProxyForURL(u,h){\r\nreturn "HTTPS private-target.invalid:443";\r\n}')
        options = ['--pac', str(path), '--url', 'https://private-target.invalid/secret-path',
                   '--approved-proxy', 'https://private-target.invalid:443', '--reveal-proxy']
        status, report = self._run_cli(*options)
        self.assertEqual((status, report['code']), (0, 'preview_approved_proxy'))
        self.assertEqual(report['pac_sha256'], sha)
        self.assertTrue(report['proxy_redacted'])
        for bad in (sha + ' ', sha + '\n', 'x' * 64, sha[:63], ''):
            status, report = self._run_cli(*options, '--confirm-sha256', bad)
            self.assertEqual((status, report['code']), (1, 'pac_pin_required'))
        path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n'))
        status, report = self._run_cli(*options, '--confirm-sha256', sha)
        self.assertEqual((status, report['code']), (1, 'pac_pin_mismatch'))

    def test_argument_errors_never_echo_values_or_accept_duplicate_pins(self):
        path, sha = self._write_pac('pin.pac', 'function FindProxyForURL(){return "DIRECT";}')
        for extra in (['--reveal-proxy=secret-marker'], ['--confirm-sha256', 'secret-marker',
                      '--confirm-sha256', sha], ['--url', 'https://secret-marker/']):
            with self.subTest(extra=extra), redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    pac.main(['--pac', str(path), '--url', 'https://private-target.invalid/', *extra])
                self.assertEqual(exc.exception.code, 2)
                self.assertNotIn('secret-marker', err.getvalue())
                self.assertNotIn(str(path), err.getvalue())

    def test_batch_compares_routes_offline_even_when_blocked(self):
        old, old_sha = self._write_pac('old.pac', (
            'function FindProxyForURL(url,host){\n'
            ' if (host === "move.invalid") return "DIRECT";\n'
            ' return "PROXY old.invalid:8080";\n}'
        ))
        path, sha = self._write_pac('new.pac', (
            'function FindProxyForURL(url,host){\n'
            ' if (shExpMatch(url, "*secret-token")) return "DIRECT";\n'
            ' if (host === "move.invalid") return "HTTPS [2001:db8::1]:443";\n'
            ' if (host === "192.0.2.1") return "PROXY new.invalid:8080";\n'
            ' if (host === "same.invalid") return "PROXY OLD.invalid:8080";\n}'
        ))
        urls, _ = self._write_pac('secret-path.txt', (
            '\ufeff\r\nhttps://private-target.invalid/secret-path?q=secret-token\r\n'
            'https://move.invalid/\n\nhttp://192.0.2.1\nhttps://same.invalid\n'
            'https://corp-secret-user:password@private-target.invalid/\nhttps://lost.invalid/\n'
        ))
        with (
            patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')),
            patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')),
            patch.object(pac, '_tokenize', wraps=pac._tokenize) as tokenize,
        ):
            status, report = self._run_cli(
                '--pac', str(path), '--previous-pac', str(old), '--urls-file', str(urls),
                '--disallow-direct', '--approved-proxy', 'http://old.invalid:8080',
                '--approved-proxy', 'https://[2001:db8::1]:443', '--confirm-sha256', sha,
                forbidden_markers=('.invalid', 'password', '192.0.2.1', '2001:db8', 'q=', '://', 'upstream_sha256'),
            )
            self.assertEqual(tokenize.call_count, 2)
        self.assertEqual((status, report['ok'], report['applied']), (1, False, False))
        self.assertEqual((report['pac_sha256'], report['previous_pac_sha256']), (sha, old_sha))
        self.assertEqual(report['summary'], dict(
            total=6, direct=1, proxy=3, blocked=2, unresolved=2, previous_unresolved=1, changed=4, new_direct=1,
        ))
        rows = report['rows']
        self.assertEqual([r['input_line'] for r in rows], [2, 3, 5, 6, 7, 8])
        self.assertEqual([r['change'] for r in rows], [
            'new_direct', 'to_proxy', 'proxy_changed', 'unchanged', 'unknown', 'route_lost',
        ])
        self.assertEqual([r['status'] for r in rows], ['blocked', 'ok', 'blocked', 'ok', 'unresolved', 'unresolved'])
        self.assertEqual(rows[0]['current'], dict(route='direct', rule_line=2, code='direct_not_allowed'))
        self.assertEqual(rows[0]['previous'], dict(route='proxy', rule_line=3))
        self.assertEqual(rows[2]['current']['code'], 'proxy_not_approved')
        self.assertEqual(rows[4]['current']['code'], 'url_credentials_forbidden')
        self.assertEqual(rows[5]['current']['code'], 'no_matching_rule')

    def test_batch_preview_and_comparison_limits(self):
        path, sha = self._write_pac('test.pac', 'function FindProxyForURL(){return "PROXY proxy.invalid:80";}')
        urls, _ = self._write_pac('urls', 'https://private-target.invalid/\n' * pac.MAX_BATCH_URLS)
        args = ['--pac', str(path), '--urls-file', str(urls)]
        status, report = self._run_cli(*args, forbidden_markers=('proxy.invalid',))
        self.assertEqual((status, report['summary']['proxy']), (0, pac.MAX_BATCH_URLS))
        self.assertNotIn('change', report['rows'][0])
        self.assertNotIn('previous_pac_sha256', report)
        self.assertFalse(report['applied'])
        urls.write_text('https://private-target.invalid/', encoding='utf-8')
        status, report = self._run_cli(*args, '--confirm-sha256', sha)
        self.assertEqual((status, report['rows'][0]['current']['code']), (1, 'proxy_approval_required'))
        status, report = self._run_cli(*args, '--confirm-sha256', '0' * 64)
        self.assertEqual((status, report['code']), (1, 'pac_pin_mismatch'))
        self.assertNotIn('rows', report)
        for raw, code in (
            (b'\xff', 'urls_invalid_encoding'), (b'\r\n \n', 'urls_empty'),
            (b'x' * (pac.MAX_PAC_BYTES + 1), 'urls_too_large'),
            (b'https://private-target.invalid/\n' * (pac.MAX_BATCH_URLS + 1), 'too_many_urls'),
        ):
            urls.write_bytes(raw)
            status, report = self._run_cli(*args)
            self.assertEqual((status, report['code']), (1, code))
            self.assertNotIn('rows', report)
        link = self.home / 'link.txt'
        link.symlink_to(urls)
        for bad in [str(link), 'relative', 'https://private-target.invalid/']:
            status, report = self._run_cli(*args[:-1], bad)
            self.assertEqual((status, report['code']), (1, 'local_urls_required'))

    def test_batch_rejects_bad_pac_versions_and_unsafe_options(self):
        path, _ = self._write_pac('test.pac', 'function FindProxyForURL(){return "DIRECT";}')
        old, _ = self._write_pac('old.pac', 'function FindProxyForURL(){if(false) return "DIRECT";}')
        bad, _ = self._write_pac('bad.pac', (
            'function FindProxyForURL(u,h){return "DIRECT"; if(dnsResolve(h)) return "DIRECT";}'
        ))
        urls, _ = self._write_pac('urls', 'https://private-target.invalid/')
        args = ['--pac', str(path), '--urls-file', str(urls)]
        status, report = self._run_cli(*args, '--previous-pac', str(old))
        self.assertEqual((status, report['summary']['previous_unresolved'], report['rows'][0]['change']),
                         (1, 1, 'new_direct'))
        for new, previous, code in (
            (path, bad, 'unsupported_function'), (bad, path, 'unsupported_function'),
            (path, 'https://private-target.invalid/', 'local_pac_required'),
        ):
            status, report = self._run_cli('--pac', str(new), '--urls-file', str(urls), '--previous-pac', str(previous))
            self.assertEqual((status, report['code']), (1, code))
            self.assertNotIn('rows', report)
            if new == path:
                self.assertEqual(report['source'], 'previous_pac')
        for flags in (
            [*args, '--check-status', '--confirm-owned-url', 'secret-marker'],
            [*args, '--confirm-owned-url', 'secret-marker'], [*args, '--reveal-proxy'],
            [*args, '--url', 'secret-marker'], [*args, '--urls-file', 'secret-marker'],
            [*args, '--previous-pac', str(old), '--previous-pac', 'secret-marker'],
            ['--pac', str(path), '--url', 'secret-marker', '--previous-pac', str(old)],
        ):
            with self.subTest(flags=flags), redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                pac.main(flags)
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('secret-marker', err.getvalue())
            self.assertNotIn(str(self.home), err.getvalue())

    def test_cli_parser_and_exit_codes(self):
        parser = pac._parser()
        self.assertEqual(parser.prog, 'proxy-workbench pac-review')
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                pac.main(['--pac', str(self.home / 'x.pac'), '--url', 'https://private-target.invalid/', '--unknown-flag'])
        self.assertEqual(exc.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
