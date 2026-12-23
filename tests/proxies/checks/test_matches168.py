"""Private job reads skip provable rejections before normalizing addresses."""
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_private_api162 as fixture
from tests.support.workbench_support import add_candidate, store_result


class FilteredMatches(unittest.TestCase):
    now = fixture.PrivateJobMatches.now
    setUp = fixture.PrivateJobMatches.setUp
    prepare = fixture.PrivateJobMatches.prepare
    read = fixture.PrivateJobMatches.read
    matches = fixture.PrivateJobMatches.matches

    def reference(self):
        # Without a snapshot the existing reader runs the full selection.
        self.assertFalse(self.conn.in_transaction)
        return collection_find._results(self.work, self.conn, self.job, now=self.now)

    def test_only_survivors_reach_address_validation_and_decoding(self):
        self.prepare(900)
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy<?", (self.addresses[300],))
        self.conn.execute("UPDATE results SET valid_until=?,payload=json_set(payload,'$.valid_until',?) "
                          "WHERE proxy BETWEEN ? AND ?",
                          (self.now-10, self.now-10, self.addresses[300], self.addresses[599]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                          "WHERE proxy BETWEEN ? AND ?", (self.addresses[600], self.addresses[-4]))
        self.conn.commit()
        expected = self.reference()
        with (patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked,
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decoded):
            result = self.matches()
        self.assertEqual(result, expected)
        self.assertEqual([x['proxy'] for x in result['items']], self.addresses[-3:])
        self.assertEqual((checked.call_count, decoded.call_count), (3, 3))

    def test_ambiguous_verdict_and_stale_column_do_not_hide_fresh_measurements(self):
        self.prepare(5)
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (self.addresses[0],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now, self.addresses[1]))
        self.conn.execute("UPDATE results SET valid_until=? WHERE proxy>=?", (self.now-10, self.addresses[2]))
        for address, prefix in zip(self.addresses[2:], [
                '"check_passed":false,', '"check_passed":false,', f'"valid_until":{self.now-10},']):
            self.conn.execute("UPDATE results SET payload='{'||?||substr(payload,2) WHERE proxy=?", (prefix, address))
        self.conn.execute("UPDATE results SET payload=replace(payload,?,?) WHERE proxy=?",
                          ('"check_passed": true', r'"check\u005fpassed": true', self.addresses[3]))
        self.conn.commit()
        expected = self.reference()
        self.assertEqual(self.matches(), expected)
        self.assertEqual([x['proxy'] for x in expected['items']], self.addresses[2:5])

    def test_protocol_alias_country_fallback_and_duplicate_job_items(self):
        addresses = ['http://192.0.2.1:8000', 'socks5://192.0.2.1:8001', 'socks5h://192.0.2.1:8002']
        ids = [add_candidate(self.conn, address, collection_id=self.group, origin='manual') for address in addresses]
        self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,' nl ')", (addresses[1],))
        path = geoip.default_path(self.work.data)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        for endpoint, address in zip(ids, addresses):
            store_result(self.conn, ('personal', address, dict(endpoint_id=endpoint, checked_at=self.now-10,
                         valid_until=self.now+100, min_target_reliability=1.0)), collection_id=self.group)
        self.conn.commit()
        scope = jobs.Scope(self.group, 'personal', 1, jobrunner._sample_profile_digest(self.config),
                           filters=dict(find_request='fixture', no_sources=True, countries=['NL'],
                                        protocol='socks5', want=3))
        self.job = self.work.jobs().submit('run', scope, [
            jobs.QueueItem(endpoint, access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1) for endpoint in ids])
        self.conn.execute("UPDATE job_item SET state='done'")
        self.conn.executemany("INSERT INTO job_item(job_id,item_id,endpoint_id,state) VALUES (?,?,?,'partial')",
                              ((self.job.id, f'copy-{i}', ids[1]) for i in range(65)))
        self.conn.commit()
        with patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked:
            result = self.matches()
        self.assertEqual(checked.call_count, 2)
        self.assertEqual(result, self.reference())
        self.assertEqual([x['proxy'] for x in result['items']], addresses[1:])

    def test_full_page_still_finds_later_reuse_with_conflicting_job_evidence(self):
        self.prepare(500, reused_from=500)
        # Keep the indexed column unchanged. Only the original payload
        # can settle duplicate keys and conflicting or missing evidence.
        for address, fmt in zip(self.addresses[-3:], (
                "json_set(payload, '$.job_id', 'other')",
                "json_remove(payload, '$.job_id')",
                """substr(payload,1,length(payload)-1) || ',"job_id":"older"}'""")):
            self.conn.execute(f"UPDATE results SET payload={fmt} WHERE proxy=?", (address,))
        self.conn.commit()
        expected = self.reference()
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decoded:
            output = self.matches()
        self.assertEqual(output, expected)
        self.assertEqual([x['proxy'] for x in output['items']], self.addresses[-3:])
        self.assertLessEqual(decoded.call_count, 67)

    def test_older_key_keeps_full_measurement_selection(self):
        self.prepare(4)
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute("INSERT INTO results_new SELECT * FROM results")
        self.conn.execute("ALTER TABLE results RENAME TO original_results")
        self.conn.execute("ALTER TABLE results_new RENAME TO results")
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'))")
        self.conn.commit()
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decoded:
            result = self.matches()
        self.assertEqual(decoded.call_count, 4)
        self.assertEqual(result, self.reference())
