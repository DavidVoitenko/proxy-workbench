"""One private in-memory batch of signed result rows behind a desktop scan."""
from contextlib import closing
import hashlib
import json

from .result_pages import in_results


def _identity(app, conn, plan, config, row):
    """Keep only digests, never saved headers, target URLs or response samples."""
    proxy = row['proxy']
    record = app._verified_detail_record(conn, plan, config, proxy, row['detail_token'])
    if record is None:
        return None
    # Publication IDs may change while this *same* measurement is waiting.
    # A new measurement, changed profile or different access supersedes it.
    raw = json.dumps([config, record], sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).digest()


class PendingRechecks:
    """Mutations run under the App mutex. Only the finishing worker can drain."""

    def __init__(self):
        self.items = {}
        self.scope = None
        self.job = None
        self.active = False
        self.cancelled = False
        self.done = self.skipped = 0

    def summary(self):
        if not self.job:
            return None
        return dict(job=self.job, waiting=len(self.items) if not self.active else 0,
                    active=self.active, done=self.done, skipped=self.skipped)

    def cancel(self):
        if self.active:
            self.cancelled = True
        else:
            self.skipped += len(self.items)
            self.items.clear()
            self.scope = None

    def add(self, app, payload, maximum):
        from proxy_workbench.proxies.checks import engine as core
        # The initial lookup must use the exact signed page. A duplicate click
        # can never substitute another row or append the checkbox selection.
        if (not isinstance(payload, dict) or set(payload) != {
                'job', 'op', 'scope', 'proxies', 'query', 'scope_digest', 'detail_token'}
                or payload['op'] != 'recheck' or payload['scope'] != 'selected'
                or not payload['job'] or payload['job'] != app.job.get('id')
                or app.job.get('action') not in ('run', 'scan', 'collect', 'recheck', 'recheck_passing')
                or app.job.get('stopping') or self.active or not app.running()):
            raise ValueError('stale_selection')
        plan, rows, cfg = app._action_rows(payload)
        proxy, row = next(iter(rows.items()))
        scope = (plan['profile'], row.get('profile_revision'), row.get('collection_id'))
        if (not scope[2] or (self.scope and self.scope != scope)
                or plan['collection'] not in ('', scope[2]) or plan['measured_collection'] not in ('', scope[2])
                or row.get('access_id') != core.PUBLIC_ACCESS_ID or row.get('access_revision') != 1
                or row.get('access_ref') or row.get('credentials_state') == 'reference'):
            raise ValueError('stale_selection')
        with closing(app.read_connection()) as conn:
            signature = _identity(app, conn, plan, cfg, row)
        if not signature:
            raise ValueError('stale_selection')
        if proxy not in self.items and len(self.items) >= maximum:
            return dict(full=True, **self.summary())
        self.scope = scope
        self.job = payload['job']
        self.items[proxy] = signature
        return self.summary()

    def run(self, app, maximum):
        """One bounded lookup and one normal scan, never one worker per click."""
        from proxy_workbench.proxies.checks import engine as core
        profile, revision, collection = self.scope
        plan = app.result_plan(app.query_of(dict(view='all', collection=collection, sort='quality')))
        if plan['profile'] != profile or self.cancelled:
            return 0
        with closing(app.read_connection()) as conn:
            visible = {proxy for proxy in self.items if in_results(conn, plan, [proxy])}
        if not visible:
            return 0
        plan['only'] = frozenset(visible)
        page, _, _, cfg = app.scoped_rows(plan, limit=maximum, detail_tokens=True)
        rules = core.load_local_denylist(app.data)
        if rules.error:
            return 0
        with closing(app.read_connection()) as conn:
            rows = {r['proxy']: r for r in page
                    if r['proxy'] in visible and r.get('collection_id') == collection
                    and r.get('profile_revision') == revision and not rules.match(r['proxy'])
                    and _identity(app, conn, plan, cfg, r) == self.items[r['proxy']]}
        if not rows or self.cancelled:
            return 0
        result = app._recheck_rows(plan, rows, cfg, 'selected', pending=self)
        return result['checked']
