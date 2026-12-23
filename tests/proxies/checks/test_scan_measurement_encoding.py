"""Tracked scans keep one exact JSON measurement unless the observation adds ASN evidence."""
import asyncio
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, tracked_job


class ScanMeasurementEncodingTests(unittest.TestCase):
    def scan(self, conn, proxies, *, provider_of=None):
        job = tracked_job(conn, proxies)
        measured, state = {}, {}

        async def probe(proxy, config, limiter):
            samples = [dict(target=0, attempt=i, ok=True, status=200, ms=i, bytes=300,
                            detail=f'попытка {i} ' + 'x' * 256) for i in range(1, config['attempts'] + 1)]
            measured[proxy] = samples
            return proxytool.summarize(proxy, samples, config)

        asyncio.run(proxytool.scan(conn, CONFIG, profile_id=PROFILE, probe=probe, provider_of=provider_of,
                                   workers=1, progress=False, rate=0, recheck=True, run_state=state, **job))
        self.assertEqual((state['checked'], state['passed'], state['pending']), (len(proxies), len(proxies), 0))
        self.assertEqual(job['job_store'].finish(job['job_id']).state, 'succeeded')
        records = conn.execute(
            'SELECT r.proxy, r.payload, o.verdict FROM results r '
            'JOIN observations o ON o.id=r.observation_id AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id '
            'WHERE r.job_id=?', (job['job_id'],)).fetchall()
        self.assertCountEqual([row[0] for row in records], proxies)
        for proxy, payload, verdict in records:
            self.assertEqual(json.loads(payload)['samples'], measured[proxy])
            self.assertEqual(json.loads(verdict)['samples'], measured[proxy])
        return records

    def test_identical_payloads_encode_once_per_measurement_and_keep_history_on_recheck(self):
        encode = json.JSONEncoder.iterencode
        encoded = []

        def watch(encoder, value, *args, **kwargs):
            # Ignore job events, configuration and the other JSON written by the scan.
            if isinstance(value, dict) and 'samples' in value and 'proxy' in value:
                encoded.append(value['proxy'])
            return encode(encoder, value, *args, **kwargs)

        with database(3) as (conn, proxies):
            prior = {proxy: json.loads(raw)['history']
                     for proxy, raw in conn.execute('SELECT proxy,payload FROM results')}
            for step, provider in enumerate((None, lambda _: {'asn': None}), 1):
                encoded.clear()
                with patch.object(json.JSONEncoder, 'iterencode', watch):
                    records = self.scan(conn, proxies, provider_of=provider)
                self.assertCountEqual(encoded, proxies)
                for proxy, payload, verdict in records:
                    self.assertEqual(payload, verdict)
                    result = json.loads(payload)
                    old = prior[proxy]
                    self.assertEqual(result['history'], dict(
                        checks=old['checks'] + step, passes=old['passes'] + step,
                        first_checked=old['first_checked'], last_ok=result['checked_at']))
            self.assertEqual(conn.execute('SELECT count(*) FROM observations').fetchone()[0], len(proxies) * 2)

    def test_local_asn_is_only_in_the_observation(self):
        with database(1) as (conn, proxies):
            (_, payload, verdict), = self.scan(conn, proxies, provider_of=lambda _: {
                'asn': 64500, 'org': 'fixture label'})
            result = json.loads(payload)
            self.assertNotIn('observed_asn', result)
            self.assertEqual(json.loads(verdict), dict(result, observed_asn=64500))
            self.assertNotIn('fixture label', payload + verdict)

    def test_observation_never_inherits_a_stale_asn_when_local_evidence_is_absent_or_invalid(self):
        with database(1) as (conn, proxies):
            for answer in (None, {}, {'asn': True}, {'asn': 0}, {'asn': 2**32}, {'asn': '64500'}):
                with self.subTest(answer=answer):
                    conn.execute("UPDATE results SET payload=json_set(payload,'$.observed_asn',64501)")
                    provider = None if answer is None else lambda _: answer
                    (_, payload, verdict), = self.scan(conn, proxies, provider_of=provider)
                    result = json.loads(payload)
                    result.pop('observed_asn', None)
                    self.assertEqual(json.loads(verdict), result)
