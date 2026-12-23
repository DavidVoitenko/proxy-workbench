"""One offline country review. All publishers, DNS inputs and plans are synthetic."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.network.dns import lab_profile as dns_lab_profile
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.sites.regions import presets
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from proxy_workbench.delivery.pipx_update import _json, _sha
from tests.sites.regions import test_region240 as prior, test_region_presets137 as module
from tests.network.corporate.test_corporate_ca import issue, pem


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class CountryPlan(unittest.TestCase):
    release = prior.RegionalMirrors.release
    catalog = prior.RegionalMirrors.catalog
    cli = prior.RegionalMirrors.cli
    prepare = prior.RegionalMirrors.prepare

    def setUp(self):
        prior.RegionalMirrors.setUp(self)  # includes the offline guard and disposable asset pins
        self.operator = self.data / 'region-publisher.pub'
        self.operator.write_text(self.key)
        self.device = self.source / 'device.yaml'
        self.selection = self.source / 'gateway.json'
        self.ca = self.source / 'lab-ca.pem'
        self.ca.write_bytes(pem(issue('Ephemeral test CA')))
        for code in ('DE', 'NL'):
            self.countries[code]['dns_lab'] = dict(profile='office', transport='dot')
        self.install(7)
        self.command[1] = 'prepare'
        self.profile()

    def install(self, revision):
        release = self.release(revision, countries=self.countries)
        presets.install(self.data, release, self.key, confirmed=True)
        self.digest = _sha(release.read_bytes())
        self.revision = str(revision)

    def profile(self, *, credentials=False, transport='dot'):
        account = personal.parse_entry('http://test:local-test-secret@private.invalid:8080')
        node = vpn_exits.Exit(account, vpn_exits.Source.OWNER_APPROVED)
        self.device.write_bytes(vpn_devices.render_clash(
            [node], include_credentials=credentials, confirm=credentials).to_bytes())
        self.device.chmod(0o600)
        selection = dns_lab_profile._selection('127.0.0.1:8853', transport, _sha(self.device.read_bytes()),
                                               dns_lab_profile._pin(self.ca))
        self.binding = selection['binding_sha256']
        self.selection.write_bytes(_json(selection))
        self.selection.chmod(0o600)
        self.args = [*self.de, '--revision', self.revision, '--sha256', self.digest, '--local-profile',
                     'office', str(self.device), str(self.selection), self.binding, '--ca-file', str(self.ca)]

    def confirm(self):
        return [*self.args, '--confirm-plan', self.cli(*self.args)['preview_sha256']]

    def test_one_review_returns_options_checks_dns_and_only_replaces_mirror_order(self):
        def snapshot():
            return {p: (p.stat().st_ino, p.read_bytes()) for p in self.root.rglob('*') if p.is_file()}

        before = snapshot()
        with patch('socket.socket', side_effect=AssertionError), patch('socket.getaddrinfo', side_effect=AssertionError):
            preview = self.cli(*self.args)
            self.assertEqual(preview['status'], 'preview')
            self.assertEqual(snapshot(), before)
            self.assertEqual(preview['country'], 'DE')
            self.assertEqual(preview['warning'], 'Проверьте.')
            self.assertEqual(preview['revision'], 7)
            self.assertEqual(preview['release_sha256'], self.digest)
            self.assertEqual(preview['options'], self.countries['DE']['options'])
            self.assertEqual(preview['dns_lab'], self.countries['DE']['dns_lab'])
            self.assertEqual(preview['previous_mirrors'], self.plan['mirrors'])
            self.assertEqual(preview['plan'], dict(self.plan, mirrors=self.mirrors))
            self.assertEqual(preview['effects'], dict(check='return_options_only', dns_lab='verify_binding_only',
                                                      asset_mirrors='replace_all', network='none'))
            approved = [*self.args, '--confirm-plan', preview.pop('preview_sha256')]
            self.assertEqual(self.cli(*approved), dict(preview, status='applied'))
            self.cli(*approved, error='plan_changed')
            self.assertEqual(self.cli(*self.confirm())['status'], 'unchanged')
        after = snapshot()
        self.assertEqual(json.loads(after.pop(self.path)[1]), preview['plan'])
        before.pop(self.path)
        self.assertEqual(after, before)
        self.assertEqual(self.prepare()['plan']['assets']['mirrors'], self.mirrors)

    def test_approval_cannot_cross_country_publisher_command_or_language(self):
        approved = self.confirm()
        for old, new, error in (('de', 'NL', 'plan_changed'), ('ru', 'en', 'plan_changed'),
                                ('7', '6', 'revision_changed'), (self.digest, 'c'*64, 'release_digest_mismatch'),
                                ('office', 'branch', 'dns_profile_unapproved'),
                                (self.binding, 'd'*64, 'lab_binding_mismatch')):
            self.cli(*(new if arg == old else arg for arg in approved), error=error)
        self.command[1] = 'asset-mirrors'
        mirror = self.cli(*self.de)
        self.cli(*self.de, '--confirm-mirrors', approved[-1], error='plan_changed')
        self.command[1] = 'prepare'
        self.cli(*approved[:-1], mirror['preview_sha256'], error='plan_changed')
        self.publisher.write_text(self.key)
        self.cli(*approved, error='publisher_keys_must_differ')
        self.publisher.write_text(self.public.hex())
        self.operator.write_text(self.public.hex())
        self.cli(*approved, error='invalid_publisher')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_two_processes_can_review_and_confirm_a_doh_selection(self):
        self.countries['DE']['dns_lab']['transport'] = 'doh'
        self.install(8)
        self.profile(transport='doh')
        cli = module.RegionalPresetTests.cli
        args = ('prepare', '--data', self.data, '--country', 'DE', *self.args[len(self.de):])
        preview = cli(self, *args)
        self.assertEqual(preview['warning'], 'Review.')
        self.assertEqual(preview['dns_lab']['transport'], 'doh')
        self.assertEqual(cli(self, *args, '--confirm-plan', preview['preview_sha256'])['status'], 'applied')
        self.assertEqual(json.loads(self.path.read_bytes())['mirrors'], self.mirrors)

    def test_missing_or_unapproved_component_stops_the_whole_command(self):
        self.profile(transport='doh')
        self.cli(*self.args, error='dns_transport_mismatch')
        self.profile()
        for extra in (['--country', 'NL'], ['--public-key', self.key], ['--sha256', self.digest],
                      ['--revision', '7'], self.args[8:13], ['--ca-file', str(self.ca)],
                      ['--allow-download'], ['--confirm'], ['--confirm-plan', 'a', '--confirm-plan', 'b']):
            self.cli(*self.args, *extra, error='invalid_arguments')
        for revision, field, error in ((8, 'dns_lab', 'dns_reference_unavailable'),
                                       (9, 'asset_mirrors', 'asset_mirrors_unavailable')):
            del self.countries['DE'][field]
            self.install(revision)
            self.profile()
            self.cli(*self.args, error=error)
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_private_login_requires_consent_and_no_local_details_are_printed(self):
        self.profile(credentials=True)
        self.cli(*self.args, error='credentials_confirmation_required')
        self.args.append('--confirm-credentials')
        for result in (self.cli(*self.args), self.cli(*self.confirm())):
            for marker in ('private.invalid', '127.0.0.1', 'local-test-secret', self.binding,
                           'BEGIN CERTIFICATE', _sha(self.ca.read_bytes())):
                self.assertNotIn(marker, json.dumps(result))

    def test_every_input_is_rechecked_even_after_an_identical_replacement(self):
        for path in (self.device, self.ca, self.selection, self.publisher, self.operator, self.path,
                     presets._latest(self.data / 'region-presets')):
            with self.subTest(name=path.name):
                args = self.confirm()
                replacement = self.root / 'new'
                replacement.write_bytes(path.read_bytes())
                replacement.chmod(0o600)
                replacement.replace(path)
                self.cli(*args, error='plan_changed')
        args = self.confirm()
        self.install(8)
        self.cli(*args, error='release_digest_mismatch')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_late_dns_edit_expiry_or_failed_commit_does_not_publish(self):
        write = corporate_bundle._write

        def staged_edit(*params):
            write(*params)
            self.selection.write_bytes(self.selection.read_bytes() + b' ')

        args = self.confirm()
        with patch.object(corporate_bundle, '_write', side_effect=staged_edit):
            self.cli(*args, error='plan_changed')
        args = self.confirm()
        with patch.object(presets, '_clock', side_effect=[self.now, self.now, self.now + 600]):
            self.cli(*args, error='expired')
        with patch.object(os, 'replace', side_effect=OSError):
            self.cli(*args, error='storage_error')
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(list(self.data.glob('.pwb-*')))
