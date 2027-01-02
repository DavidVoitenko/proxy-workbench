"""What the container of the VPN says and does when something is wrong, without Docker."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.terminal import cli
from proxy_workbench.vpn import container


GATEWAY = {'PW_VPN_MODE': 'gateway'}
KEY = 'trojan://synthetic-key@server.example:443#Own'


@mock.patch('proxy_workbench.base.i18n.LANG', 'en')
class ContainerTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_no_name_of_a_site_is_asked_past_the_vpn(self):
        for value in ('system', '1.1.1.1, system'):
            with self.subTest(value), self.assertRaisesRegex(ValueError, 'PW_VPN_DNS'):
                container.gateway_settings({**GATEWAY, 'PW_VPN_DNS': value})
        self.assertEqual(container.gateway_settings({**GATEWAY, 'PW_VPN_DNS': '1.1.1.1'})['dns'], ('1.1.1.1',))

    def test_an_address_that_the_gateway_cannot_know_is_named(self):
        for name in ('PW_VPN_DEVICES', 'PW_VPN_DIRECT_DEVICES', 'PW_VPN_DIRECT_WHEN_DOWN', 'PW_VPN_KIDS'):
            out = io.StringIO()
            with self.subTest(name), redirect_stdout(out):
                container._tell_lists(container.gateway_settings({**GATEWAY, name: '192.168.1.50, fd00::50'}), ())
            self.assertRegex(out.getvalue(), r'(?m)^The gateway works only with IPv4 .*: fd00::50/128\. ')

    def test_a_typo_starts_no_second_vpn_beside_the_one_that_runs(self):
        core = self.data / 'run' / 'core'
        core.parent.mkdir()
        core.touch()
        err = io.StringIO()
        with mock.patch.object(container.sys, 'platform', 'linux'), redirect_stderr(err), \
                mock.patch.object(container.paths, 'default_data', return_value=self.data), \
                mock.patch.object(container, '_run_gateway', return_value=0) as started:
            self.assertEqual(container.main(GATEWAY, ['device']), 2)
            started.assert_not_called()
            self.assertIn('steps and devices', err.getvalue())
            self.assertTrue(core.exists())
            # The command of the image comes along where a page for containers changes only the entrypoint.
            self.assertEqual(container.main(GATEWAY, ['--help']), 0)
            started.assert_called_once()

    def test_working_folder_without_statvfs(self):
        core = self.data / 'run' / 'core'
        core.parent.mkdir()
        core.touch()
        with mock.patch.object(container, 'os', SimpleNamespace(environ={})):
            container.working_folder(self.data)
        self.assertFalse(core.parent.exists())

    def test_a_password_that_no_device_could_use_is_refused_before_anything_else(self):
        for password in ('', 'short11char', 'with a space 12', 'with-a-tab\t12', 'пароль-кириллицей', 'a' * 256):
            with self.subTest(password), self.assertRaisesRegex(ValueError, '12 to 255 Latin letters'):
                container.command({cli.PASSWORD: password}, 1)
        for password in ('a' * 12, 'a' * 255, "$'quoted'#12"):
            self.assertEqual(container.command({cli.PASSWORD: password}, 1)[0], 'up')

    def test_a_folder_of_somebody_else_is_not_called_a_wrong_key(self):
        denied = PermissionError(13, 'Permission denied')
        for env in ({'PW_VPN_KEY': KEY}, {'PW_VPN_STRANGERS': 'yes'}):
            with self.subTest(env), mock.patch.object(container.tempfile, 'TemporaryFile', side_effect=denied), \
                    self.assertRaises(ValueError) as caught:
                container._prepare(self.data, env)
            self.assertIn(f'cannot write to its data folder {self.data} (Permission denied)', str(caught.exception))
            self.assertNotIn('PW_VPN_KEY', str(caught.exception))
        for code, sentence in (('store_unwritable', 'could not be saved'), ('already_running', 'could not be saved'),
                               ('nothing_recognized', 'does not look like a key')):
            service = mock.Mock(act=lambda payload: dict(ok=False, code=code))
            with self.subTest(code), mock.patch.object(container, 'Service', return_value=service), \
                    self.assertRaisesRegex(ValueError, f'PW_VPN_KEY {sentence}.*{code}'):
                container._prepare(self.data, {'PW_VPN_KEY': KEY})

    def test_the_container_ends_during_the_download_of_the_core(self):
        """Docker waits 40 seconds and then kills."""
        stop, asked = threading.Event(), []

        def act(payload):
            asked.append(payload['action'])
            if payload['action'] == 'core.install':
                threading.Timer(.1, stop.set).start()
                return dict(ok=True, job='download')
            return dict(ok=True, core=dict(installed=False))

        ended = threading.Event()               # The download hangs.
        self.addCleanup(ended.set)
        jobs = SimpleNamespace(get=lambda ident: SimpleNamespace(state='running', code=None),
                               wait=lambda job, timeout: ended.wait(timeout))
        service = mock.Mock(act=act, jobs=jobs)
        answers = []
        with mock.patch.object(container, '_prepare', return_value=1), redirect_stdout(io.StringIO()):
            thread = threading.Thread(target=lambda: answers.append(container._run_gateway(
                self.data, {**GATEWAY, 'PW_VPN_KEY': KEY}, service_factory=lambda *_, **more: service,
                wall_factory=lambda *_: None, stop_event=stop, poll_interval=.02)), daemon=True)
            thread.start()
            thread.join(10)
        self.assertEqual(answers, [0])
        self.assertNotIn('start', asked)
        service.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
