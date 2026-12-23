"""Loopback staging, lost receipt and overlapping private TXT after worker exit."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.sources import collection_run, importer
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, run_inputs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_stage_inputs157 as cli, test_stage_inputs161 as upload
from tests.support.offline_guard import offline_network


def stop_after_second_file(data, job):
    commit = db._Connection.commit

    def stop(conn):
        commit(conn)
        row = conn.execute("SELECT state_json FROM checkpoint WHERE job_id=? AND name='collection'", (job,)).fetchone()
        if row and json.loads(row[0]).get('inputs_done') == 2:
            os._exit(79)

    with offline_network(), patch.object(db._Connection, 'commit', stop), \
            patch.object(proxytool, 'proxy_client', side_effect=AssertionError('early check')), \
            patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError('unexpected feed')):
        jobrunner.JobRunner(data).run_pending()


class ReviewedInputs(unittest.TestCase):
    def test_import_metadata_keeps_private_hostnames_distinct_from_ip_literals(self):
        with offline_network(), tempfile.TemporaryDirectory() as home, proxytool.Workbench(Path(home)) as wb:
            group = db.create_collection(wb.conn, 'Local')
            names = ['edge.invalid', 'a.b.c.invalid', '192.0.2.999', '192.0.2.01', 'localhost']
            policy = importer.EndpointPolicy(public_only=False)
            text = '\n'.join('http://' + name + ':80' for name in names)
            with patch.object(importer.ipaddress, 'ip_address', side_effect=AssertionError('duplicate parsing')):
                hosts = wb.import_preview(importer.ImportSource.from_text(text), group, fmt='txt', policy=policy)
            self.assertEqual([(r.host, r.ip_version) for r in hosts.keep], [(name, None) for name in names])
            ips = wb.import_preview(importer.ImportSource.from_text(
                'socks5h://192.0.2.1:8080\nhttps://[2001:0db8::1]:443\n'), group, fmt='txt', policy=policy)
            self.assertEqual([(r.host, r.ip_version) for r in ips.keep], [('192.0.2.1', 4), ('2001:db8::1', 6)])

    @unittest.skipUnless(os.name == 'posix', 'needs descriptor-relative staging')
    def test_overlapping_files_after_restart_only_retry_the_first_occurrence(self):
        case = upload.ResumeUpload()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.keys.principals[cli.SECRET] = replace(case.user, permissions=case.user.permissions | {'jobs.control'})
        paths = [case.one, case.two, case.root / 'three.txt', case.root / 'four.txt', case.root / 'five.txt']
        rows = []
        for i, path in enumerate(paths):
            # The fourth file fills the cache exactly. The fifth repeats
            # addresses from the third file that did not occur in the fourth.
            start = (0, 8, 16, 24, 16)[i]
            chunk = [f'socks5://gateway-{j}.invalid:8000' for j in range(start, start + 256)]
            if i == 3:
                chunk.append(cli.FIRST)
            path.write_bytes(('\n'.join(chunk) + '\n').encode())
            if i >= 2:
                case.args.extend(['--input', str(path)])
            rows.extend(chunk)

        submit = case.review()
        writes = case.drop_reply(submit, 2)
        case.stop_server()
        case.start_server()
        receipt = case.command(*submit)
        ids = receipt['local_input_ids']
        self.assertEqual(ids[:2], [r[1] for r in writes])
        self.assertEqual(len(ids), len(paths))
        size = sum(path.stat().st_size for path in paths)
        with httpx.Client(base_url=f'http://127.0.0.1:{case.port}/v1/', trust_env=False,
                          headers={'Authorization': 'Bearer ' + cli.SECRET}) as client, \
                proxytool.Workbench(case.data) as app:
            response = client.post('checks/run', headers={'Idempotency-Key': 'approved-run'}, json=dict(
                collection_id=case.group, profile_id='fixture', profile_revision=1, local_input_ids=ids,
                check_as_collected=False, protocol='http', workers=1, collect_budget=dict(max_bytes=size)))
            self.assertEqual(response.status_code, 202)
            job = response.json()['job_id']
            child = subprocess.run([sys.executable, '-B', '-c',
                                    'import sys; from tests.proxies.checks.test_staged_overlap180 import stop_after_second_file; '
                                    'stop_after_second_file(*sys.argv[1:])', str(case.data), job],
                                   cwd=Path(__file__).resolve().parents[3], capture_output=True, timeout=60)
            self.assertEqual(child.returncode, 79, child.stderr)
            store = app.jobs()
            self.assertEqual(store.checkpoint(job, 'collection')['state']['inputs_done'], 2)
            store.recover(heartbeat_timeout_s=60, now=store.checkpoint(job, 'heartbeat')['at'] + 61)
            response = client.post(f'jobs/{job}/resume', headers={'Idempotency-Key': 'resume'}, json={})
            self.assertEqual(response.status_code, 200)
            app.conn.executescript("""
                CREATE TABLE attempts (n INTEGER);
                INSERT INTO attempts VALUES (0);
                CREATE TRIGGER count_members BEFORE INSERT ON membership
                BEGIN UPDATE attempts SET n=n+1; END;
            """)
            checks = []

            def probe(proxy, config):
                checks.append(proxy)
                return httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b'ok')),
                                         trust_env=False)

            # Use a smaller capacity to exercise the exact boundary without a massive fixture.
            remaining = set(rows[512:])
            with patch.object(collection_run, '_PUBLISHED_LIMIT', len(remaining)), \
                    patch.object(proxytool, 'proxy_client', probe), \
                    patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError('unexpected feed')), \
                    patch.object(run_inputs, '_read', wraps=run_inputs._read) as reads:
                jobrunner.JobRunner(case.data).run_pending()
            detail = client.get(f'jobs/{job}?progress=true').json()
            self.assertEqual((detail['state'], detail['passed'], checks), ('succeeded', 1, [cli.FIRST]))
            self.assertEqual([call.args[1] for call in reads.call_args_list], ids)
            self.assertEqual(app.conn.execute('SELECT n FROM attempts').fetchone()[0], len(remaining))
            self.assertEqual({row[0] for row in proxytool.collection_candidates(app.conn, case.group)}, set(rows))
            saved = store.checkpoint(job, 'collection')['state']
            self.assertEqual((saved['bytes'], saved['raw_rows'], saved['added']), (size, len(rows), len(set(rows))))
            self.assertEqual(saved['budget_remaining']['bytes'], 0)
