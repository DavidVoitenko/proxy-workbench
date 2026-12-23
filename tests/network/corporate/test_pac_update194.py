"""Public PAC update workflow with a synthetic HTTPS response and private profile."""
import hashlib
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch, pac_port as corporate_pac_port
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network

URL = 'https://pac.corp.example/private/file.pac'
PROXY = 'https://proxy.corp.example:8443'
FIRST, SECOND = 'one.team.example', 'two.team.example'
OLD = (b'function FindProxyForURL(url,host){\n'
       b' if(host === "one.team.example") return "HTTPS proxy.corp.example:8443";\n}')
NEW = (b'\xef\xbb\xbffunction FindProxyForURL(url,host){\r\n\r\n'
       b' if(dnsDomainIs(host,".team.example")) return "HTTPS proxy.corp.example:8443";\r\n}')


def pin(raw):
    return hashlib.sha256(raw).hexdigest()


class PersonalUpdate(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.get = self.enterContext(patch.object(corporate_pac_fetch, 'download', return_value=NEW))
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.data / 'corporate-pac' / 'proxy.pac'
        self.path.parent.mkdir(mode=0o700)
        self.path.write_bytes(OLD)
        self.path.chmod(0o600)
        self.base = ['pac-review', '--personal-pac', str(self.data), '--expect-pac-sha256', pin(OLD),
                     '--pac-url', URL, '--confirm-pac-url', URL, '--confirm-sha256', pin(NEW),
                     '--approved-proxy', PROXY, '--confirm-owned-host', FIRST, '--confirm-owned-host', SECOND]

    def cli(self, code, args=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            rc = __main__.main(self.base if args is None else args)
        self.assertEqual(err.getvalue(), '')
        for marker in ('corp.example', 'team.example', '/private/', str(self.data), 'FindProxyForURL', 'secret'):
            self.assertNotIn(marker, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['code'], code)
        self.assertEqual(report['applied'], code == 'pac_updated')
        self.assertEqual(rc, 0 if code in ('pac_updated', 'pac_update_preview', 'pac_unchanged') else 1)
        return report

    def confirmed(self):
        preview = self.cli('pac_update_preview')
        self.get.reset_mock()
        return [*self.base, '--confirm-update-sha256', preview['update_sha256']]

    def test_only_confirmed_update_installs_exact_bytes_without_extending_gateway_scope(self):
        review = self.cli('pac_update_preview')
        self.get.assert_called_once_with('pac.corp.example', '/private/file.pac', limit=65536)
        self.assertEqual(review['summary'], {'total': 2, 'unchanged': 1, 'newly_allowed': 1,
                                             'newly_blocked': 0, 'blocked': 0})
        self.assertEqual(review['rows'][0], {'position': 1, 'previous_rule_line': 2, 'rule_line': 3,
                                             'change': 'unchanged', 'action': 'allow'})
        self.assertIsNone(review['rows'][1]['previous_rule_line'])
        self.assertEqual(self.path.read_bytes(), OLD)
        self.assertFalse((self.data / 'gui-instance.lock').exists())
        args = [*self.base, '--confirm-update-sha256', review['update_sha256']]
        self.cli('pac_updated', args)
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(self.path.read_bytes(), NEW)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.cli('pac_pin_mismatch', args)['source'], 'previous_pac')
        self.assertEqual(self.get.call_count, 2)
        # A follow-up personal session must still explicitly name each service.
        options = SimpleNamespace(pac=[self.path], approved_proxy=[PROXY], confirm_sha256=[pin(NEW)],
                                  confirm_owned_host=[FIRST], seconds=90)
        grant = corporate_pac_port._DesktopGrant(options, {'id': 'sample', 'revision': 1, 'proxy': PROXY},
                                                 SimpleNamespace(unlock_id='sample'), threading.Event())
        grant.active = True
        self.assertEqual(grant.hosts, {FIRST})
        self.assertFalse(grant.allows_http(SECOND + ':443', [], SECOND, 443, 443))

    def test_loss_of_route_blocks_install_and_unchanged_file_needs_no_write(self):
        self.get.return_value = OLD
        args = [pin(OLD) if a == pin(NEW) else a for a in self.base]
        result = self.cli('pac_unchanged', args[:-2])
        self.assertNotIn('update_sha256', result)
        self.get.return_value = OLD.replace(b'one.', b'two.')
        args[args.index('--confirm-sha256') + 1] = pin(self.get.return_value)
        result = self.cli('pac_update_blocked', args)
        self.assertEqual(result['summary']['newly_blocked'], 1)
        self.assertEqual(result['rows'][0]['action'], 'block')
        self.assertNotIn('update_sha256', result)
        self.assertEqual(self.path.read_bytes(), OLD)

    def test_changed_review_inputs_refused_before_download(self):
        args = self.confirmed()
        for old, new in ((FIRST, 'three.team.example'), (URL, URL + '2'), (pin(NEW), 'a' * 64)):
            self.cli('pac_update_mismatch', [new if item == old else item for item in args])
        self.cli('pac_update_mismatch', args[:-6] + args[-4:-2] + args[-6:-4] + args[-2:])
        with exclusive_lock(self.data / 'gui-instance.lock'):
            self.cli('gui_or_manager_busy', args)
        self.path.rename(self.path.with_suffix('.previous'))
        self.path.write_bytes(OLD)
        self.path.chmod(0o600)
        self.cli('pac_update_mismatch', args)
        self.get.assert_not_called()

    def test_local_preconditions_and_incompatible_arguments(self):
        for old, new, code in ((FIRST, '*.team.example', 'unsupported_destination_name'),
                               (FIRST, '127.0.0.1', 'unsupported_destination_name'),
                               (pin(OLD), '0' * 64, 'pac_pin_mismatch'),
                               (PROXY, 'http://user:secret@host.example:8080', 'invalid_approved_proxy'),
                               (URL, 'http://pac.example/p', 'invalid_pac_url'),
                               (str(self.data), '.', 'local_data_required')):
            self.cli(code, [new if a == old else a for a in self.base])
        for extra in (['--check-status'], ['--reveal-proxy'], ['--approved-proxy', PROXY],
                      ['--confirm-owned-host', FIRST], ['--url', URL], ['--previous-pac', 'secret']):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                __main__.main(self.base + extra)
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('secret', err.getvalue())
        if os.name == 'posix':
            self.path.chmod(0o644)
            self.cli('private_pac_required')
            self.path.chmod(0o600)
            other = self.path.rename(self.path.with_suffix('.previous'))
            self.path.symlink_to(other)
            self.cli('private_pac_required')
        self.get.assert_not_called()

    def test_whole_program_must_stay_on_the_same_proxy_and_use_host_only(self):
        for extra, code in ((b'if(false) return "DIRECT";', 'direct_not_allowed'),
                            (b'return "HTTPS other.example:443";', 'proxy_not_approved'),
                            (b'if(url==="x") return "HTTPS proxy.corp.example:8443";', 'pac_url_condition_forbidden'),
                            (b'if(isResolvable(host)) return "HTTPS proxy.corp.example:8443";', 'unsupported_function')):
            raw = NEW[:-1] + extra + b'}'
            self.get.return_value = raw
            self.cli(code, [pin(raw) if a == pin(NEW) else a for a in self.base])
        self.assertEqual(self.path.read_bytes(), OLD)

    def test_concurrent_file_change_during_staging_cannot_be_overwritten(self):
        args = self.confirmed()
        write = corporate_bundle._write

        def edit(*options):
            write(*options)
            self.path.write_bytes(OLD + b' ')

        with patch.object(corporate_bundle, '_write', side_effect=edit):
            self.cli('pac_changed', args)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), OLD + b' ')

    def test_failed_or_changed_get_and_failed_replace_keep_previous_policy(self):
        args = self.confirmed()
        self.get.side_effect = corporate_pac_fetch.DownloadError('pac_download_failed')
        self.cli('pac_download_failed', args)
        self.get.side_effect = None
        self.get.return_value = NEW + b' '
        self.cli('pac_pin_mismatch', args)
        self.get.return_value = NEW
        for operation in ('fsync', 'replace'):
            with patch.object(os, operation, side_effect=OSError('secret')):
                self.cli('pac_update_failed', args)
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])
            self.assertEqual(self.path.read_bytes(), OLD)

        def concurrent_edit(*args, **kwargs):
            self.path.write_bytes(OLD + b' ')
            return NEW

        self.get.side_effect = concurrent_edit
        self.cli('pac_changed', args)
        self.assertEqual(self.path.read_bytes(), OLD + b' ')
