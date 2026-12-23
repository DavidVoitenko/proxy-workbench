"""Compare complete and compact job pages, using the same offline database."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_resilience import Keys, request


def benchmark():
    times = {'full': [], 'compact': []}
    sizes = {}
    with offline_network() as problems, tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        db.migrate(root)
        with closing(db.connect(root)) as conn:
            store = jobs.JobStore(conn)
            for index in range(60):
                # Variable-length text stands in for a saved scope. No job is
                # executed and the fixture cannot be configured with a URL.
                group = 'other' if index % 6 == 0 else 'mine'
                scope = jobs.Scope(group, 'profile', 1, filters={'label': f'item-{index}-' + 'x' * 2048})
                store.submit('scan', scope)
        controller = apiv1.ApiV1(api.WorkbenchService(root), Keys(collections=('mine',)))
        expected = None
        for repetition in range(12):
            responses = {}
            for mode in (('full', 'compact') if repetition % 2 == 0 else ('compact', 'full')):
                query = 'limit=50' + ('&compact=true' if mode == 'compact' else '')
                before = perf_counter()
                response = controller.handle(request('GET', '/v1/jobs', query=query))
                elapsed = 1000 * (perf_counter() - before)
                if response.status_code != 200:
                    raise RuntimeError(f'unexpected status {response.status_code}')
                if repetition >= 2:
                    times[mode].append(elapsed)
                sizes[mode] = len(response.body)
                responses[mode] = response.json()
            full, compact = responses['full'], responses['compact']
            if full['total'] != 50 or compact['total'] != 50 or len(full['items']) != 50:
                raise RuntimeError('wrong page size or collection filter')
            rows = [{k: v for k, v in job.items() if k not in ('scope', 'input_digest')} for job in full['items']]
            if compact['items'] != rows or any(job['collection_id'] != 'mine' for job in rows):
                raise RuntimeError('page contents differ')
            if expected is not None and expected != rows:
                raise RuntimeError('page order differs')
            expected = rows
    if problems:
        raise RuntimeError('unexpected network call')
    return dict(items=50, repeats=10, scope_label_bytes=2048, response_bytes=sizes,
                median_ms={name: round(median(values), 3) for name, values in times.items()},
                external_attempts=0)


if __name__ == '__main__':
    print(json.dumps(benchmark(), indent=2))
