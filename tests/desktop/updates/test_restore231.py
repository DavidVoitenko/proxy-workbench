"""Real SQLite backup, receipt and Desktop restart. Platform dispatch is inert."""
from contextlib import closing
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_database as database, desktop_receipt as receipt
from tests.desktop.updates import test_installed182 as installed, test_windowsupdate209 as watcher
from tests.delivery.test_sign_update import VERSION


def populate(home, *, profiles=2, members=1000):
    path = home / db.DB_FILENAME
    with closing(db.connect(path)) as conn:
        conn.execute('BEGIN')
        db.create_collection(conn, 'Private title', collection_id='sensitive-list')
        conn.executemany("INSERT INTO profiles(id,config) VALUES (?, '{\"label\":\"secret value\"}')",
                         ((f'private-profile-{i}',) for i in range(profiles)))
        conn.executemany("INSERT INTO endpoints(id,canonical) VALUES (?,?)",
                         ((f'endpoint-{i}', f'192.0.2.240:{1000+i}') for i in range(members)))
        conn.execute("INSERT INTO membership SELECT 'sensitive-list',id,2,'manual' FROM endpoints")
        conn.commit()
    return path


class LargeRestart(unittest.TestCase):
    prepare = installed.Installation.prepare
    restart = installed.Installation.restart

    def approve(self, platform='win32', **kwargs):
        case = self.prepare(platform)
        self.db = populate(case.home, **kwargs)
        self.assertEqual(self.finish(), 0, case.prompt.call_args_list)
        if platform == 'win32':
            case.report = [installed.windows.native.CERT]
            case.launch.assert_called_once_with(case.package)
        else:
            self.assertTrue(case.opened())
        raw = self.path.read_bytes()
        self.assertLess(len(raw), database.check.MAX_MANIFEST)
        self.original = json.loads(raw)
        digest = desktop.sha256_file(case.point())
        self.assertEqual(self.original['recovery_sha256'], digest)
        self.evidence_path = self.path.parent / ('contents-' + digest)
        self.baseline = self.original['database_v1']
        evidence = self.evidence_path.read_bytes()
        self.assertEqual(len(evidence), self.baseline['size'])
        self.assertEqual(hashlib.sha256(evidence).hexdigest(), self.baseline['sha256'])
        if os.name == 'posix':
            self.assertFalse((self.evidence_path.stat().st_mode | self.path.parent.stat().st_mode) & 0o077)
        for item in (b'secret value', b'private-profile', b'Private title', b'sensitive-list', b'192.0.2.240',
                     b'endpoint-', case.password.encode(), str(case.home).encode()):
            self.assertNotIn(item, raw)
            self.assertNotIn(item, evidence)

    def status(self, expected):
        result = self.restart(VERSION, 'installed')
        self.assertEqual(result['database'], expected, result)
        self.assertNotIn(self.baseline['sha256'], json.dumps(result))

    def test_large_without_patching_receipt_limit(self):
        profiles, members = 245000, 20000
        self.assertGreater(profiles * 70, database.records.MAX_MANIFEST_BYTES)
        self.approve(profiles=profiles, members=members)
        self.assertEqual(self.evidence_path.stat().st_size, (profiles + members + 1) * 32)
        self.status('ready')

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_additions_and_equal_count_changes(self):
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240):
            self.approve('darwin')
        with closing(db.connect(self.db)) as conn:
            db.create_collection(conn, 'New', collection_id='a')
            conn.execute("INSERT INTO profiles(id,config) VALUES ('a','{}')")
            for eid in ('a', 'endpoint-5-extra', 'z'):
                conn.execute("INSERT INTO endpoints(id,canonical) VALUES (?,?)", (eid, 'extra-' + eid))
                db.add_member(conn, 'sensitive-list', eid)
            self.status('ready')
            conn.execute("INSERT INTO endpoints(id,canonical) VALUES ('swap','192.0.2.120:1234')")
            conn.execute("UPDATE membership SET endpoint_id='swap' WHERE endpoint_id='endpoint-8'")
            self.status('changed')
            conn.execute("UPDATE membership SET endpoint_id='endpoint-8' WHERE endpoint_id='swap'")
            self.status('ready')
            conn.execute("UPDATE profiles SET config='{}' WHERE id='private-profile-1'")
            self.status('changed')

    def test_file_loss_tampering_and_backup_binding(self):
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240):
            self.approve()
        self.status('ready')
        evidence = self.evidence_path.read_bytes()
        for damaged in (evidence[:-32], bytes(len(evidence))):
            self.evidence_path.write_bytes(damaged)
            self.status('unavailable')
        self.evidence_path.write_bytes(evidence)
        other = self.evidence_path.with_name('contents-' + 'a' * 64)
        self.evidence_path.rename(other)
        self.status('unavailable')
        self.assertFalse(self.evidence_path.exists())
        self.restart(receipt.PRODUCT_VERSION, 'previous')
        self.path.write_text(json.dumps(dict(self.original, recovery_sha256='a' * 64)))
        self.status('unavailable')
        self.path.write_text(json.dumps(self.original))
        os.link(other, self.evidence_path)
        self.status('unavailable')
        if os.name == 'posix':
            self.evidence_path.unlink()
            self.evidence_path.symlink_to(other)
            self.status('unavailable')
            self.evidence_path.unlink()
            other.rename(self.evidence_path)
            self.evidence_path.chmod(0o644)
            self.status('unavailable')

    def test_publication_failure_preserves_previous_receipt(self):
        case = self.prepare()
        populate(case.home)
        receipt.prepare(case.home)
        self.path.write_bytes(b'old')
        self.path.chmod(0o600)
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240), \
                patch.object(database, '_write_file', side_effect=OSError):
            self.assertEqual(self.finish(), 1)
        case.launch.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b'old')


class WindowsWatch(unittest.TestCase):
    setUp = watcher.Restart.setUp
    install = watcher.Restart.install
    watch = watcher.Restart.watch

    def install_large(self):
        populate(self.case.home)
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240):
            self.install()
        path, = (self.case.home / receipt.DIRECTORY).glob('contents-*')
        return path

    def test_watch_pins_evidence_through_restart(self):
        path = self.install_large()
        self.spawn.side_effect = lambda *args: self.assertIn(path, self.case.held)
        self.assertEqual(self.watch(), 0, self.case.prompt.call_args_list)
        self.spawn.assert_called_once_with(self.case.host, '--data', str(self.case.home))

    def test_watch_rejects_omitted_evidence_reference(self):
        path = self.install_large().parent / receipt.FILE
        record = json.loads(path.read_bytes())
        record['database_v1']['format'] = 'content-v1'
        path.write_text(json.dumps(record))
        self.assertEqual(self.watch(), 1)
        self.spawn.assert_not_called()

    def test_watch_rejects_changed_evidence(self):
        path = self.install_large()
        path.write_bytes(bytes(path.stat().st_size))
        self.assertEqual(self.watch(), 1)
        self.spawn.assert_not_called()
