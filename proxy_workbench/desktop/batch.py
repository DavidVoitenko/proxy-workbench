"""Owner-only bridge from the authenticated Desktop POST to jobs.batch."""
from __future__ import annotations

import re
import sqlite3

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs


def handler(app, payload):
    """Accept only a confirmed selection from the GUI's strict owner route."""
    if (type(payload) is not dict or set(payload) != {'action', 'jobs', 'request_id', 'confirm'}
            or payload['confirm'] is not True or type(payload['request_id']) is not str
            or not re.fullmatch('[a-f0-9]{32}', payload['request_id'])
            or payload['action'] not in apiv1.BATCH_ACTIONS or type(payload['jobs']) is not list
            or not 1 <= len(payload['jobs']) <= apiv1.BATCH_LIMIT):
        return {'error': 'invalid_request'}
    snapshots = {}
    for row in payload['jobs']:
        if (type(row) is not dict or set(row) != {'id', 'state', 'last_seq', 'created_at'}
                or type(row['id']) is not str or not apiv1.ID_PATTERN.fullmatch(row['id'])
                or row['id'] in snapshots or row['state'] not in ('created', 'queued', 'running', 'paused')
                or type(row['last_seq']) is not int or not 1 <= row['last_seq'] < 2**53
                or type(row['created_at']) not in (int, float) or not 0 <= row['created_at'] < 2**53):
            return {'error': 'invalid_request'}
        snapshots[row['id']] = (row['state'], row['last_seq'], float(row['created_at']))

    # The GUI has already authenticated its local owner. Neither credentials
    # nor identity, permissions, a database path or a scope come from the form.
    owner = apiv1.Principal('desktop-owner', kind='desktop', permissions=frozenset({'jobs.control'}))
    call = apiv1.DesktopBatchCall(
        'jobs.batch', owner, body=dict(action=payload['action'], job_ids=list(snapshots)),
        method='POST', path='/v1/jobs/batch', idempotency_key=payload['request_id'], snapshots=snapshots)
    try:
        if not (app.data / db.DB_FILENAME).is_file():
            return {'error': 'unavailable'}
        return api.WorkbenchService(app.data).invoke(call.operation, call)
    except apiv1.ApiError as exc:
        return {'error': 'request_conflict' if exc.code == 'E_CONFLICT_IDEMPOTENCY' else 'unavailable'}
    except (OSError, sqlite3.Error, db.DbError, jobs.JobError, ValueError, TypeError, KeyError):
        return {'error': 'unavailable'}
