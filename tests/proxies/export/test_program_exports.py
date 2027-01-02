"""One program selection for renderers, publications and on-demand downloads."""
from __future__ import annotations

import configparser
import io
import json
import os
import re
import shlex
import subprocess
import sys
import unittest
from contextlib import nullcontext
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.cli.parser import parser
from proxy_workbench.proxies.export import formats, programs, selection, service
from proxy_workbench.web import publication
from proxy_workbench.web.api import legacy, query, server, v1, v1_routes, v1_validation
from tests.support import web_support as ws


VALID = ['http://192.0.2.1:80', 'https://two.example:443', 'socks4://192.0.2.3:4145',
         'socks5://[2001:db8::4]:1080', 'socks5h://192.0.2.5:1080']
INVALID = ['http://0.0.0.0:80', 'http://[::]:80', 'http://0x0:80', 'socks5://[fe80::1%25en0]:1080',
           'http://invalid.example:0', 'http://invalid.example:65536', 'http://invalid.example:80/path',
           'http://invalid.example:80?query', 'http://invalid.example:80\r\n', 'http://a_b.example:80',
           'socks5://a..b:1080', 'http://invalid.example:80\nallow *', None, {}, 123]
INVALID += [f'http://invalid{char}example.org:8080' for char in ';{}#\'"\\`$|\x00\t']
ALIASES = {'threeproxy': '3proxy', 'nginx_stream': 'nginx', 'prometheus_sd': 'prometheus'}
COUNTS = {'3proxy': 4, 'squid': 1, 'nginx': 4, 'glider': 4, 'xray': 3, 'proxychains': 4,
          'surge': 4, 'quantumult': 3, 'playwright': 4, 'prometheus': 5, 'zeroomega': 4,
          'curl': 4, 'telegram': 2, 'markdown': 5}


def emitted_count(key, content):
    if key in ('playwright', 'prometheus'):
        return len(json.loads(content))
    if key in ('zeroomega', 'xray'):
        obj = json.loads(content)
        return len(obj if key == 'zeroomega' else obj['outbounds']) - 1
    if key == 'surge':
        ini = configparser.ConfigParser(allow_no_value=True, delimiters=('=',))
        ini.read_string(content)
        return len(ini['Proxy'])
    if key == 'proxychains':
        return len(content.split('[ProxyList]\n')[1].splitlines())
    patterns = {
        '3proxy': r'^parent \d+ \w+ \S+ \d+$', 'squid': r'^cache_peer \S+ parent \d+ 0 no-query no-digest no-netdb-exchange round-robin name=p\d+$',
        'nginx': r'^ +server \S+;$', 'glider': r'^forward=\w+://\S+$',
        'quantumult': r'^\w+=\S+, fast-open=false, udp-relay=false, tag=p\d+$',
        'curl': r'^curl ', 'telegram': r'^https://t\.me/socks\?server=\S+&port=\d+$',
        'markdown': r'^\| \w+ \| \S+ \| \d+ \|$',
    }
    return len(re.findall(patterns[key], content, re.MULTILINE))


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {'PROXY_WORKBENCH_SIGN': 'off'}))

    def test_registry_and_cli_choices(self):
        self.assertEqual(programs.PROGRAM_ALIASES, ALIASES)
        self.assertEqual(programs.PROGRAM_FORMAT_KEYS, (*COUNTS, *ALIASES))
        self.assertEqual([item['key'] for item in programs.list_programs()], list(COUNTS))
        self.assertEqual(len(programs.PROGRAM_FILENAMES), 14)
        self.assertIsNone(programs.resolve_program('other'))
        self.assertIsNone(programs.render_program_by_filename('../xray.json', []))
        with self.assertRaises(ValueError):
            programs.render_program('other', [])
        cli = parser(defaults=False)
        self.assertEqual(cli.parse_args(['get']).format, 'txt')
        for key in programs.PROGRAM_FORMAT_KEYS:
            self.assertEqual(cli.parse_args(['get', '--format', key]).format, key)
            self.assertEqual(query.parse_query('format=' + key)['format'], key)
        with self.assertRaises(ValueError):
            query.parse_query('format=other')

    def test_entry_counts_redaction_and_aliases(self):
        rows = [dict(proxy=proxy, country='de') for proxy in VALID]
        rows += [VALID[0], VALID[3], 'ftp://invalid.example:21', *INVALID]
        for key in programs.PROGRAM_FORMAT_KEYS:
            with self.subTest(key=key):
                canonical = ALIASES.get(key, key)
                res = programs.render_program(key, iter(rows))
                spec = programs.PROGRAM_MAP[canonical]
                self.assertEqual(res.key, canonical)
                self.assertEqual(res, programs.render_program_by_filename(res.filename, rows))
                self.assertEqual(res.included, COUNTS[canonical])
                self.assertEqual(emitted_count(canonical, res.content), res.included)
                self.assertEqual(res.total, len(rows))
                self.assertEqual(res.total, res.included + res.skipped)
                self.assertEqual(sum(res.skipped_reasons.values()), res.skipped)
                self.assertEqual(res.skipped_reasons['invalid_address'], len(INVALID))
                self.assertEqual(res.skipped_by_protocol['ftp'], 1)
                self.assertEqual(sum(res.skipped_by_protocol.values()), res.skipped_reasons['unsupported_protocol'])
                self.assertNotIn('invalid', res.content)
                self.assertNotIn('content', res.meta())
                self.assertFalse(res.fail_closed)
                self.assertEqual(res.content, getattr(service, 'render_' + spec.renderer_name)(rows))
                form = key in ('surge', 'quantumult')
                self.assertEqual(res.verification, 'form_only' if form else
                                 'text' if canonical in ('telegram', 'markdown') else 'real')
                self.assertEqual('by its form only' in res.summary_en, form)
                self.assertEqual('только по форме' in res.summary_ru, form)

    def test_credentials_cannot_reach_content_or_metadata(self):
        for spec in programs.PROGRAM_SPECS:
            with self.subTest(key=spec.key):
                scheme = spec.schemes[0]
                row = dict(proxy=f'{scheme}://alice:canary@192.0.2.77:8080', country='xx\ncanary')
                result = programs.render_program(spec.key, [row])
                self.assertEqual(result.included, int(spec.key != '3proxy'))
                wrapper = getattr(service, 'render_' + spec.renderer_name)
                text = wrapper([row])
                self.assertIn('192.0.2.77', text)
                for output in (result.content, json.dumps(result.meta()), text):
                    self.assertNotRegex(output, 'alice|canary|@')
                self.assertEqual(wrapper(['http://alice:canary@unsafe.example:80/extra']), wrapper([]))

    def test_empty_unsupported_and_limit_zero_fail_closed(self):
        markers = {'3proxy': 'deny *', 'squid': 'http_access deny all', 'nginx': 'deny all;',
                   'glider': 'forward=reject://', 'xray': '"outboundTag": "block"',
                   'proxychains': '[ProxyList]\nhttp 127.0.0.1 9', 'surge': 'FINAL,REJECT',
                   'quantumult': 'final, reject', 'playwright': '"server": "http://127.0.0.1:9"', 'prometheus': '[]',
                   'zeroomega': '"+blocked"', 'curl': 'echo "No usable proxies" >&2\nexit 1',
                   'telegram': '# No usable SOCKS5 proxies.', 'markdown': '# No usable proxies.'}
        for key, marker in markers.items():
            with self.subTest(key=key):
                empty = programs.render_program(key, [])
                self.assertTrue(empty.fail_closed)
                self.assertIn('never lets anything out directly', empty.summary_en)
                self.assertIn('не выпускает напрямую', empty.summary_ru)
                self.assertEqual(empty.listen, ())
                self.assertNotIn('direct', empty.content.lower())
                self.assertNotIn('allow localhost', empty.content)
                self.assertIn(marker, empty.content)
                self.assertEqual(programs.render_program(key, ['ftp://bad.example:21']).content, empty.content)
                limited = programs.render_program(key, VALID, limit=0)
                self.assertEqual(limited.content, empty.content)
                self.assertEqual(limited.skipped_reasons['limit'], COUNTS[key])
                self.assertEqual(limited.skipped, len(VALID))

    def test_exact_reasons_and_cap(self):
        result = programs.render_program('threeproxy', [
            'https://192.0.2.9:443', 'socks5h://192.0.2.8:1080', 'socks5://192.0.2.8:1080',
            'http://localhost:0', 'http://192.0.2.7:80', 'http://name.example:80',
            {'proxy': 'http://192.0.2.6:80', 'access_ref': 'access:one@1'}, 'http://me:secret@192.0.2.5:80'], limit=1)
        self.assertEqual(result.skipped_reasons, dict(invalid_address=1, unsupported_protocol=1, duplicate=1, limit=1,
                                                      host_name=1, needs_login=2))
        self.assertEqual(result.skipped_by_protocol, {'https': 1})
        self.assertIn('parent 1000 socks5 192.0.2.8 1080', result.content)
        self.assertEqual(result.summary_en, '3proxy: 1 of 8 proxies are in the file, 7 are not. The program does not take '
                         'this kind of proxy: https × 1; a password is needed, and the file carries none: 2; a name instead '
                         'of an IP address, one dead name would stop the program: 1; not a valid address: 1; repeated: 1; '
                         'over the limit of the file: 1. Start the program with this file and use http://127.0.0.1:3128.')
        self.assertEqual(result.summary_ru, '3proxy: в файл вошло 1 из 8 прокси, не вошло 7. Программа не принимает такой '
                         'вид прокси: https × 1; нужен пароль, а в файл он не пишется: 2; имя вместо IP-адреса, одно '
                         'неработающее имя остановило бы программу: 1; неверный адрес: 1; повторы: 1; сверх предела файла: '
                         '1. Запустите программу с этим файлом и укажите http://127.0.0.1:3128.')
        for key, cap in [('3proxy', 1000), ('squid', 200)]:
            result = programs.render_program(key, (f'http://192.0.2.1:{i}' for i in range(1, cap + 2)), limit=2000)
            self.assertEqual(result.included, cap)
            self.assertEqual(result.skipped_reasons['limit'], 1)
            self.assertEqual(emitted_count(key, result.content), cap)

    def test_proxychains_xray_and_quantumult(self):
        conf = formats.proxychains_conf(VALID)
        self.assertTrue(conf.startswith('round_robin_chain\nchain_len = 1\nproxy_dns\n'))
        self.assertIn('socks5 192.0.2.5 1080', conf)
        xray = json.loads(formats.xray(VALID))
        self.assertEqual(xray['inbounds'], [dict(listen='127.0.0.1', port=1080, protocol='socks', settings={'udp': False})])
        self.assertEqual([out['protocol'] for out in xray['outbounds']], ['http', 'socks', 'socks', 'blackhole'])
        self.assertEqual(xray['outbounds'][1]['settings']['servers'], [dict(address='2001:db8::4', port=1080)])
        self.assertEqual(xray['routing']['balancers'], [dict(tag='free', selector=['free-'], strategy={'type': 'roundRobin'})])
        self.assertEqual(xray['routing']['rules'], [dict(type='field', network='tcp,udp', balancerTag='free')])
        self.assertEqual(json.loads(formats.xray([]))['outbounds'], [dict(tag='block', protocol='blackhole', settings={})])
        self.assertIn('[policy]\nstatic=auto, p1, p2, p3\n\n[filter_local]\nfinal, auto', formats.quantumult(VALID))

    def test_names_stay_out_where_one_dead_name_stops_the_program(self):
        # Real answers: nginx "host not found in upstream", 3proxy "'parent' failed with code 5",
        # proxychains "has invalid value or is not numeric". The others look a name up when they need it.
        rows = ['http://gone.invalid:8080', 'http://192.0.2.1:80']
        for spec in programs.PROGRAM_SPECS:
            with self.subTest(key=spec.key):
                result = programs.render_program(spec.key, rows)
                strict = spec.key in ('3proxy', 'nginx', 'proxychains')
                self.assertEqual(result.skipped_reasons['host_name'], int(strict))
                if 'http' in spec.schemes:
                    self.assertEqual('gone.invalid' in result.content, not strict)

    def test_a_proxy_with_a_password_is_named_and_left_out(self):
        for spec in programs.PROGRAM_SPECS:
            for name in ('access_ref', 'access_id'):
                with self.subTest(key=spec.key, name=name):
                    row = {'proxy': f'{spec.schemes[0]}://192.0.2.1:80', name: 'access:canary@1'}
                    result = programs.render_program(spec.key, [row])
                    self.assertEqual(result.skipped_reasons['needs_login'], 1)
                    self.assertTrue(result.fail_closed)
                    self.assertNotIn('canary', result.content)

    def test_the_address_to_use_is_named_only_when_something_answers_there(self):
        ports = {'3proxy': ('http://127.0.0.1:3128',), 'squid': ('http://127.0.0.1:3128',),
                 'glider': ('http://127.0.0.1:3128',), 'xray': ('socks5://127.0.0.1:1080',),
                 'nginx': ('http://127.0.0.1:3128', 'socks5://127.0.0.1:1080', 'socks4://127.0.0.1:1081')}
        for key in programs.PROGRAM_MAP:
            with self.subTest(key=key):
                result = programs.render_program(key, VALID)
                self.assertEqual(result.listen, ports.get(key, ()))
                self.assertEqual(result.meta()['listen'], result.listen)
                for address in result.listen:
                    self.assertIn(address.rpartition(':')[2], result.content)
                self.assertEqual(programs.render_program(key, []).listen, ())
        self.assertEqual(programs.render_program('nginx', ['socks4://192.0.2.1:1']).listen, ('socks4://127.0.0.1:1081',))

    def test_ipv6_and_shell_quoting(self):
        self.assertIn('cache_peer 2001:db8::1 parent 80', formats.squid(['http://[2001:db8::1]:80']))
        self.assertIn('forward=socks5://[2001:db8::4]:1080', formats.glider(VALID))
        self.assertNotIn('https://', formats.glider(VALID))  # Glider stops with "unknown scheme 'https'".
        profile = json.loads(formats.zeroomega([VALID[3]]))['+p1']
        self.assertEqual(profile['fallbackProxy'], dict(scheme='socks5', host='[2001:db8::4]', port=1080))
        self.assertEqual(profile['bypassList'], [])
        link = formats.telegram_links([VALID[3]]).strip()
        self.assertEqual(parse_qs(urlsplit(link).query), dict(server=['2001:db8::4'], port=['1080']))
        for line, proxy in zip(formats.curl_script(VALID).splitlines()[1:], [VALID[0], *VALID[2:]], strict=True):
            argv = shlex.split(line)
            self.assertEqual(argv[argv.index('-x') + 1], proxy)
            self.assertEqual(argv[argv.index('-w') + 1], '%{http_code} ' + proxy + r'\n')


class ProgramSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [ws.measurement(proxy, country='DE') for proxy in
                     ('http://192.0.2.3:8080', 'socks5://192.0.2.2:1080', 'socks4://192.0.2.1:4145')]
        self.home = ws.build_data(self.rows, publish=False, case=self)
        self.api = server.WorkbenchService(self.home)
        self.publisher = publication.PublicationMixin()
        self.publisher.snapshot = lambda: publication.read_snapshot(self.home)
        self.routes = {(r.method, r.path): r for r in v1_routes.ROUTES}

    def create(self, key):
        route = self.routes['POST', '/v1/exports']
        body = v1_validation.validate_object(route.body, dict(collection_id='public-base', format=key, kind='published'))
        return self.api.invoke(route.operation, SimpleNamespace(body=body, principal=None))

    def download(self, answer, filename=None):
        route = self.routes['GET', '/v1/exports/{id}/download/{name}']
        params = dict(id=answer['artifact_id'], name=filename or answer['file'])
        return self.api.invoke(route.operation, SimpleNamespace(params=params, principal=None))

    def get(self, path):
        # Exercise the actual HTTP request parser and handler without opening a socket.
        source = io.BytesIO(f'GET {path} HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n'.encode())
        output = io.BytesIO()
        request = SimpleNamespace(makefile=lambda *_: source, sendall=output.write)
        control = SimpleNamespace(auth_backoff=SimpleNamespace(verification=lambda _: nullcontext(), retry_after=lambda _: 0))
        handler = legacy.legacy_handler(self.home, '127.0.0.1', None, self.api, self.api.exports, control)
        handler(request, ('127.0.0.1', 12345), None)
        head, body = output.getvalue().split(b'\r\n\r\n', 1)
        status, headers = head.split(b'\r\n', 1)
        self.assertIn(b' 200 ', status)
        return BytesParser().parsebytes(headers), body

    def test_program_files_match_all_readers_without_writing_extra_files(self):
        for key in programs.PROGRAM_FORMAT_KEYS:
            with self.subTest(key=key):
                answer = self.create(key)
                self.assertEqual(answer['format'], key)
                self.assertEqual(answer['exported'], len(self.rows))
                self.assertNotIn(answer['file'], answer['files'])
                download = self.download(answer)
                self.assertFalse((Path(answer['directory']) / answer['file']).exists())
                result, error = self.publisher.program_export(key)
                self.assertIsNone(error)
                self.assertEqual(result.total, len(self.rows))
                self.assertEqual(result.meta(), answer['program_export'])
                self.assertEqual(download, dict(data=result.content.encode(), content_type=result.content_type,
                                                filename=result.filename, secrets=False))
                headers, body = self.get('/proxies?format=' + key)
                self.assertEqual(body, download['data'])
                self.assertEqual(headers['Content-Type'], result.content_type)
                self.assertEqual(headers['X-Export-Included'], str(result.included))
                self.assertEqual(headers['X-Export-Skipped'], str(result.skipped))

    def test_random_and_filtered_legacy_requests(self):
        self.create('json')
        headers, body = self.get('/random?protocol=socks5&format=telegram')
        self.assertEqual(headers['X-Export-Included'], '1')
        self.assertEqual(body, formats.telegram_links([row['proxy'] for row in self.rows]).encode())
        headers, body = self.get('/proxies?format=telegram&protocol=http&limit=1')
        self.assertEqual(headers['X-Export-Skipped'], '1')
        self.assertEqual(body, formats.telegram_links([]).encode())
        _, body = self.get('/random?format=glider&freshness=expired')
        self.assertEqual(body, formats.glider([]).encode())

    def test_the_command_line_fails_when_no_found_proxy_fits(self):
        self.create('json')
        run = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'get', '--data', str(self.home), '--protocol', 'http',
                              '--format', 'telegram'], capture_output=True, encoding='utf-8', timeout=60)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(run.stdout, '# No usable SOCKS5 proxies.\n')
        self.assertIn('http × 1', run.stderr)

    def test_core_downloads_and_service_capabilities(self):
        route = self.routes['GET', '/v1/capabilities']
        self.assertEqual(route.operation, 'service.capabilities')
        caps = self.api.invoke(route.operation, SimpleNamespace())
        self.assertEqual(caps['formats'], ['json', 'txt', 'hostport'])
        self.assertEqual(query.FORMATS, ('json', 'txt', 'hostport'))
        for key, name in zip(programs.CORE_FORMAT_KEYS, ('ranked.json', 'proxies.txt', 'ranked.csv',
                                                         'proxy.pac', 'clash.yaml', 'singbox.json'), strict=True):
            with self.subTest(key=key):
                answer = self.create(key)
                self.assertEqual((answer['format'], answer['file']), (key, name))
                self.assertNotIn('program_export', answer)
                self.assertIn(name, answer['files'])
                self.assertEqual(self.download(answer)['data'], (Path(answer['directory']) / name).read_bytes())

    def test_tampered_generation_is_refused_for_program_download(self):
        answer = self.create('json')
        self.assertTrue(self.download(answer, 'xray.json')['data'])
        path = Path(answer['directory']) / 'ranked.json'
        path.chmod(0o600)
        path.write_text('[]', encoding='utf-8')
        with self.assertRaises(v1.ApiError) as caught:
            self.download(answer, 'xray.json')
        self.assertEqual((caught.exception.status, caught.exception.code), (404, 'E_STATE_NOT_FOUND'))

    def test_open_network_survives_in_the_generation_status(self):
        workbench = self.api.workbench()
        self.addCleanup(workbench.close)
        network = {'available': True}
        report = selection.export(workbench.conn, ws.profile_id(), self.home / 'exports',
                                  run_state={'open_network': network})
        status = json.loads((Path(report['directory']) / 'status.json').read_bytes())
        self.assertEqual(status['open_network'], network)

    def test_pinned_publication_admission_and_errors(self):
        self.assertEqual(self.publisher.program_export('unknown')[1][0], 404)
        self.assertEqual(self.publisher.program_export('squid')[1][0], 409)
        self.create('json')
        snapshot = self.publisher.snapshot()
        snapshot.status['published'] = False
        self.assertEqual(self.publisher.program_export('squid', snapshot)[1][0], 409)
        snapshot.status['published'] = True
        snapshot.rows[0]['valid_until'] = 1
        result, error = self.publisher.program_export('markdown', snapshot)
        self.assertIsNone(error)
        self.assertEqual(result.content, formats.markdown_table(snapshot.rows[1:]))
        self.assertEqual(result.total, 2)
        for row in snapshot.rows:
            row['valid_until'] = 1
        self.assertEqual(self.publisher.program_export('squid', snapshot)[1][0], 410)
        snapshot.status['exported'] = 0
        snapshot.rows = []
        result, error = self.publisher.program_export('squid', snapshot)
        self.assertIsNone(error)
        self.assertTrue(result.fail_closed)
        self.assertEqual(result.total, 0)
        snapshot.status['state'] = 'error'
        self.assertEqual(self.publisher.program_export('squid', snapshot)[1][0], 409)
