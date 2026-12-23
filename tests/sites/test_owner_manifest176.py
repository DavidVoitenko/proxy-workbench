"""Portable owner HAR manifests through the ordinary CLI, with networking disabled."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_cli as cli
from tests.sites import test_replay_series167 as replay
from tests.sites.test_archive232 import diagnostic
from tests.sites.test_har234 import FIRST, digest
from tests.sites.test_har240 import PLAIN, selection


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class SavedSeries(unittest.TestCase):
    save = replay.ReplaySeries.save
    store = replay.ReplaySeries.store
    invoke = replay.ReplaySeries.invoke

    def setUp(self):
        replay.ReplaySeries.setUp(self)
        self.file = self.home / 'PRIVATE-series.json'
        self.rows = [self.store(name + '.har', data) for name, data in (
            ('z', selection()), ('outage', diagnostic(2, 503)), ('a', selection(PLAIN, plain=True)))]

    def create(self, rows=None, path=None):
        rows = self.rows if rows is None else rows
        return [*replay.ReplaySeries.command(rows)[:-2], '--save-manifest', path or self.file]

    def reopen(self, approved, path=None):
        return ['--replay-manifest', path or self.file, approved, '--replay-all', '--confirm-replay']

    def test_move_directory_and_repeat_exact_scenario(self):
        expected = self.invoke(0, *replay.ReplaySeries.command(self.rows))
        with patch.object(httpx, 'MockTransport') as build:
            info = self.invoke(0, *self.create())
            build.assert_not_called()
        raw = self.file.read_text()
        approved = digest(raw)
        self.assertEqual(info, dict(kind='owner_replay_manifest', entries=3, manifest_sha256=approved))
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.file.stat().st_nlink, 1)
        self.assertEqual(json.loads(raw), dict(schema=1, kind='owner_replay_manifest', entries=[
            dict(name_sha256=digest(path.name), har_sha256=sha, format=fmt, body_sha256=pin)
            for path, sha, fmt, pin in self.rows]))
        for secret in ('PRIVATE', str(self.home), 'owner.invalid', 'headers', 'url', 'cookie', FIRST, PLAIN):
            self.assertNotIn(secret, raw)
        self.invoke(2, *self.create(list(reversed(self.rows))))
        self.assertEqual(self.file.read_text(), raw)

        moved = self.home / 'moved'
        moved.mkdir(mode=0o700)
        for path in [self.file, *(row[0] for row in reversed(self.rows))]:
            path.rename(moved / path.name)
        os.mkfifo(moved / 'unselected.har')
        before = list(moved.iterdir())
        for _ in range(2):
            self.assertEqual(self.invoke(0, *self.reopen(approved, moved / self.file.name)), expected)
        self.assertCountEqual(before, moved.iterdir())
        self.assertEqual([x['change'] for x in expected['entries']], ['initial', 'failed', 'recovered'])

    def test_bad_selection_never_publishes(self):
        first, outage, last = self.rows
        bad = self.store('bad.har', selection('{"ok":true,"secret":"PRIVATE"}'))
        duplicate = self.store('dupe.har', selection())
        earlier = self.store('earlier.har', diagnostic(1, 404))
        other = self.store('other.har', diagnostic(3, 404, scope='d' * 64))
        elsewhere = self.home / 'elsewhere'
        elsewhere.mkdir(mode=0o700)
        outside = elsewhere / last[0].name
        outside.write_bytes(last[0].read_bytes())
        outside.chmod(0o600)
        with patch.object(cli.web_bot_keys, '_publish') as publish:
            for rows in ([first], [first] * 33, [first, duplicate], [first, bad], [first, outage, earlier],
                         [outage, last, other], [first, (outside, *last[1:])],
                         [first, (*last[:3], digest(FIRST))], [first, (*last[:2], 'json', last[-1])],
                         [first, (*outage[:3], digest(FIRST))], [first, (last[0], 'b' * 64, *last[2:])]):
                self.invoke(2, *self.create(rows))
            for path in ['../PRIVATE-a.har', 'https://owner.invalid/a.har', '*.har', '$HOME/a.har',
                         self.home / 'foo' / '..' / last[0].name, self.home / 'PRIVATE-?.har']:
                self.invoke(2, *self.create([first, (path, *last[1:])]))
            publish.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_missing_renamed_modified_or_reordered_files_stop_before_replay(self):
        approved = self.invoke(0, *self.create())['manifest_sha256']
        raw = self.file.read_text()
        document = json.loads(raw)
        first, _, last = [row[0] for row in self.rows]
        with patch.object(httpx, 'MockTransport') as build:
            with patch.object(os, 'scandir') as scan:
                for wrong in ('', '0' * 64, approved.upper(), approved + '0'):
                    self.invoke(2, *self.reopen(wrong))
                for entries in [document['entries'][:-1], list(reversed(document['entries']))]:
                    self.file.write_text(json.dumps(dict(document, entries=entries)))
                    self.invoke(2, *self.reopen(approved))
                scan.assert_not_called()
            self.file.write_text(raw)
            temp = last.rename(self.home / 'renamed.har')
            self.invoke(2, *self.reopen(approved))
            last.write_bytes(first.read_bytes())
            last.chmod(0o600)
            self.invoke(2, *self.reopen(approved))
            last.write_bytes(b' ' * 4097)
            self.invoke(2, *self.reopen(approved))
            last.unlink()
            temp.unlink()
            self.invoke(2, *self.reopen(approved))
            build.assert_not_called()

    def test_schema_format_and_pins_still_checked_with_matching_manifest_digest(self):
        self.invoke(0, *self.create())
        raw = self.file.read_text()
        doc = json.loads(raw)
        first, outage, last = doc['entries']
        invalid = [raw.replace('"schema":1', '"schema":1,"schema":1'), raw + ' ' * 12288,
                   json.dumps(dict(doc, schema=True)), json.dumps(dict(doc, kind='another')),
                   json.dumps(dict(doc, include='PRIVATE.json')), '[[[]]]', '[' * 1200 + ']' * 1200]
        for entry in [dict(last, path='../PRIVATE.har'), dict(last, name_sha256='https://owner.invalid'),
                      dict(last, format='json'), dict(last, har_sha256='0' * 64),
                      dict(last, body_sha256=digest(FIRST)), dict(outage, body_sha256=digest(FIRST)),
                      dict(last, format='manifest'), first, None]:
            invalid.append(json.dumps(dict(doc, entries=[first, entry])))
        with patch.object(httpx, 'MockTransport') as build:
            for text in invalid:
                self.file.write_text(text)
                self.invoke(2, *self.reopen(digest(text)))
            build.assert_not_called()

    def test_file_and_directory_protections(self):
        self.home.chmod(0o755)
        self.invoke(2, *self.create())
        self.home.chmod(0o700)
        approved = self.invoke(0, *self.create())['manifest_sha256']
        with patch.object(httpx, 'MockTransport') as build:
            self.home.chmod(0o750)
            self.invoke(2, *self.reopen(approved))
            self.home.chmod(0o700)
            directory_link = self.home / 'link'
            directory_link.symlink_to(self.home, target_is_directory=True)
            self.invoke(2, *self.reopen(approved, directory_link / self.file.name))
            for path in (self.file, self.rows[-1][0]):
                path.chmod(0o640)
                self.invoke(2, *self.reopen(approved))
                path.chmod(0o600)
                target = path.rename(self.home / 'original')
                path.symlink_to(target)
                self.invoke(2, *self.reopen(approved))
                path.unlink()
                os.link(target, path)
                self.invoke(2, *self.reopen(approved))
                path.unlink()
                os.mkfifo(path)
                self.invoke(2, *self.reopen(approved))
                path.unlink()
                target.rename(path)
            build.assert_not_called()

    def test_options_are_exclusive_and_confirmation_is_required(self):
        create = self.create()
        reopen = self.reopen('0' * 64)
        with patch.object(cli.web_bot_keys, '_parent') as access:
            for args in (reopen[:-1], reopen[:-2], create[-2:], create + reopen, reopen + reopen,
                         create + ['--confirm-replay'], create + ['--replay-all'], reopen + create[:-2]):
                self.invoke(2, *args)
            for extra in (['--confirm-get'], ['--entry', 1], ['--output', self.output],
                          ['--port', 8765], ['--header-file', self.output], ['--monitor']):
                for args in (create, reopen):
                    self.invoke(2, *args, *extra)
            access.assert_not_called()

    def test_maximum_and_failed_mock_delivery(self):
        rows = [self.store(str(i) + '.har', selection(wait=i)) for i in range(1, 33)]
        approved = self.invoke(0, *self.create(rows))['manifest_sha256']
        self.assertEqual(len(self.invoke(0, *self.reopen(approved))['entries']), 32)
        with patch.object(httpx.MockTransport, 'handle_request', return_value=httpx.Response(200, content=b'PRIVATE')):
            self.invoke(2, *self.reopen(approved))
