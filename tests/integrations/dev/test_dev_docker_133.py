"""Static client profile checks. No Docker socket, shell, or existing Docker home."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.dev import clients as dev_clients, docker as dev_docker, profile as dev_profile


def declaration():
    return {
        'networks': {'isolated': {'driver': 'bridge', 'internal': True}},
        'services': {
            'egress': {'image': 'proxy:local', 'networks': ['isolated'], 'expose': ['8899/tcp'],
                       'labels': {'proxy-workbench.local/docker-proxy': 'enabled'}},
            'job': {'image': 'job:local', 'networks': {'isolated': None}},
        },
    }


@unittest.skipUnless(os.name == 'posix', 'POSIX private profiles')
class DockerClientTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / 'home'
        self.home.mkdir()
        self.project = self.base / 'project'
        self.project.mkdir()
        self.source = self.project / 'compose.json'
        self.source.write_text(json.dumps(declaration()))
        self.profile = self.base / 'docker profile'
        self.options = dict(directory=self.profile, base_compose=self.source, port=8899,
                            service='egress', network='isolated', confirm=True)
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_GATEWAY_TOKEN='',
                                     DOCKER_CONFIG=str(self.home / 'custom')))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('unexpected lookup')))

    def cli(self, action, *options):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = dev_clients.main(['docker-' + action, '--directory', str(self.profile), '--json', *options])
        return code, output.getvalue(), error.getvalue()

    def test_create_check_and_rollback(self):
        base = ['--base-compose', str(self.source)]
        create = [*base, '--network', 'isolated', '--service', 'egress', '--port', '8899']
        self.assertNotEqual(self.cli('create', *create)[0], 0)
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.cli('create', *create, '--confirm')[0], 0)
        defaults = dict(httpProxy='http://egress:8899', httpsProxy='http://egress:8899',
                        noProxy='localhost,127.0.0.1,::1,egress')
        config = self.profile / 'config.json'
        self.assertEqual(json.loads(config.read_bytes()), {'proxies': {'default': defaults}})
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        status, out, err = self.cli('check', *base)
        self.assertEqual((status, err), (0, ''))
        self.assertEqual(json.loads(out)['effective'], defaults)
        for key in ('daemon_contacted', 'daemon_pull_configured', 'connectivity_verified'):
            self.assertFalse(json.loads(out)[key])
        doc = declaration()
        doc['services']['egress']['image'] = 'changed:local'
        self.source.write_text(json.dumps(doc))
        self.assertNotEqual(self.cli('check', *base)[0], 0)
        doc['networks']['isolated']['internal'] = False
        self.source.write_text(json.dumps(doc))
        self.assertNotEqual(self.cli('check', *base)[0], 0)
        rollback = ['--project', str(self.project)]
        self.assertNotEqual(self.cli('rollback', *rollback)[0], 0)
        self.assertTrue(config.exists())
        self.assertEqual(self.cli('rollback', *rollback, '--confirm')[0], 0)
        self.assertFalse(self.profile.exists())
        self.assertEqual(list(self.home.iterdir()), [])

    def test_refuse_addresses_composed_as_service_names(self):
        for service in ('127.0.0.1', 'localhost', '[::1]', '192.168.10.1', '0x7f000001',
                        'example.invalid', 'host.docker.internal', 'metadata', 'user:fixture@egress'):
            with self.subTest(service=service), self.assertRaises(ValueError):
                doc = declaration()
                doc['services'][service] = doc['services'].pop('egress')
                self.source.write_text(json.dumps(doc))
                dev_docker.manage('create', **{**self.options, 'service': service})
            self.assertFalse(self.profile.exists())

    def test_reject_ambiguous_networks_and_unapproved_services(self):
        for section, values in (
                ('bridge', {'internal': 1}), ('bridge', {'external': True}), ('bridge', {'driver': 'host'}),
                ('bridge', {'name': 'shared'}), ('proxy', {'labels': {}}), ('proxy', {'ports': ['8899']}),
                ('proxy', {'network_mode': 'host'}), ('proxy', {'networks': ['other']}),
                ('proxy', {'networks': ['isolated', 'shared']}), ('proxy', {'expose': ['8899/udp']}),
                ('job', {'networks': {'isolated': {'aliases': ['egress']}}}),
                ('job', {'extra_hosts': ['egress=192.168.10.1']})):
            with self.subTest(values=values), self.assertRaises(ValueError):
                doc = declaration()
                sections = dict(bridge=doc['networks']['isolated'], proxy=doc['services']['egress'],
                                job=doc['services']['job'])
                sections[section].update(values)
                self.source.write_text(json.dumps(doc))
                dev_docker.manage('create', **self.options)
            self.assertFalse(self.profile.exists())

    def test_do_not_adopt_existing_config_or_read_ambient_directories(self):
        for path in (self.home / '.docker', self.home / 'custom'):
            with self.assertRaises(ValueError):
                dev_docker.manage('create', **{**self.options, 'directory': path})
            self.assertFalse(path.exists())
        self.profile.mkdir()
        target = self.profile / 'config.json'
        target.write_text('unrelated')
        with self.assertRaises(FileExistsError):
            dev_docker.manage('create', **self.options)
        self.assertEqual(target.read_text(), 'unrelated')

    def test_reject_modified_or_linked_config_and_foreign_profile(self):
        dev_docker.manage('create', **self.options)
        with self.assertRaises(ValueError):
            dev_profile.manage('rollback', self.profile, self.project, confirm=True)
        config = self.profile / 'config.json'
        original = config.read_bytes()
        config.write_text('{"auths":{"fixture":"hidden-marker"}}')
        for action, args in [('check', ['--base-compose', str(self.source)]),
                             ('rollback', ['--project', str(self.project), '--confirm'])]:
            code, out, err = self.cli(action, *args)
            self.assertNotEqual(code, 0)
            self.assertNotIn('hidden-marker', out + err)
            self.assertTrue(config.exists())
        config.write_bytes(original)
        outside = self.home / 'keep'
        config.rename(outside)
        config.symlink_to(outside)
        with self.assertRaises((ValueError, OSError)):
            dev_docker.manage('rollback', self.profile, project=self.project, confirm=True)
        self.assertEqual(outside.read_bytes(), original)
