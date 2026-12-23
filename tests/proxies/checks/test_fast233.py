"""Bound work on short private-job reads without skipping late reused results."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobrank225 as fixture


class ShortPage(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll

    def test_only_the_requested_prefix_is_decoded_in_detail_and_batch(self):
        self.prepare(5000, reused_from=5000, want=20)
        path = '/v1/jobs/progress?ids=' + self.job.id + '&matches=true'
        headers = {'Authorization': 'Bearer owner'}
        for reused in (False, True):
            if reused:
                self.conn.execute("UPDATE results SET job_id='old',payload=json_set(payload,'$.job_id','old')")
                self.conn.commit()
            with self.subTest(reused=reused), patch.object(
                    proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
                single = self.poll()
                self.assertEqual(decode.call_count, 20)
                found = single.json()['matches']
                self.assertEqual([row['proxy'] for row in found['items']], self.addresses[:20])
                self.assertEqual(found['reused'], 20 if reused else 0)
                decode.reset_mock()
                batch = self.http.get(path, headers=headers)
                self.assertEqual(batch.status_code, 200)
                self.assertEqual(batch.json()['items'][0]['matches'], found)
                self.assertEqual(decode.call_count, 20)
                decode.reset_mock()
                self.poll(single.headers['etag'], 304)
                self.assertFalse(decode.called)

    def test_late_reuse_at_page_edges_and_changed_eligibility(self):
        self.prepare(512, reused_from=512, want=3)
        a = self.addresses
        first = self.poll()
        # Keep the column unchanged. The last key in the payload decides
        # reuse even for a duplicate or escaped spelling after the prefix.
        self.conn.executemany("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?
                              WHERE proxy=?""", [
            (',"job_id":"old"}', a[3]), (r',"job\u005fid":"old"}', a[63]),
            (',"job_id":"old"}', a[64]), (r',"job\u005fid":"old"}', a[128])])
        self.conn.commit()
        updated = self.poll(first.headers['etag'])
        self.assertEqual([r['proxy'] for r in updated.json()['matches']['items']], [a[3], a[63], a[64]])
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?",
                          (db.endpoint_id(a[3]),))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[63]),))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[0]),))
        self.conn.commit()
        refreshed = self.poll(updated.headers['etag'])
        self.assertEqual([r['proxy'] for r in refreshed.json()['matches']['items']], [a[64], a[128], a[1]])
        owner = self.keys.principals['owner']
        self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results.detail'})
        denied = self.poll(refreshed.headers['etag'], 403)
        self.assertNotIn('etag', denied.headers)
        self.assertNotIn('192.0.2.', denied.text)

    def test_mismatched_and_ambiguous_deadlines_survive_the_early_filter(self):
        self.prepare(512, reused_from=512, want=4)
        a = self.addresses
        self.conn.execute("UPDATE results SET valid_until=?, payload=json_set(payload,'$.valid_until',?)",
                          (self.now + 60, self.now + 60))
        later = self.now + 121
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (later, a[0]))
        self.conn.executemany("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?
                              WHERE proxy=?""", [(f',"{key}":{later}}}', addr) for key, addr in [
                                  ('valid_until', a[1]), (r'valid_\u0075ntil', a[2]), ('valid_until', a[-1])]])
        self.conn.execute("UPDATE results SET payload=CAST(payload AS BLOB) WHERE proxy=?", (a[-1],))
        self.conn.commit()
        suffix = '&min_valid_seconds=120'
        current = self.poll(suffix=suffix)
        self.assertEqual([r['proxy'] for r in current.json()['matches']['items']], a[:3] + a[-1:])
        self.now += 1
        self.assertEqual(self.poll(current.headers['etag'], suffix=suffix).json()['matches']['found'], 0)
