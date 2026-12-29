"""Install a local archive into a disposable Supervisor layout and exercise its Ingress."""
from contextlib import closing, ExitStack
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urljoin
from zipfile import ZipFile

from proxy_workbench.web.api import server as api
from proxy_workbench.workspace import yaml as workspace_yaml
from tests.proxies.export import test_home_assistant135 as fixtures, test_home_assistant153 as addon


LOCAL = fixtures.LOCAL
PREFIX = '/api/hassio_ingress/session-marker_9'
SLUG = 'proxy_workbench'


class Supervisor(BaseHTTPRequestHandler):
    """Only the reverse proxy. No container or authentication emulation."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.path.startswith(PREFIX + '/'):
            self.send_error(404)
            return
        path = self.path.removeprefix(PREFIX) if self.server.strip else self.path
        with closing(http.client.HTTPConnection(*self.server.panel.server_address, timeout=5)) as client:
            client.request('GET', path, headers={'X-Ingress-Path': PREFIX, 'Cookie': 'private-marker'})
            with client.getresponse() as response:
                self.send_response(response.status)
                for name in ('Content-Type', 'Content-Length', 'Cache-Control', 'Referrer-Policy'):
                    if name in response.headers:
                        self.send_header(name, response.headers[name])
                self.end_headers()
                self.wfile.write(response.read())


class Installation(unittest.TestCase):
    publish = addon.Addon.publish

    def setUp(self):
        fixtures.HomeAssistantPanel.setUp(self)
        self.source = self.home / 'source'
        shutil.copytree(fixtures.APP.parent, self.source, ignore=shutil.ignore_patterns('__pycache__'))
        self.apps = self.home / 'local_apps'
        self.app = self.apps / SLUG
        self.config = self.home / 'app_configs' / ('local_' + SLUG)
        self.config.mkdir(parents=True)
        self.data = self.home / 'data'
        self.data.mkdir()
        self.root = self.home / 'workbench'
        self.root.mkdir()

    def package(self, *args, succeeds=True):
        result = subprocess.run([sys.executable, str(self.source / 'package.py'), *args],
                                capture_output=True, text=True, cwd=self.home, timeout=10)
        if not succeeds:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        digest, name = result.stdout.strip().split('  ', 1)
        path = Path(name)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        return path

    def test_release_files_only_and_explicit_events_profile(self):
        source = self.source / SLUG
        for name in ('workbench.key', 'watch.json', 'snapshot.json', 'translations/extra.yaml'):
            (source / name).write_text('private-marker')
        base = self.package()
        self.package(succeeds=False)
        again = self.package('--output-dir', str(self.data))
        self.assertEqual(base.read_bytes(), again.read_bytes())
        expected = ('en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh-Hans', 'zh-Hant',
                    'ja', 'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my')
        for archive, events in ((base, False), (self.package('--events'), True)):
            with ZipFile(archive) as release:
                self.assertEqual(set(release.namelist()), {SLUG + '/' + name for name in (
                    '.dockerignore', 'Dockerfile', 'panel.py', 'config.yaml', 'LICENSE', 'CHANGELOG.md',
                    'DOCS.md', 'README.md', *(f'translations/{lang}.yaml' for lang in expected))})
                config = workspace_yaml.loads_yaml(release.read(SLUG + '/config.yaml').decode())
                self.assertEqual(config['slug'], SLUG)
                self.assertEqual(config['url'], 'https://github.com/DavidVoitenko/proxy-workbench')
                self.assertIn(config['version'], archive.name)
                self.assertEqual(config.get('homeassistant_api', False), events)
                self.assertEqual(config['boot'] == 'auto', events)
                self.assertEqual(config.get('environment', {}).get('WORKBENCH_CORE_EVENTS') == '1', events)
                self.assertTrue(config['ingress'] and config['panel_admin'])
                self.assertFalse(set(config) & {'ports', 'host_network', 'privileged', 'hassio_api'})
                for name in release.namelist():
                    self.assertNotIn(b'private-marker', release.read(name))
        (source / 'panel.py').rename(source / 'panel.orig')
        (source / 'panel.py').symlink_to('workbench.key')
        self.package('--output-dir', str(self.root), succeeds=False)
        self.assertFalse(list(self.root.iterdir()))

    def test_translations_are_packaged_and_name_every_option(self):
        source = self.source / SLUG
        options = set(workspace_yaml.loads_yaml((source / 'config.yaml').read_text(encoding='utf-8'))['schema'])
        expected_langs = {'en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh-Hans', 'zh-Hant',
                          'ja', 'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my'}
        files = sorted((source / 'translations').iterdir())
        self.assertEqual({path.stem for path in files}, expected_langs)
        with ZipFile(self.package()) as release:
            self.assertEqual({f'{SLUG}/translations/{path.name}' for path in files},
                             {name for name in release.namelist() if '/translations/' in name})
        english = workspace_yaml.loads_yaml((source / 'translations' / 'en.yaml').read_text(encoding='utf-8'))['configuration']
        for path in files:
            with self.subTest(path.name):
                translation = workspace_yaml.loads_yaml(path.read_text(encoding='utf-8'))
                self.assertEqual(set(translation), {'configuration'})
                self.assertEqual(set(translation['configuration']), options)
                for text in translation['configuration'].values():
                    self.assertEqual(set(text), {'name', 'description'})
                    self.assertTrue(all(isinstance(value, str) and value.strip() for value in text.values()))
                if path.stem != 'en':
                    for field in ('workbench_ipv4', 'port', 'minimum'):
                        self.assertNotEqual(translation['configuration'][field]['description'],
                                            english[field]['description'])

    def backend(self, port=0):
        service = api.make_api_server(self.root, host=LOCAL, port=port, token=fixtures.KEY)
        service.socket = self.tls.wrap_socket(service.socket, server_side=True)
        return addon.running(service)

    def visit(self, path, status=200):
        with closing(http.client.HTTPConnection(*self.supervisor.server_address, timeout=5)) as client:
            client.request('GET', path)
            with client.getresponse() as response:
                self.assertEqual(response.status, status)
                if status == 200:
                    self.assertEqual(response.headers['Cache-Control'], 'no-store')
                    self.assertEqual(response.headers['Referrer-Policy'], 'no-referrer')
                html = response.read().decode()
                for sensitive in ('marker', fixtures.HOST, fixtures.KEY, PREFIX):
                    self.assertNotIn(sensitive, html)
                return html

    def test_update_ingress_source_and_recovery(self):
        self.publish(2)
        active = self.enterContext(ExitStack())
        with self.backend() as backend:
            port = backend.server_port
            for name in ('workbench.key', 'workbench-ca.pem'):
                shutil.copyfile(self.home / name, self.config / name)
            options = dict(workbench_ipv4=fixtures.HOST, port=port, minimum=4)
            (self.data / 'options.json').write_text(json.dumps(options))
            # Existing local app. Replace only the sources and preserve both mounts.
            self.app.mkdir(parents=True)
            (self.app / 'config.yaml').write_text('slug: proxy_workbench\nversion: "0.4.0"\n')
            self.app.rename(self.home / 'backup')
            with ZipFile(self.package()) as release:
                release.extractall(self.apps)
            manifest = workspace_yaml.loads_yaml((self.app / 'config.yaml').read_text())
            self.assertEqual(manifest['slug'], SLUG)
            self.assertGreater(tuple(map(int, manifest['version'].split('.'))), (0, 4, 0))
            spec = importlib.util.spec_from_file_location('installed_panel', self.app / 'panel.py')
            panel = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(panel)
            self.assertEqual(manifest['ingress_port'], panel.INGRESS_PORT)
            self.assertIn('COPY panel.py /opt/proxy_workbench/panel.py', (self.app / 'Dockerfile').read_text())
            service = active.enter_context(panel.application(self.data, self.config, (LOCAL, 0)))
            active.enter_context(addon.running(service))
            self.supervisor = active.enter_context(addon.running(HTTPServer((LOCAL, 0), Supervisor)))
            self.supervisor.panel = service
            self.supervisor.strip = True
            with closing(http.client.HTTPConnection(*service.server_address, timeout=5)) as direct:
                direct.request('GET', PREFIX + '/', headers={'X-Ingress-Path': PREFIX,
                               'X-Forwarded-For': panel.SUPERVISOR, 'X-Real-IP': panel.SUPERVISOR})
                with self.assertRaises((ConnectionError, http.client.RemoteDisconnected)):
                    direct.getresponse()
            self.assertIsNone(service.summary)
            # Map only the two trusted IPv4 peers to isolated test listeners.
            active.enter_context(patch.object(panel, 'SUPERVISOR', LOCAL))
            tls_init = http.client.HTTPSConnection.__init__

            def loopback(connection, host, *args, **kwargs):
                self.assertEqual(host, fixtures.HOST)
                tls_init(connection, LOCAL, *args, **kwargs)

            active.enter_context(patch.object(http.client.HTTPSConnection, '__init__', loopback))
            for bad in (['//example.invalid'], [PREFIX + '/../'], [PREFIX, PREFIX], [PREFIX + '?x=1']):
                with closing(http.client.HTTPConnection(*service.server_address, timeout=5)) as direct:
                    direct.putrequest('GET', '/')
                    for value in bad:
                        direct.putheader('X-Ingress-Path', value)
                    direct.endheaders()
                    with direct.getresponse() as response:
                        self.assertEqual(response.status, 404)
                        self.assertFalse(response.read())
            self.assertIsNone(service.summary)
            self.visit(PREFIX + '/?retry=1&address=x', 404)
            first = self.visit(PREFIX + '/')
            self.assertIn('Доступно сейчас</dt><dd>2', first)
            self.assertIn('Не хватает</dt><dd>2', first)
            self.supervisor.strip = False
            self.assertEqual(first, self.visit(PREFIX + '/'))
            stamp = service.stamp
        # Advance only the overview cache deadline, without waiting for the browser timer.
        service.refresh_at = 0
        down = self.visit(PREFIX + '/')
        self.assertIn('Сервис недоступен', down)
        self.assertIn('Последний успешный ответ API после запуска · ' + stamp, down)
        self.assertNotIn('Доступно сейчас', down)
        self.assertIn('http-equiv="refresh" content="30"', down)
        link, = re.findall(r'href="([^"]+)"', down)
        retry = urljoin(PREFIX + '/', link)
        self.assertEqual(retry, PREFIX + '/?retry=1')
        self.publish(5)
        self.enterContext(self.backend(port))
        self.assertEqual(self.visit(PREFIX + '/'), down)
        self.supervisor.strip = True
        recovered = self.visit(retry)
        self.assertIn('Доступно сейчас</dt><dd>5', recovered)
        self.assertNotIn('Проверить API снова', recovered)
        self.assertEqual(recovered, self.visit(retry))

    def test_home_assistant_guides_have_three_steps_and_use_local_apps(self):
        repo = Path(__file__).resolve().parents[2]
        cases = (
            (repo / 'docs/automation/home-assistant.md', '## Installation'),
            (repo / 'docs/automation/home-assistant.ru.md', '## Установка'),
            (repo / 'docs/start/home-assistant-vpn.md', '## Install locally'),
            (repo / 'docs/start/home-assistant-vpn.ru.md', '## Установка дома'),
        )
        for path, heading in cases:
            with self.subTest(guide=path.name):
                text = path.read_text(encoding='utf-8')
                self.assertEqual(text.count(heading + '\n'), 1)
                section = text.split(heading + '\n', 1)[1].split('\n## ', 1)[0]
                self.assertEqual(re.findall(r'^(\d+)\. ', section, re.M), ['1', '2', '3'])
                self.assertIn('local_apps', section)
