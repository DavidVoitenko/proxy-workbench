"""Approval boundaries of the macOS request plan, without a core or a live exit."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import app_routes_cli as cli, app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


class MacPlan(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.profile, self.plan = self.home / 'workbench-apps.yaml', self.home / 'plan.json'
        self.profile.touch(mode=0o600)
        self.plan.touch(mode=0o600)
        self.uri = 'http://fixture:synthetic@127.0.0.1:19881'
        self.owner = parse_exit(self.uri, source=Source.OWNER_APPROVED)
        self.first = dict(app='curl', target='127.0.0.1', port=8443, path='/health')
        self.second = dict(app='nc', target='127.0.0.1', port=9443, path='/ready')
        self.save_profile(['curl', 'nc'])
        self.enterContext(patch.object(mac, 'sys')).platform = 'darwin'
        self.enterContext(patch.object(mac, 'os')).geteuid.return_value = 501
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))

    def save_profile(self, apps, **options):
        raw = routes.render([self.owner], apps, **options).to_bytes()
        self.profile.write_bytes(raw)
        self.approved = _digest(raw)
        self.doc = dict(profile_sha256=self.approved, requests=dict(first=self.first, second=self.second))
        self.save_plan()

    def save_plan(self, raw=None):
        raw = json.dumps(self.doc).encode() if raw is None else raw
        self.plan.write_bytes(raw)
        self.approved_plan = _digest(raw)

    def invoke(self, *extra, code=None, select=('first', 'second'), owner=True, credentials=True):
        args = ['run-mac-plan', '--profile', str(self.profile), '--sha256', self.approved.upper(),
                '--plan', str(self.plan), '--plan-sha256', self.approved_plan.upper(), '--data', str(self.home)]
        if owner:
            args.append('--confirm-owner')
        if credentials:
            args.append('--confirm-credentials')
        for name in select:
            args.extend(['--select', name])
        with patch.object(sys, 'stdin', io.StringIO(self.uri + '\n')), redirect_stdout(io.StringIO()) as output:
            status = cli.main([*args, *extra])
        report = json.loads(output.getvalue())
        self.assertEqual(status, 0 if report['ok'] else 2, report)
        if code:
            self.assertEqual(report, dict(ok=False, code=code))
        return report

    def test_require_explicit_selection_and_no_overrides(self):
        self.invoke(select=(), code='invalid_arguments')
        self.invoke(owner=False, code='invalid_arguments')
        self.invoke(credentials=False, code='confirmation_required')
        for option in ('--app', '--target', '--port', '--path', '--plan', '--plan-sha256', '--sha256', '--exec'):
            self.invoke(option, 'private', code='invalid_arguments')
        for names in (('first', 'first'), ('first', 'unknown'), ('*',), ('First',)):
            self.invoke(select=names, code='invalid_selection')
        with patch.object(mac, 'run_export', return_value=(200, b'body')) as run:
            self.assertEqual(self.invoke(select=('second',)), dict(ok=True, results=[
                dict(app='nc', status=200, bytes=4, body_sha256=_digest(b'body'))]))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[3:], ('nc', '127.0.0.1', 9443, '/ready'))

    def test_require_ordinary_macos_user_and_the_selected_system_binary(self):
        mac.sys.platform = 'linux'
        self.invoke(code='macos_user_required')
        mac.sys.platform = 'darwin'
        mac.os.geteuid.return_value = 0
        self.invoke(code='macos_user_required')
        mac.os.geteuid.return_value = 501

        def wrong_client(directory, listener, url, route, ca):
            route(None, None, Path('/usr/bin/nc'))

        with patch.object(mac, '_curl', side_effect=wrong_client), patch.object(mac, 'route_export') as relay:
            self.assertEqual(self.invoke(), dict(ok=False, code='unverified_client', failed_index=1, results=[]))
            relay.assert_not_called()

    def test_validate_even_the_last_record_before_any_launch(self):
        valid = self.plan.read_bytes()
        for bad in (b'', b'[' * 5000, b'{' + b' ' * 65536, b'{}', b'\xff', b'[]',
                    valid.replace(b'"second":', b'"first":'), valid.replace(b'"nc"', b'"nc", "app":"curl"'),
                    valid.replace(b'"second"', b'"../other"'), valid.replace(b'"requests"', b'"private"')):
            self.save_plan(bad)
            self.invoke(code='invalid_plan')
        for bad, code in ((dict(port=True), 'invalid_target'), (dict(port=65536), 'invalid_target'),
                          (dict(target='owner.invalid'), 'invalid_target'), (dict(path='/a/../b'), 'invalid_target'),
                          (dict(path='/x?key=private'), 'invalid_target'), (dict(path='//a'), 'invalid_target'),
                          (dict(app='/usr/bin/nc'), 'app_blocked'), (dict(app='NC'), 'app_blocked'),
                          (dict(proxy='private'), 'invalid_plan')):
            self.doc['requests']['second'] = {**self.second, **bad}
            self.save_plan()
            self.invoke(code=code, select=('first',))
        for size in (0, 17):
            self.doc['requests'] = {f'r{i}': self.first for i in range(size)}
            self.save_plan()
            self.invoke(code='invalid_plan')

    def test_bind_profile_exit_ca_and_plan_bytes(self):
        self.plan.write_bytes(self.plan.read_bytes() + b' ')
        self.invoke(code='plan_mismatch')
        self.doc['profile_sha256'] = '0' * 64
        self.save_plan()
        self.invoke(code='profile_mismatch')
        self.save_profile(['curl'], blocked_apps=['nc'])
        self.invoke(code='app_blocked')
        self.save_profile(['curl'])
        self.invoke(code='app_blocked')
        self.save_profile(['curl'], direct_apps=['nc'], confirm_direct=True)
        self.invoke(code='direct_unsupported')
        self.save_profile(['curl', 'nc'], include_credentials=True, confirm=True)
        self.invoke(code='invalid_profile')
        self.save_profile(['curl', 'nc'])
        self.invoke('--ca-file', 'private', code='invalid_plan')
        self.doc['ca_sha256'] = '0' * 64
        self.save_plan()
        self.invoke(code='invalid_plan')
        self.save_profile(['curl', 'nc'])
        self.uri = self.uri.replace('19881', '19882')
        self.invoke(code='invalid_profile')

    @unittest.skipUnless(os.name == 'posix', 'macOS CA snapshots use O_NOFOLLOW')
    def test_changes_between_launches_cancel_the_rest_without_echoing_private_fields(self):
        ca = self.home / 'service.pem'
        ca.write_bytes(b'local PEM fixture')
        args = ('--ca-file', str(ca))
        for file, code in ((self.plan, 'plan_mismatch'), (self.profile, 'profile_mismatch'), (ca, 'ca_mismatch')):
            self.save_profile(['curl', 'nc'])
            self.doc['ca_sha256'] = _digest(ca.read_bytes())
            self.save_plan()

            def finish_first(*args):
                file.write_bytes(file.read_bytes() + b' ')
                return 200, b'body'

            with patch.object(mac, '_curl', side_effect=finish_first) as first:
                self.assertEqual(self.invoke(*args), dict(
                    ok=False, code=code, failed_index=2,
                    results=[dict(app='curl', status=200, bytes=4, body_sha256=_digest(b'body'))]))
                first.assert_called_once()

    @unittest.skipUnless(os.name == 'posix', 'private file modes')
    def test_require_private_plan_without_links(self):
        self.plan.chmod(0o644)
        self.invoke(code='unsafe_permissions')
        link = self.home / 'linked'
        link.symlink_to(self.plan)
        self.plan = link
        self.invoke(code='unsafe_path')
