"""The /v1 route table and its per-operation OpenAPI schemas."""
from __future__ import annotations

from dataclasses import dataclass

from proxy_workbench.proxies.export.programs import EXPORT_FORMAT_KEYS
from .v1_contract import API_PREFIX, MAX_PAGE_LIMIT
from .v1_validation import (
    BATCH_ACTIONS, BATCH_LIMIT, CHECK_BODY, CHECK_LIMITS, CHECK_REUSE_BODY, CHECK_SEARCH_BODY,
    COHORT_FIELDS, COLLECTION_FIELD, COMPARE_BODY, DIGEST_LIMIT, ID_PATTERN, JOB_BATCH_BODY, KEY_BODY,
    MATCH_BATCH_BODY, MATCH_FILTERS, MATCH_GROUP_LIMIT, MATCH_PROFILE, MATCH_TOTAL_LIMIT,
    PAGE_QUERY, PRIVATE_PLAN_BODY, PROGRESS_WAIT_MAX, RUN_BODY, SOURCE_QUERY, STABILITY_GRANT,
    STABLE_ONLY, SUBSCRIPTION_BODY, Field, canon_protocols, sort_fields,
)


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    operation: str
    permission: str | None
    summary: str
    mutating: bool = False
    async_job: bool = False
    paginated: bool = False
    revisioned: bool = False
    sse: bool = False
    raw_body: bool = False
    anonymous: bool = False
    legacy_token: bool = False
    scope: tuple = ()             # ((kind, path param or body field),) checked before the call
    sensitive: tuple = ()         # ((field, extra permission required when the field is true),)
    guard: str = ''               # named check that keeps one operation inside its bounds
    body: tuple = ()
    query: tuple = ()
    tags: tuple = ()

    def spec(self):
        parameters = [{'name': part[1:-1], 'in': 'path', 'required': True,
                       'schema': {'type': 'string'}}
                      for part in self.path[len(API_PREFIX):].strip('/').split('/')
                      if part.startswith('{')]
        if self.query:
            # parse_query_fields accepts flat keys such as ?progress=true
            # and ?limit=20, not the bracket syntax of deepObject.
            parameters.append({'name': 'filter', 'in': 'query', 'required': False,
                               'style': 'form', 'explode': True,
                               'schema': {'type': 'object', 'additionalProperties': False,
                                          'properties': {f.name: f.spec() for f in self.query}},
                               'description': 'unknown parameters are rejected'})
        if self.mutating and self.path:
            parameters.append({'name': 'Idempotency-Key', 'in': 'header', 'required': True,
                               'schema': {'type': 'string', 'maxLength': 128},
                               'description': 'one key, one answer; a repeat returns the first one'})
        if self.revisioned:
            parameters.append({'name': 'If-Match', 'in': 'header', 'required': False,
                               'schema': {'type': 'string'},
                               'description': 'revision of the object; a stale one gives 409'})
        out = {'operationId': self.operation, 'summary': self.summary, 'tags': list(self.tags),
               'parameters': parameters, 'responses': self.responses(),
               'security': [] if self.permission is None else [{'bearerKey': []}]}
        if self.anonymous:
            out['security'] = [{'bearerKey': []}, {}]
        if self.body:
            out['requestBody'] = {'required': True,
                                  'content': {'application/json': {
                                      'schema': {'type': 'object', 'additionalProperties': False,
                                                 'properties': {f.name: f.spec() for f in self.body}}}}}
        if self.operation == 'checks.run':
            props = out['requestBody']['content']['application/json']['schema']['properties']
            props['local_input_ids'].update(uniqueItems=True, items={'type': 'string', 'pattern': '^job-[0-9a-f]{16}$'},
                                            description='Reviewed private TXT import jobs. No configured feeds or export.')
        if self.operation == 'checks.plan':
            schema = out['requestBody']['content']['application/json']['schema']
            schema['required'] = ['private_find', 'no_sources', 'collection_id', 'profile_id',
                                  'profile_revision', 'want']
            schema['properties']['budget']['additionalProperties'] = False
            for name in ('private_find', 'no_sources'):
                schema['properties'][name]['enum'] = [True]
            count = {'type': 'integer', 'minimum': 0}
            counts = {'type': 'object', 'additionalProperties': count}
            props = {'plan_id': {'type': 'string', 'pattern': '^[a-f0-9]{48}$'},
                     'as_of': {'type': 'number'}, 'expires_at': {'type': 'number'},
                     'members': count, 'excluded': counts, 'selected': count, 'evidence': counts,
                     'already_satisfied': count, 'missing': count, 'needs_measurement': count,
                     'minimum_new_passes': count, 'candidate_shortfall': count,
                     'budget': {'type': 'object', 'additionalProperties': {'type': 'number'}}}
            out['responses']['200']['content']['application/json']['schema'].update(
                required=list(props), properties=props)
            props.update(advance_from={'type': 'string', 'pattern': '^job-[0-9a-f]{16}$'},
                         carried=count, queue_want=count,
                         budget_remaining={'type': 'object', 'additionalProperties': {'type': 'number'}})
        if self.operation == 'jobs.progress':
            out['parameters'] = [{
                'name': 'ids', 'in': 'query', 'required': True, 'style': 'form', 'explode': False,
                'schema': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT, 'uniqueItems': True,
                           'items': {'type': 'string', 'pattern': ID_PATTERN.pattern, 'maxLength': 128}},
                'description': 'Comma-separated job IDs in response order',
            }, {
                'name': 'wait_s', 'in': 'query', 'required': False,
                'schema': {'type': 'number', 'minimum': 0, 'maximum': PROGRESS_WAIT_MAX, 'default': 0},
                'description': 'Wait for a changed snapshot only when If-None-Match matches',
            }, {
                'name': 'If-None-Match', 'in': 'header', 'required': False,
                'schema': {'type': 'string'}, 'description': 'Quoted ETag of the previous snapshot',
            }]
            count = {'type': 'integer', 'minimum': 0}
            totals = dict.fromkeys(('total', 'finished', 'unfinished'), count)
            progress = dict(totals, last_seq=count, by_state={'type': 'object', 'additionalProperties': count})
            item = {'id': {'type': 'string'}, 'status': {'type': 'integer', 'enum': [200, 404]},
                    'code': {'type': 'string'}, 'kind': {'type': 'string'}, 'state': {'type': 'string'},
                    'progress': {'type': 'object', 'required': list(progress), 'properties': progress}}
            out['responses']['200']['content']['application/json']['schema'].update(
                required=['requested', 'visible', 'totals', 'items'], properties={
                    'requested': count, 'visible': count,
                    'totals': {'type': 'object', 'required': list(totals), 'properties': totals},
                    'items': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT,
                              'items': {'type': 'object', 'required': ['id', 'status'], 'properties': item}},
                })
        if self.operation == 'jobs.batch':
            schema = out['requestBody']['content']['application/json']['schema']
            schema['required'] = ['action', 'job_ids']
            schema['properties']['job_ids'].update(uniqueItems=True, items={
                'type': 'string', 'pattern': ID_PATTERN.pattern, 'maxLength': 128})
            out['responses']['200']['content']['application/json']['schema'].update(
                required=['action', 'items'], properties={
                    'action': {'type': 'string', 'enum': list(BATCH_ACTIONS)},
                    'items': {'type': 'array', 'minItems': 1, 'maxItems': BATCH_LIMIT, 'items': {
                        'type': 'object', 'required': ['job_id', 'status'], 'properties': {
                            'job_id': {'type': 'string'}, 'status': {'type': 'integer', 'enum': [200, 404, 409]},
                            'state': {'type': 'string'}, 'changed': {'type': 'boolean'}, 'code': {'type': 'string'},
                        }}},
                })
        notes = []
        if self.operation == 'jobs.progress':
            for option in self.query:
                if option.name not in ('ids', 'wait_s'):
                    schema = option.spec()
                    if option.name == 'max_latency_ms':
                        schema['exclusiveMinimum'] = 0
                    out['parameters'].append(dict(name=option.name, required=False, schema=schema,
                                                  **{'in': 'query'}))
            notes.append('With recovery=true, include each visible job’s saved interruption report. '
                         'Use only with ids and optional wait_s. Conditional reads recheck cooldowns. '
                         'No checks or control actions are sent')
            notes.append('With eta=true, include a forecast for each visible run in this snapshot. '
                         'Other items are unchanged. Supports If-None-Match and wait_s. '
                         'Incompatible with matches=true')
            notes.append('With matches=true, read current private search matches from one database snapshot. '
                         'Each visible job must be a private search. Sort and time filters apply to each '
                         'queue before its goal. Optional match_limit caps each returned goal. '
                         'At most 1000 addresses in total. Use the same selection with If-None-Match and wait_s')
            notes.append('With matches=true and until_unique=N, return a single union of N distinct addresses '
                         'instead of per-job matches. Every job must be visible or the request fails with 404. '
                         'match_limit defaults to N. Optional min_per_job=M reserves M distinct addresses per job. '
                         'The combined minima must fit N and the effective job limits must cover the request')
            notes.append(f'With matches=true and intersection_want=N, supply 2 to {MATCH_GROUP_LIMIT} visible private '
                         'search jobs in one collection. A missing or hidden job returns 404. Use separately from '
                         'until_unique and min_per_job. Each approved goal and any match_limit must cover N. '
                         f'At most {MATCH_TOTAL_LIMIT} matches across the input lists before intersection. '
                         'Return only addresses including protocol present in every filtered, capped list')
        if self.operation == 'jobs.get':
            notes.append('With digest=true and path_service=N, return id and path_recovery for one service '
                         'of an interrupted private queue. Use path_limit for 1 to 100 rows and path_cursor '
                         'for the next page. A changed source returns 409. Restart without a cursor')
            notes.append('Use recovery=true separately to inspect a protected private queue and saved service '
                         'outcomes. No checks are sent. Eligibility is revalidated by the worker on resume')
            out['parameters'].append({
                'name': 'If-None-Match', 'in': 'header', 'required': False,
                'schema': {'type': 'string'},
                'description': 'ETag from the same request. On 304 keep the original snapshot, including matches.as_of.',
            })
            notes.append('With matches=true, validators depend on current permissions and measurement validity. '
                         'Omit eta for conditional match reads. With matches=true and progress=true, wait_s '
                         'allows a conditional GET to wait for a change or an expiry on an active job.')
            notes.append('Only with matches=true on a private search, sort=latency puts measured items first, '
                         'fastest first, preserving reused and address order on ties. Positive max_latency_ms '
                         'requires a timing at or below the limit. min_valid_seconds requires strictly more '
                         'remaining validity. All three apply before each queue and overall goal')
            filters = next(p for p in parameters if p['name'] == 'filter')['schema']['properties']
            filters['max_latency_ms']['exclusiveMinimum'] = 0
        if self.operation in ('jobs.get', 'jobs.progress'):
            notes.append('With matches=true, stable_only=true uses visible saved history before each queue goal '
                         'and any union. Require five confirmed checks in seven days, at least 80% passes among '
                         'the latest ten and a latest pass under 24 hours old. No new checks are sent')
            stability = dict(stable_only={'const': True}, history_until={
                'type': 'number', 'description': 'Exclusive Unix time to refresh the rating, independent of valid_until.'})
            count = {'type': 'integer', 'minimum': 0}
            fields = dict(proxy={'type': 'string'}, country={'type': ['string', 'null']},
                          checked_at={'type': 'number'}, valid_until={'type': 'number'}, reused={'type': 'boolean'})
            item = {'type': 'object', 'required': list(fields),
                    'properties': dict(fields, latency_ms={'type': 'number', 'minimum': 0})}
            snapshot = dict(as_of={'type': 'number'}, found=count, missing=count, reused=count,
                            items={'type': 'array', 'maxItems': 1000, 'items': item})
            answer = out['responses']['200']['content']['application/json']['schema']
            if self.operation == 'jobs.progress':
                answer['properties']['match_scope'] = {
                    'type': 'string', 'pattern': '^[0-9a-f]{64}$',
                    'description': ('With matches=true and all IDs visible, identifies the workspace and ordered '
                                    'private jobs across progress changes. Use the ETag for conditional reads.')}
                winner = dict(item, required=[*item['required'], 'job_id'],
                              properties=dict(item['properties'], job_id={'type': 'string'}))
                union = dict(snapshot, type={'const': 'matches.union'}, ready={'type': 'boolean'},
                             items=dict(snapshot['items'], items=winner))
                answer['properties']['union'] = {
                    'type': 'object', 'required': list(union), 'properties': dict(union, **stability),
                    'description': ('Only with until_unique. Items are empty unless ready. Found counts distinct '
                                    'addresses up to the goal. Missing may be zero when a job minimum fails.')}
                common = dict(snapshot, type={'const': 'matches.intersection'}, ready={'type': 'boolean'},
                              at_limit={'type': 'boolean', 'description': 'At least one input list reached its cap.'},
                              items=dict(snapshot['items'], maxItems=MATCH_TOTAL_LIMIT // 2))
                answer['properties']['intersection'] = {
                    'type': 'object', 'required': list(common), 'properties': dict(common, **stability),
                    'description': ('Only with intersection_want. Found counts shared addresses up to N. '
                                    'Items are empty unless ready. Each address has the earliest check and expiry, '
                                    'reused if any job reused it and the slowest latency when all timings are known.')}
                answer = answer['properties']['items']['items']
            answer.setdefault('properties', {})['matches'] = {
                'type': 'object', 'required': list(snapshot), 'properties': dict(snapshot, **stability)}
            notes.append('Use digest=true with an API key to read saved private HTTPS outcomes. '
                         f'For progress supply ids, up to {DIGEST_LIMIT} distinct jobs. '
                         'Optionally add recurrence=true to include failure episodes in each service history. '
                         'Use separately from path_service and all other views. '
                         'Unavailable jobs return 404. No probes or control actions are sent')
            answer['properties']['digest'] = {'$ref': '#/components/schemas/HttpsDigest'}
            if self.operation == 'jobs.get':
                answer['properties']['path_recovery'] = _path_schema()
            answer['properties']['staged'] = {'$ref': '#/components/schemas/StagedProgress'}
            answer['properties']['pause_reason'] = {'enum': ['paused_by_user', 'heartbeat_timeout']}
            samples = {'type': 'object', 'required': ['finding', 'event'], 'properties': {
                'finding': {'type': 'string'}, 'event': {'type': ['string', 'null']}}}
            history = {'type': 'object', 'required': ['incidents', 'recoveries', 'windows'], 'properties': {
                'incidents': count, 'recoveries': count,
                'windows': {'type': 'array', 'maxItems': 20, 'items': samples}}}
            answer['properties']['recovery'] = {
                'type': 'object', 'required': ['status'],
                'properties': {
                    'status': {'enum': ['not_recorded', 'changed', 'eligible', 'history', 'rate', 'spent', 'wait']},
                    'until': {'type': 'number', 'description': 'Own wait deadline in Unix seconds, if available. '
                                                              'Read again before resuming. A wait can persist.'},
                    'stop_reason': {'enum': ['NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE',
                                             'INCONCLUSIVE', 'RATE_LIMITED', 'complete', 'partial']},
                    'finished': count, 'total': count,
                    'remaining': {'type': 'object', 'properties': {
                        'requests': count, 'bytes': count, 'seconds': {'type': 'number', 'minimum': 0}}},
                    'services': {'type': 'array', 'maxItems': 20, 'items': history}}}
            seconds = {'type': ['number', 'null'], 'minimum': 0}
            reason = {'type': ['string', 'null']}
            answer['properties']['eta'] = {
                'type': 'object',
                'description': ('Run forecasts in seconds with eta=true. Goal and queue estimates refer to '
                                'checks. A null estimate has a reason. Staged TXT reading may overlap checks.'),
                'properties': {'eta_goal_s': seconds, 'eta_goal_reason': reason,
                               'eta_queue_s': seconds, 'eta_queue_reason': reason,
                               'staged': {'$ref': '#/components/schemas/StagedReadEstimate'}}}
        if self.operation in ('collections.matches', 'collections.matches_batch'):
            notes.append('Requires an API key with collections.read, read.results and read.results.detail. '
                         'Current saved private results only. A shortfall never creates a job or makes a network request')
            if self.operation == 'collections.matches':
                out['parameters'].append({
                    'name': 'If-None-Match', 'in': 'header', 'required': False,
                    'schema': {'type': 'string'},
                    'description': 'Weak ETag of a previous selection. A 304 retains its original as_of and elapsed_s.',
                })
                filters = next(p for p in parameters if p['name'] == 'filter')['schema']['properties']
            else:
                notes.append('One read-only snapshot. Groups retain request order and may share addresses. '
                             f'The sum of want must not exceed {MATCH_TOTAL_LIMIT}. '
                             'Each max_items defaults to 5000 and must cover want')
                request = out['requestBody']['content']['application/json']['schema']
                request['required'] = ['profile_id', 'profile_revision', 'groups']
                filters = {field.name: field.spec() for field in MATCH_FILTERS}
                request['properties']['groups']['items'] = {
                    'type': 'object', 'additionalProperties': False, 'required': ['want'], 'properties': filters}
            notes.append('A positive max_latency_ms requires a recorded measurement within the limit. '
                         'sort=latency puts the fastest results first and unknown timings last. '
                         'stable_only requires five confirmed checks in seven days, at least 80% passes among '
                         'the latest ten and a latest confirmed success less than 24 hours old.')
            filters['max_latency_ms']['exclusiveMinimum'] = 0
            count = {'type': 'integer', 'minimum': 0}
            fields = dict(proxy={'type': 'string'}, country={'type': ['string', 'null']},
                          checked_at={'type': 'number'}, valid_until={'type': 'number'}, reused={'const': True})
            result = out['responses']['200']['content']['application/json']['schema']
            group = dict(requested=count, found=count, missing=count, eligible=count, max_items=count,
                         min_valid_seconds=count, items={'type': 'array', 'maxItems': MATCH_TOTAL_LIMIT, 'items': {
                             'type': 'object', 'required': list(fields),
                             'properties': dict(fields, latency_ms={'type': 'number', 'minimum': 0})}})
            snapshot = dict(cached_only={'const': True}, as_of={'type': 'number'})
            if self.operation == 'collections.matches':
                result.update(required=['cached_only', 'as_of', 'requested', 'found', 'missing', 'items'],
                              properties=dict(snapshot, stable_only={'const': True}, **group))
            else:
                group.update(goal_met={'type': 'boolean'}, reused=count, protocol=filters['protocol'],
                             countries={'type': 'array', 'items': {'type': 'string'}})
                groups = {'type': 'array', 'minItems': 1, 'maxItems': MATCH_GROUP_LIMIT, 'items': {
                    'type': 'object', 'required': list(group),
                    'properties': dict(group, stable_only={'const': True}, sort=filters['sort'],
                                       max_latency_ms=filters['max_latency_ms'])}}
                snapshot.update(collection_id={'type': 'string'}, profile_id={'type': 'string'},
                                profile_revision={'type': 'integer'}, requests={'const': 0}, bytes={'const': 0},
                                elapsed_s={'type': 'number'}, groups=groups)
                result.update(required=list(snapshot), properties=snapshot)
        if self.operation == 'checks.plan':
            notes.append('Requires jobs.submit and read.results. No probes or source requests. '
                         'Confirm within 60 seconds by adding plan_id and confirm_plan=true to the same body on checks.run')
        if self.operation in ('checks.plan', 'checks.run'):
            schema = out['requestBody']['content']['application/json']['schema']
            preview = self.operation == 'checks.plan'
            _signed_limits(schema, out['responses']['200' if preview else '202'], preview=preview)
            notes.append('Optional region selects signed limits already trusted locally. Review one private '
                         'queue of up to 500 items and include confirm_region=true with the plan confirmation'
                         + ('.' if preview else ''))
            advance = schema['properties']['advance_from']
            advance.update(pattern='^job-[0-9a-f]{16}$',
                           description='Last completed private queue. Repeat the original plan options. '
                           'Requires jobs.read, a new preview and confirmation. Shares the original budget.')
        if self.operation in ('jobs.outage_retry_plan', 'jobs.outage_retry'):
            _outage_schema(out, preview=self.operation == 'jobs.outage_retry_plan')
            notes.append('Loopback only. Requires an installed API key without pool restrictions and with '
                         'jobs.control, jobs.read, jobs.submit, read.results and read.results.detail. '
                         'Review the original queue positions and remaining limits. Confirm within 120 seconds '
                         'with the same key. Repeat the same confirmation and Idempotency-Key to recover a receipt')
        if self.operation in ('jobs.resume_plan', 'jobs.resume_region'):
            _resume_schema(out, preview=self.operation == 'jobs.resume_plan')
            notes.append('Requires the original API key with unchanged grants including jobs.control, jobs.read, '
                         'jobs.submit and read.results. No new members or budget. '
                         'A service delay returns no plan_id. Review the signed warning and remaining balance '
                         'before confirming the single-use preview within 60 seconds')
        if self.operation == 'jobs.outage_retry':
            notes.append('A new submission requires Idempotency-Key and the unchanged approval')
        elif self.mutating:
            notes.append('mutation: Idempotency-Key is required, If-Match or body revision '
                         'guards concurrent changes')
        if self.async_job:
            notes.append('long operation: 202 with a job id, the request is not held')
        if self.sse:
            notes.append('text/event-stream with the same cursor scheme as the listings')
        if self.legacy_token:
            notes.append('deprecated compatibility path: ?token= is accepted for reads only')
        if self.sensitive:
            notes.append('extra permission needed: ' + ', '.join(
                f'{name} requires {permission}' for name, permission in self.sensitive))
        if notes:
            out['description'] = '. '.join(notes)
        return out

    def responses(self):
        codes = ['400', '401', '403', '404', '429'] if not self.mutating else [
            '400', '401', '403', '404', '409', '413', '429']
        if self.operation in ('jobs.get', 'jobs.progress'):
            codes.extend(('409', '503'))
        if self.operation == 'collections.matches':
            codes.append('503')
        if self.operation == 'collections.matches_batch':
            codes.extend(('413', '503'))
        if self.operation in ('checks.plan', 'jobs.resume_plan', 'jobs.resume_region',
                              'jobs.outage_retry_plan', 'jobs.outage_retry'):
            codes = ['400', '401', '403', '404', '409', '413', '429', '503']
        if self.sse:
            return {'200': {'description': 'event stream, text/event-stream'},
                    **{code: error_response() for code in codes}}
        success = '202' if self.async_job else '200'
        result = {success: {'description': 'job id and location' if self.async_job else 'result',
                            'content': {'application/json': {'schema': {'type': 'object'}}}}}
        if self.paginated or self.operation in ('jobs.progress', 'jobs.get', 'collections.matches'):
            result['304'] = {'description': 'not modified, see ETag'}
        return {**result, **{code: error_response() for code in codes}}


def error_response():
    return {'description': 'documented error with a stable E_* code',
            'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Error'}}}}


def _outage_schema(out, *, preview):
    job = {'type': 'string', 'pattern': '^job-[0-9a-f]{16}$'}
    approval = {'type': 'string', 'pattern': '^api1[.][0-9]{1,12}[.][0-9a-f]{64}$'}
    text = {'type': 'string'}
    number = {'type': 'integer', 'minimum': 1}
    fields = dict(job_id=job, collection_id=text)
    out['parameters'][0]['schema'] = job
    if preview:
        counts = dict.fromkeys(('http_502', 'http_503', 'http_504', 'passed', 'transport',
                                'pending', 'rate_limit', 'other', 'excluded'), {'type': 'integer', 'minimum': 0})
        limits = dict(max_items=dict(number, maximum=10), max_requests=dict(number, maximum=20),
                      max_bytes=dict(number, maximum=2097152), workers={'const': 1},
                      rate={'type': 'number', 'exclusiveMinimum': 0, 'maximum': 1},
                      max_seconds={'type': 'number', 'exclusiveMinimum': 0, 'maximum': 60})
        fields.update(profile_id=text, profile_revision=number, targets=number, approval=approval,
                      expires_at={'type': 'integer'}, min_host_interval_s={'type': 'number', 'minimum': 1},
                      positions={'type': 'array', 'minItems': 1, 'maxItems': 10, 'uniqueItems': True,
                                 'items': dict(number, maximum=500)},
                      counts={'type': 'object', 'required': list(counts), 'properties': counts},
                      limits={'type': 'object', 'required': list(limits), 'properties': limits})
    else:
        body = out['requestBody']['content']['application/json']['schema']
        body.update(required=['approval', 'confirm'], properties=dict(approval=approval, confirm={'const': True}))
        fields.update(parent_job_id=job, state={'const': 'queued'}, items=dict(number, maximum=10))
    response = out['responses']['200' if preview else '202']
    response['content']['application/json']['schema'].update(required=list(fields), properties=fields)


def _signed_limits(schema, response, *, preview):
    selection = schema['properties']['region']
    selection.update(additionalProperties=False, required=['country', 'revision'],
                     description='Installed check limits only. Independent of the countries filter.')
    selection['properties']['country']['pattern'] = '^[A-Za-z]{2}$'
    rules = {'want': {'maximum': 500}, 'advance_from': False,
             'budget': {'properties': {'max_items': {'maximum': 500, 'default': 500}}}}
    region = {'properties': rules}
    schema['dependentSchemas'] = {'region': region}
    if not preview:
        schema['properties']['confirm_region']['const'] = True
        schema['dependentRequired'] = {'confirm_region': ['region']}
        rules.update(private_find={'const': True}, no_sources={'const': True}, confirm_plan={'const': True},
                     plan_id={'pattern': '^[a-f0-9]{48}$'}, require_robots=False, local_input_ids=False)
        region['required'] = ['private_find', 'no_sources', 'collection_id', 'profile_id', 'profile_revision',
                              'want', 'plan_id', 'confirm_plan', 'confirm_region']
    result = response['content']['application/json']['schema']
    result.setdefault('properties', {})['region'] = _region_schema(preview)


def _region_schema(preview):
    digest = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}
    options = {'workers': {'type': 'integer'}, 'rate': {'type': 'integer'}, 'timeout': {'type': 'number'},
               'max_bytes': {'type': 'integer'}, 'request_profile': {'type': 'string'}}
    limits = {'type': 'object', 'required': list(options), 'properties': options}
    fields = {'country': {'type': 'string', 'pattern': '^[A-Z]{2}$'}, 'revision': {'type': 'integer'},
              'publisher_sha256': digest, 'release_sha256': digest, 'expires_at': {'type': 'integer'}, 'options': limits}
    if preview:
        fields.update(effective=limits, warning={'type': 'object', 'required': ['en', 'ru'],
                                               'properties': {'en': {'type': 'string'}, 'ru': {'type': 'string'}}})
    return {'type': 'object', 'required': list(fields), 'properties': fields}


def _resume_schema(out, *, preview):
    result = out['responses']['200']['content']['application/json']['schema']
    count = {'type': 'integer', 'minimum': 0}
    cost = {'type': 'object', 'required': ['requests', 'bytes', 'seconds'],
            'properties': {'requests': count, 'bytes': count, 'seconds': {'type': 'number', 'minimum': 0}}}
    fields = {'job_id': {'type': 'string'}, 'collection_id': {'type': 'string'}, 'spent': cost,
              'budget_remaining': cost}
    token = {'type': 'string', 'pattern': '^[a-f0-9]{48}$'}
    if preview:
        fields.update(state={'const': 'paused'}, stop_reason={'type': 'string'}, last_seq=count,
                      profile_id={'type': 'string'}, profile_revision=count, protocol={'type': 'string'},
                      countries={'type': 'array', 'items': {'type': 'string'}}, want=count, found_at_pause=count,
                      checked=count, pending=count, pending_positions={'type': 'array', 'maxItems': 500,
                          'items': {'type': 'integer', 'minimum': 1, 'maximum': 500}},
                      last_pass=cost, reservation=cost, conservative={'type': 'boolean'},
                      budget={'type': 'object', 'additionalProperties': {'type': 'number'}},
                      region=_region_schema(True), as_of={'type': 'number'}, expires_at={'type': 'number'},
                      can_resume={'type': 'boolean'}, next_attempt_at={'type': ['number', 'null']})
        result['if'] = {'properties': {'can_resume': {'const': True}}}
        result['then'] = {'required': ['plan_id']}
        result['else'] = {'properties': {'plan_id': False}}
    else:
        request = out['requestBody']['content']['application/json']['schema']
        request['required'] = list(request['properties'])
        request['properties'].update(plan_id=token, confirm_resume={'const': True}, confirm_region={'const': True})
        fields.update(state={'const': 'queued'}, resume_confirmed={'const': True}, approved_seq=count)
    result.update(required=list(fields), properties=fields)
    if preview:
        fields['plan_id'] = token


def _path_schema():
    index = {'type': 'integer', 'minimum': 1, 'maximum': 20}
    count = {'type': 'integer', 'minimum': 0, 'maximum': 500}
    groups = ['recovered', 'still_failing', 'unconfirmed']
    failures = ['connection', 'device_network', 'http_502', 'http_503', 'http_504']
    row = dict(service=index, item=dict(count, minimum=1), outcome={'enum': groups},
               first_run=index, first_failure={'enum': failures})
    item = {'type': 'object', 'required': list(row), 'properties': dict(
        row, last_run=index, last_pass_run=index, last_result={'enum': [*failures, 'passed', 'rate_limit', 'inconclusive']})}
    page = dict(version={'const': 1}, service=index, services=index, queue_size=dict(count, minimum=1),
                state={'enum': ['paused', 'partial', 'succeeded']}, runs=index,
                last_run={'enum': ['NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE',
                                   'INCONCLUSIVE', 'RATE_LIMITED', 'complete', 'partial']},
                unavailable_runs={'type': 'array', 'maxItems': 20, 'uniqueItems': True, 'items': index},
                counts={'type': 'object', 'required': groups, 'properties': dict.fromkeys(groups, count)},
                total=count, offset=dict(count, maximum=499), limit=dict(count, minimum=1, maximum=100),
                source={'type': 'string', 'pattern': '^[0-9a-f]{64}$'},
                next_cursor={'type': ['string', 'null'], 'maxLength': 160},
                items={'type': 'array', 'maxItems': 100, 'items': item})
    return {'type': 'object', 'required': list(page), 'properties': dict(
        page, wait_until={'type': 'number'}, stop_service=index, http_status={'enum': [429, 502, 503, 504]})}


ROUTES = (
    # --- service ------------------------------------------------------------
    Route('GET', '/v1/service', 'service.state', 'read.status',
          'service version, queue and the pools allowed for this key', tags=('service',)),
    Route('GET', '/v1/version', 'service.version', None, 'product and API version',
          anonymous=True, tags=('service',)),
    Route('GET', '/v1/capabilities', 'service.capabilities', 'read.status',
          'what this installation supports, including the network model', tags=('service',)),
    Route('GET', '/v1/health', 'service.health', None, 'liveness without scope data',
          anonymous=True, tags=('service',)),
    Route('GET', '/v1/readiness', 'service.readiness', 'read.status',
          'readiness of the service layer', tags=('service',)),
    Route('GET', '/v1/queue', 'service.queue', 'read.status', 'queue depth and capacity',
          tags=('service',)),
    Route('GET', '/v1/audit', 'audit.list', 'admin.audit', 'local audit log of key operations',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),

    # --- keys ---------------------------------------------------------------
    Route('GET', '/v1/keys', 'keys.list', 'admin.keys', 'list keys, never their secrets',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),
    Route('POST', '/v1/keys', 'keys.create', 'admin.keys',
          'create a key; the secret is returned once and never again', mutating=True,
          body=KEY_BODY, tags=('keys',)),
    Route('GET', '/v1/keys/{id}', 'keys.get', 'admin.keys', 'one key with its metadata',
          tags=('keys',)),
    Route('PATCH', '/v1/keys/{id}', 'keys.update', 'admin.keys', 'rename or re-document a key',
          mutating=True, revisioned=True,
          body=(Field('name', 'string', max_len=128), Field('purpose', 'string', max_len=256),
                Field('expires_at', 'float', minimum=0),
                Field('revision', 'int', minimum=1)), tags=('keys',)),
    Route('POST', '/v1/keys/{id}/rotate', 'keys.rotate', 'admin.keys', 'rotate the secret of a key',
          mutating=True,
          body=(Field('rotation_grace_seconds', 'int', minimum=0, maximum=86400, default=0),),
          tags=('keys',)),
    Route('POST', '/v1/keys/{id}/revoke', 'keys.revoke', 'admin.keys',
          'revoke a key for good; its metadata and audit trail stay', mutating=True, body=(),
          tags=('keys',)),
    Route('POST', '/v1/keys/{id}/disable', 'keys.disable', 'admin.keys',
          'stop the use of a key without destroying it', mutating=True, body=(), tags=('keys',)),
    Route('POST', '/v1/keys/{id}/enable', 'keys.enable', 'admin.keys', 'enable a disabled key',
          mutating=True, body=(), tags=('keys',)),
    Route('DELETE', '/v1/keys/{id}', 'keys.delete', 'admin.keys', 'delete a revoked key',
          mutating=True, body=(), tags=('keys',)),
    Route('GET', '/v1/subscriptions', 'subscriptions.list', 'admin.keys', 'subscription secrets',
          paginated=True, query=PAGE_QUERY, tags=('keys',)),
    Route('POST', '/v1/subscriptions', 'subscriptions.create', 'admin.keys',
          'create a narrow read-only subscription secret with expiry', mutating=True,
          body=SUBSCRIPTION_BODY, tags=('keys',)),
    Route('POST', '/v1/subscriptions/{id}/revoke', 'subscriptions.revoke', 'admin.keys',
          'revoke a subscription secret', mutating=True, body=(), tags=('keys',)),

    # --- collections --------------------------------------------------------
    Route('GET', '/v1/collections', 'collections.list', 'collections.read',
          'collections inside the scope of the key', paginated=True, query=PAGE_QUERY,
          tags=('collections',)),
    Route('POST', '/v1/collections', 'collections.create', 'collections.write', 'create a collection',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128),
                Field('kind', 'string', choices=('public', 'own'), default='own'),
                Field('allow_private', 'bool', default=False)), tags=('collections',)),
    Route('GET', '/v1/collections/{id}', 'collections.get', 'collections.read', 'one collection',
          scope=(('collection', 'id'),), tags=('collections',)),
    Route('PATCH', '/v1/collections/{id}', 'collections.update', 'collections.write',
          'rename or archive a collection', mutating=True, revisioned=True,
          scope=(('collection', 'id'),),
          body=(Field('name', 'string', max_len=128), Field('allow_private', 'bool'),
                Field('archived', 'bool'), Field('revision', 'int', minimum=1)),
          tags=('collections',)),
    Route('DELETE', '/v1/collections/{id}', 'collections.archive', 'collections.write',
          'archive a collection without deleting its members', mutating=True, revisioned=True,
          scope=(('collection', 'id'),), body=(Field('revision', 'int', minimum=1),),
          tags=('collections',)),
    Route('GET', '/v1/collections/{id}/matches', 'collections.matches', 'read.results.detail',
          'fresh saved matches for one private collection without scheduling checks',
          scope=(('collection', 'id'),), tags=('collections', 'results'),
          query=MATCH_PROFILE + MATCH_FILTERS),
    Route('POST', '/v1/collections/{id}/matches/batch', 'collections.matches_batch', 'read.results.detail',
          'compare saved private matches from one collection and profile in a single read',
          scope=(('collection', 'id'),), tags=('collections', 'results'), body=MATCH_BATCH_BODY),
    Route('GET', '/v1/collections/{id}/members', 'collections.members', 'collections.read',
          'members of one collection', paginated=True, query=PAGE_QUERY,
          scope=(('collection', 'id'),), tags=('collections',)),
    Route('POST', '/v1/collections/{id}/members', 'collections.member_add', 'collections.write',
          'add an endpoint to a collection', mutating=True, scope=(('collection', 'id'),),
          body=(Field('endpoint', 'string', required=True, max_len=512),
                Field('origin', 'string', max_len=64, default='manual')), tags=('collections',)),
    Route('DELETE', '/v1/collections/{id}/members/{endpoint_id}', 'collections.member_remove',
          'collections.write', 'remove a member of one collection only', mutating=True,
          scope=(('collection', 'id'),), body=(), tags=('collections',)),
    # ``allow_private_endpoints`` is the same explicit, recorded choice the CLI
    # has as ``--allow-private-endpoints``: without it ``importer.DEFAULT_POLICY``
    # refuses hostnames, private addresses and the RFC 5737 ranges, so a user's
    # own gateway list was accepted by the form and dropped by the importer.
    # The choice is written to the audit log.
    Route('POST', '/v1/collections/{id}/imports/preview', 'imports.preview', 'import.read',
          'validate an import without changing anything', scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('stage_for_run', 'bool', allow_bool_strings=False),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('allow_private_endpoints', 'bool'),
                Field('mapping', 'object', shape=(Field('endpoint', 'string', max_len=64),
                                                  Field('country', 'string', max_len=64)))),
          tags=('collections',)),
    Route('POST', '/v1/collections/{id}/imports', 'imports.commit', 'import.commit',
          'commit an import into one collection', mutating=True, async_job=True,
          scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('stage_for_run', 'bool', allow_bool_strings=False),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('mode', 'string', choices=('merge', 'replace'), default='merge'),
                Field('allow_private_endpoints', 'bool'),
                Field('allow_partial', 'bool'),
                Field('revision', 'int', minimum=1), Field('preview_digest', 'string', max_len=128)),
          tags=('collections',)),
    Route('POST', '/v1/collections/{id}/merge', 'collections.merge', 'collections.write',
          'merge the members of another collection into this one', mutating=True, async_job=True,
          scope=(('collection', 'id'), ('collection', 'from_collection_id')),
          body=(Field('from_collection_id', 'string', required=True, max_len=128),
                Field('revision', 'int', minimum=1)), tags=('collections',)),
    Route('POST', '/v1/collections/{id}/replace', 'collections.replace', 'collections.write',
          'replace the members of one collection', mutating=True, async_job=True,
          scope=(('collection', 'id'),),
          body=(Field('format', 'string', choices=('txt', 'uri', 'csv', 'json'), default='txt'),
                Field('content', 'string', required=True, max_len=8 * 1024 * 1024),
                Field('allow_private_endpoints', 'bool'),
                Field('revision', 'int', minimum=1)), tags=('collections',)),

    # --- sources ------------------------------------------------------------
    Route('GET', '/v1/sources/catalog', 'sources.catalog', 'sources.read',
          'catalog with an honest support status per entry', paginated=True,
          query=SOURCE_QUERY, tags=('sources',)),
    Route('GET', '/v1/sources', 'sources.list', 'sources.read', 'configured sources',
          paginated=True, query=SOURCE_QUERY, tags=('sources',)),
    Route('GET', '/v1/sources/{id}', 'sources.get', 'sources.read', 'one source with provenance',
          tags=('sources',)),
    Route('POST', '/v1/sources', 'sources.create', 'sources.write', 'define a custom source',
          mutating=True,
          body=(Field('url', 'string', required=True, max_len=2048),
                Field('format', 'string', required=True,
                      choices=('text', 'json', 'csv', 'page_json', 'html')),
                Field('collection_id', 'string', max_len=128),
                Field('interval_minutes', 'int', minimum=1, maximum=10080),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024 * 1024)),
          tags=('sources',)),
    Route('PATCH', '/v1/sources/{id}', 'sources.update', 'sources.write',
          'update a source definition', mutating=True, revisioned=True,
          body=(Field('url', 'string', max_len=2048),
                Field('format', 'string', choices=('text', 'json', 'csv', 'page_json', 'html')),
                Field('interval_minutes', 'int', minimum=1, maximum=10080),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024 * 1024),
                Field('revision', 'int', minimum=1)), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/enable', 'sources.enable', 'sources.write', 'enable a source',
          mutating=True, body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/disable', 'sources.disable', 'sources.write', 'disable a source',
          mutating=True, body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/refresh/preview', 'sources.refresh_preview', 'sources.read',
          'what a refresh would fetch, without fetching', body=(), tags=('sources',)),
    Route('POST', '/v1/sources/{id}/refresh', 'sources.refresh', 'sources.write',
          'schedule a refresh job', mutating=True, async_job=True,
          body=(Field('collection_id', 'string', max_len=128), Field('delta', 'bool'),
                Field('force', 'bool')), tags=('sources',)),
    Route('GET', '/v1/sources/{id}/refresh/{job_id}', 'sources.refresh_status', 'sources.read',
          'state of a refresh job', tags=('sources',)),
    # F21: the comparison.  These are reads -- nothing is collected, nothing is
    # measured and no address is contacted -- so they need ``sources.read`` and
    # answer 200 with the report rather than 202 with a job id.
    Route('POST', '/v1/sources/compare', 'sources.compare', 'sources.read',
          'compare publishers inside one cohort: overlap, unique contribution, cost, bias',
          body=COMPARE_BODY, tags=('sources',)),
    Route('POST', '/v1/sources/compare/suppliers', 'sources.compare_suppliers', 'sources.read',
          'compare two of your own suppliers on identical terms',
          body=COMPARE_BODY + (Field('left', 'string', required=True, max_len=128),
                               Field('right', 'string', required=True, max_len=128)),
          tags=('sources',)),
    Route('POST', '/v1/sources/compare/cohorts', 'sources.compare_cohorts', 'sources.read',
          'compare the same sources across several windows, and say why they are not one number',
          body=COMPARE_BODY + (Field('cohorts', 'list', required=True, min_items=2, max_items=32,
                                     shape=COHORT_FIELDS),),
          tags=('sources',)),

    # --- profiles -----------------------------------------------------------
    Route('GET', '/v1/profiles/presets', 'profiles.presets', 'profiles.read',
          'preset target sets available for a profile', tags=('profiles',)),
    Route('GET', '/v1/profiles', 'profiles.list', 'profiles.read', 'named profiles and revisions',
          paginated=True, query=PAGE_QUERY, tags=('profiles',)),
    Route('POST', '/v1/profiles', 'profiles.create', 'profiles.write', 'create a profile',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128),
                Field('targets', 'list', required=True, min_items=1, max_items=64),
                Field('rule', 'string', choices=('all', 'any', 'at_least_k'), default='all'),
                Field('k', 'int', minimum=1, maximum=64),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('timeout_s', 'int', minimum=1, maximum=600),
                Field('attempts', 'int', minimum=1, maximum=10),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024),
                Field('parent_id', 'string', max_len=128)), tags=('profiles',)),
    Route('GET', '/v1/profiles/{id}', 'profiles.get', 'profiles.read', 'one profile revision',
          tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/versions', 'profiles.update_version', 'profiles.write',
          'store a new revision of a profile', mutating=True,
          body=(Field('targets', 'list', max_items=64),
                Field('rule', 'string', choices=('all', 'any', 'at_least_k')),
                Field('k', 'int', minimum=1, maximum=64),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('timeout_s', 'int', minimum=1, maximum=600),
                Field('attempts', 'int', minimum=1, maximum=10),
                Field('max_bytes', 'int', minimum=1, maximum=1024 * 1024),
                Field('revision', 'int', minimum=1)), tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/clone', 'profiles.clone', 'profiles.write', 'clone a profile',
          mutating=True, body=(Field('name', 'string', required=True, max_len=128),),
          tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/archive', 'profiles.archive', 'profiles.write',
          'archive a profile', mutating=True, body=(), tags=('profiles',)),
    Route('POST', '/v1/profiles/{id}/validate', 'profiles.validate', 'profiles.read',
          'validate a profile against the current rules', body=(), tags=('profiles',)),

    # --- checks and jobs ----------------------------------------------------
    Route('POST', '/v1/checks/collect', 'checks.collect', 'jobs.submit',
          'collect candidates as a job', mutating=True, async_job=True, body=CHECK_BODY,
          tags=('checks',)),
    Route('POST', '/v1/checks/plan', 'checks.plan', 'jobs.submit',
          'preview a private search using local measurements', body=PRIVATE_PLAN_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/run', 'checks.run', 'jobs.submit',
          'check stored members only or check during or after collection', mutating=True, async_job=True,
          body=RUN_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/check', 'checks.check', 'jobs.submit', 'check endpoints as a job',
          mutating=True, async_job=True, body=CHECK_REUSE_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/recheck', 'checks.recheck', 'jobs.submit', 'recheck results as a job',
          mutating=True, async_job=True, body=CHECK_SEARCH_BODY, tags=('checks',)),
    Route('POST', '/v1/checks/quick-test', 'checks.quick_test', 'jobs.submit',
          'quick test one endpoint as a job, under the common policy', mutating=True, async_job=True,
          body=(COLLECTION_FIELD, Field('endpoint', 'string', required=True, max_len=512),
                Field('profile_id', 'string', max_len=128),
                Field('max_seconds', 'int', minimum=1, maximum=3600)) + CHECK_LIMITS, tags=('checks',)),
    Route('GET', '/v1/jobs', 'jobs.list', 'jobs.read', 'jobs inside the scope of the key',
          paginated=True, query=PAGE_QUERY + (Field('compact', 'bool'),), tags=('jobs',)),
    Route('POST', '/v1/jobs/batch', 'jobs.batch', 'jobs.control',
          'pause, resume or cancel an explicit list of jobs', mutating=True, body=JOB_BATCH_BODY, tags=('jobs',)),
    Route('GET', '/v1/jobs/progress', 'jobs.progress', 'jobs.read',
          'one compact progress snapshot for selected jobs',
          sensitive=(('matches', 'read.results'), ('matches', 'read.results.detail'),
                     ('digest', 'read.results'), ('digest', 'read.results.detail')),
          query=(Field('ids', required=True, max_len=BATCH_LIMIT * 129 - 1),
                 Field('eta', 'bool'), Field('recovery', 'bool'), Field('matches', 'bool'), Field('digest', 'bool'),
                 Field('recurrence', 'bool'), Field('match_limit', 'int', minimum=1, maximum=1000),
                 Field('until_unique', 'int', minimum=1, maximum=1000),
                 Field('min_per_job', 'int', minimum=1, maximum=1000),
                 Field('intersection_want', 'int', minimum=1, maximum=MATCH_TOTAL_LIMIT // 2),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400), STABLE_ONLY,
                 Field('sort', choices=('latency',)), Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('wait_s', 'float', minimum=0, maximum=PROGRESS_WAIT_MAX)), tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}', 'jobs.get', 'jobs.read', 'one job with progress and scope',
          sensitive=(('digest', 'read.results'), ('digest', 'read.results.detail')),
          query=(Field('digest', 'bool'), Field('progress', 'bool'), Field('eta', 'bool'), Field('matches', 'bool'),
                 Field('recovery', 'bool'), Field('recurrence', 'bool'),
                 Field('path_service', 'int', minimum=1, maximum=20),
                 Field('path_limit', 'int', minimum=1, maximum=100), Field('path_cursor', max_len=160),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400), STABLE_ONLY,
                 Field('sort', choices=('latency',)), Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('wait_s', 'float', minimum=0, maximum=PROGRESS_WAIT_MAX)), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/pause', 'jobs.pause', 'jobs.control', 'pause a job',
          mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/outage-retry-plan', 'jobs.outage_retry_plan', 'jobs.control',
          'review saved service refusals in one private queue on loopback', tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/outage-retry', 'jobs.outage_retry', 'jobs.control',
          'confirm the exact reviewed private check after a service interruption',
          mutating=True, async_job=True, tags=('jobs',),
          body=(Field('approval', required=True, max_len=82),
                Field('confirm', 'bool', required=True, allow_bool_strings=False))),
    Route('POST', '/v1/jobs/{id}/resume-plan', 'jobs.resume_plan', 'jobs.control',
          'review the unfinished part of a paused signed private search', tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/resume-region', 'jobs.resume_region', 'jobs.control',
          'approve one more pass of the same signed private search', mutating=True,
          body=(Field('plan_id', required=True, max_len=48),
                Field('last_seq', 'int', required=True, minimum=1, strict_integer=True),
                Field('confirm_resume', 'bool', required=True, allow_bool_strings=False),
                Field('confirm_region', 'bool', required=True, allow_bool_strings=False)), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/resume', 'jobs.resume', 'jobs.control',
          'resume a job without widening its scope', mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/cancel', 'jobs.cancel', 'jobs.control', 'cancel a job',
          mutating=True, body=(), tags=('jobs',)),
    Route('POST', '/v1/jobs/{id}/retry', 'jobs.retry', 'jobs.control', 'retry a job as a new job',
          mutating=True, async_job=True, body=(), tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}/results', 'jobs.results', 'read.results.detail',
          'committed checks in completion order, also requires jobs.read and read.results',
          sse=True, query=(Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT),
                           Field('history', 'bool'),
                           Field('wait_s', 'float', minimum=0, maximum=10)),
          tags=('jobs',)),
    Route('GET', '/v1/jobs/{id}/events', 'jobs.events', 'jobs.read', 'events of one job stream',
          sse=True, query=(Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT)),
          tags=('jobs',)),
    Route('GET', '/v1/events', 'events.system', 'jobs.read', 'events of the system stream',
          sse=True, query=(Field('stream', 'string', max_len=128),
                           Field('cursor', 'string', max_len=512),
                           Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT)),
          tags=('jobs',)),

    # --- results ------------------------------------------------------------
    Route('GET', '/v1/results', 'results.list', 'read.results',
          'results of one scope with cursor pagination, filters and sort', paginated=True,
          legacy_token=True, sensitive=STABILITY_GRANT,
          query=PAGE_QUERY + sort_fields() + (
              Field('include_age', 'bool'), STABLE_ONLY,
              COLLECTION_FIELD, Field('profile_id', 'string', max_len=128),
              Field('profile_revision', 'int', minimum=1), Field('generation', 'string', max_len=128),
              Field('protocol', 'string', choices=canon_protocols(), default='all'),
              Field('country', 'string', max_len=64),
              Field('max_latency_ms', 'int', minimum=0, maximum=600000),
              Field('min_mbps', 'float', minimum=0),
              Field('anonymity', 'string',
                    choices=('any', 'transparent', 'anonymous', 'elite'), default='any'),
              Field('exclude_hosting', 'bool')), tags=('results',)),
    Route('GET', '/v1/results/random', 'results.random', 'read.results', 'random admissible results',
          legacy_token=True, sensitive=STABILITY_GRANT,
          query=sort_fields() + (Field('count', 'int', minimum=1, maximum=100, default=1),
                                 COLLECTION_FIELD, STABLE_ONLY),
          tags=('results',)),
    Route('GET', '/v1/results/top', 'results.top', 'read.results', 'best results of one scope',
          sensitive=STABILITY_GRANT,
          query=sort_fields() + (Field('count', 'int', minimum=1, maximum=MAX_PAGE_LIMIT, default=10),
                                 COLLECTION_FIELD, STABLE_ONLY), tags=('results',)),
    Route('GET', '/v1/results/selection', 'results.selection', 'read.results',
          'results of an explicit selection, bound to its own scope',
          query=sort_fields() + (Field('endpoint_ids', 'string', max_len=8192),
                                 Field('selection_id', 'string', max_len=128), COLLECTION_FIELD),
          tags=('results',)),
    Route('GET', '/v1/results/{id}', 'results.detail', 'read.results.detail',
          'one result with its verdict, age and admission reason', tags=('results',)),
    Route('GET', '/v1/results/{id}/observations', 'results.observations', 'read.results.detail',
          'observations of one result', paginated=True, query=PAGE_QUERY, tags=('results',)),

    # --- pools --------------------------------------------------------------
    Route('GET', '/v1/pools', 'pools.list', 'pools.read', 'pools allowed for the key',
          paginated=True, query=PAGE_QUERY, tags=('pools',)),
    Route('POST', '/v1/pools', 'pools.create', 'pools.write', 'create a named pool',
          mutating=True,
          body=(Field('name', 'string', required=True, max_len=128), COLLECTION_FIELD,
                Field('profile_id', 'string', max_len=128),
                Field('desired', 'int', minimum=1, maximum=100000, default=10),
                Field('reserve', 'int', minimum=0, maximum=100000, default=0),
                Field('minimum', 'int', minimum=0, maximum=100000, default=1),
                Field('policy', 'object', shape=(
                    Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                    Field('countries', 'list', max_items=64), Field('exclude_hosting', 'bool'),
                    Field('cooldown_s', 'int', minimum=0, maximum=86400),
                    Field('quota', 'object', shape=(Field('max_cost', 'float', minimum=0),
                                                    Field('max_requests', 'int', minimum=1)))))),
          tags=('pools',)),
    Route('GET', '/v1/pools/{id}', 'pools.get', 'pools.read', 'one pool with its deficit reason',
          scope=(('pool', 'id'),), tags=('pools',)),
    Route('PATCH', '/v1/pools/{id}', 'pools.update', 'pools.write',
          'change target, reserve or policy', mutating=True, revisioned=True,
          scope=(('pool', 'id'),),
          body=(Field('name', 'string', max_len=128),
                Field('desired', 'int', minimum=1, maximum=100000),
                Field('reserve', 'int', minimum=0, maximum=100000),
                Field('minimum', 'int', minimum=0, maximum=100000),
                Field('policy', 'object', shape=(
                    Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                    Field('countries', 'list', max_items=64), Field('exclude_hosting', 'bool'),
                    Field('cooldown_s', 'int', minimum=0, maximum=86400))),
                Field('revision', 'int', minimum=1)), tags=('pools',)),
    Route('POST', '/v1/pools/{id}/start', 'pools.start', 'pools.write', 'start maintaining a pool',
          mutating=True,
          body=(Field('watch', 'bool', default=True),
                Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                Field('max_seconds', 'int', minimum=1)))),
          scope=(('pool', 'id'),), tags=('pools',)),
    # ``pause`` stops the pool *and* the watch that was started with it: the
    # two are one thing, and a loop that outlived the pool it maintains would
    # refill a pool the user believes is off.
    Route('POST', '/v1/pools/{id}/pause', 'pools.pause', 'pools.write', 'pause a pool',
          mutating=True, body=(), scope=(('pool', 'id'),), tags=('pools',)),
    # A refill reads stored rows and rewrites membership: it is a local, bounded
    # operation, not a measurement.  It used to be declared `async_job` and answer
    # 202 without touching the pool, so the job id pointed at nothing.
    Route('POST', '/v1/pools/{id}/refill', 'pools.refill', 'pools.write',
          'refill this pool from its collection and report what it can serve',
          mutating=True, scope=(('pool', 'id'),),
          body=(Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),),
          tags=('pools',)),
    Route('POST', '/v1/pools/{id}/recheck', 'pools.recheck', 'pools.write',
          'measure the pool collection again as a job', mutating=True, async_job=True,
          body=(Field('protocol', 'string', choices=('all', 'http', 'https', 'socks4', 'socks5')),
                Field('max_seconds', 'int', minimum=1, maximum=86400)),
          scope=(('pool', 'id'),), tags=('pools',)),
    Route('GET', '/v1/pools/{id}/members', 'pools.members', 'pools.read', 'members of a pool',
          paginated=True, query=PAGE_QUERY, scope=(('pool', 'id'),), tags=('pools',)),
    Route('GET', '/v1/pools/{id}/status', 'pools.status', 'pools.read',
          'state, deficit reasons and next attempt', scope=(('pool', 'id'),), tags=('pools',)),

    # --- gateway ------------------------------------------------------------
    Route('GET', '/v1/gateway/bindings', 'gateway.bindings', 'gateway.read',
          'listener and client bindings to pools and generations', tags=('gateway',)),
    Route('POST', '/v1/gateway/bindings', 'gateway.bind', 'gateway.write', 'bind a listener to a pool',
          mutating=True, revisioned=True,
          body=(Field('listener', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('profile_id', 'string', max_len=128),
                Field('generation', 'string', max_len=128),
                Field('session_ttl_s', 'int', minimum=1, maximum=86400),
                Field('revision', 'int', minimum=1)), scope=(('pool', 'pool_id'),),
          tags=('gateway',)),
    Route('GET', '/v1/gateway/listeners', 'gateway.listeners', 'gateway.read',
          'listeners and their bind address', tags=('gateway',)),
    Route('GET', '/v1/gateway/sessions', 'gateway.sessions', 'gateway.read', 'session metadata',
          paginated=True, query=PAGE_QUERY, tags=('gateway',)),
    Route('GET', '/v1/gateway/config', 'gateway.config_get', 'gateway.read',
          'transport and concurrency configuration', tags=('gateway',)),
    Route('PATCH', '/v1/gateway/config', 'gateway.config_set', 'gateway.write',
          'change transport and concurrency configuration; bind addresses stay bounded',
          mutating=True, revisioned=True,
          body=(Field('listen_host', 'string', max_len=64),
                Field('listen_port', 'int', minimum=0, maximum=65535),
                Field('transports', 'list', max_items=8),
                Field('max_per_proxy', 'int', minimum=1, maximum=4096),
                Field('connect_timeout_s', 'int', minimum=1, maximum=600),
                Field('handshake_deadline_s', 'int', minimum=1, maximum=600),
                Field('session_ttl_s', 'int', minimum=1, maximum=86400),
                Field('revision', 'int', minimum=1)), guard='gateway_bind', tags=('gateway',)),

    # --- schedules ----------------------------------------------------------
    Route('GET', '/v1/schedules', 'schedules.list', 'schedules.read', 'schedules',
          paginated=True, query=PAGE_QUERY, tags=('schedules',)),
    Route('POST', '/v1/schedules', 'schedules.create', 'schedules.write', 'create a schedule',
          mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('name', 'string', required=True, max_len=128),
                Field('kind', 'string', required=True,
                      choices=('check', 'refill', 'recheck', 'export', 'source')),
                Field('pool_id', 'string', max_len=128), COLLECTION_FIELD,
                Field('interval_minutes', 'float', minimum=0.1, maximum=10080, required=True),
                Field('window', 'object', shape=(Field('from', 'string', max_len=16),
                                                 Field('to', 'string', max_len=16),
                                                 Field('timezone', 'string', max_len=64))),
                Field('quiet_hours', 'object', shape=(Field('from', 'string', max_len=16),
                                                      Field('to', 'string', max_len=16))),
                Field('budgets', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_bytes', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),
                Field('enabled', 'bool', default=True)), tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}', 'schedules.get', 'schedules.read', 'one schedule',
          tags=('schedules',)),
    Route('PATCH', '/v1/schedules/{id}', 'schedules.update', 'schedules.write', 'update a schedule',
          mutating=True, revisioned=True,
          body=(Field('name', 'string', max_len=128),
                Field('interval_minutes', 'float', minimum=0.1, maximum=10080),
                Field('window', 'object', shape=(Field('from', 'string', max_len=16),
                                                 Field('to', 'string', max_len=16),
                                                 Field('timezone', 'string', max_len=64))),
                Field('budgets', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                                  Field('max_bytes', 'int', minimum=1),
                                                  Field('max_seconds', 'int', minimum=1))),
                Field('revision', 'int', minimum=1)), tags=('schedules',)),
    Route('DELETE', '/v1/schedules/{id}', 'schedules.delete', 'schedules.write', 'delete a schedule',
          mutating=True, body=(), tags=('schedules',)),
    Route('POST', '/v1/schedules/{id}/enable', 'schedules.enable', 'schedules.write',
          'enable a schedule', mutating=True, body=(), tags=('schedules',)),
    Route('POST', '/v1/schedules/{id}/disable', 'schedules.disable', 'schedules.write',
          'disable a schedule', mutating=True, body=(), tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}/next-run', 'schedules.next_run', 'schedules.read',
          'next run with its timezone and window', tags=('schedules',)),
    Route('GET', '/v1/schedules/{id}/counters', 'schedules.counters', 'schedules.read',
          'counters of the last runs', tags=('schedules',)),

    # --- exports ------------------------------------------------------------
    Route('POST', '/v1/exports', 'exports.create', 'export.create',
          'create an export artifact as a job', mutating=True, async_job=True,
          body=(COLLECTION_FIELD, Field('profile_id', 'string', max_len=128),
                Field('profile_revision', 'int', minimum=1),
                Field('kind', 'string', default='selection',
                      choices=('published', 'selection', 'diagnostic')),
                Field('format', 'string', default='json',
                      choices=EXPORT_FORMAT_KEYS),
                Field('endpoint_ids', 'string', max_len=8192),
                Field('include_secrets', 'bool', default=False)),
          sensitive=(('include_secrets', 'export.secret'),), tags=('exports',)),
    Route('GET', '/v1/exports/{id}', 'exports.status', 'read.export.artifact',
          'state of an export artifact', tags=('exports',)),
    Route('GET', '/v1/exports/{id}/compatibility', 'exports.compatibility', 'read.export.artifact',
          'which rows the target client cannot use and why', tags=('exports',)),
    Route('GET', '/v1/exports/{id}/download/{name}', 'exports.download', 'read.export.artifact',
          'download one file of the scope this artifact was created for',
          query=(Field('include_secrets', 'bool', default=False),), raw_body=True,
          sensitive=(('include_secrets', 'export.secret'),), tags=('exports',)),

    # --- reservations -------------------------------------------------------
    Route('POST', '/v1/reservations/acquire', 'reservations.acquire', 'pools.read',
          'take a lease on pool members with a TTL and a bounded count', mutating=True,
          scope=(('pool', 'pool_id'),),
          body=(Field('pool_id', 'string', required=True, max_len=128),
                Field('count', 'int', minimum=1, maximum=64, default=1),
                Field('ttl_s', 'int', minimum=1, maximum=86400, required=True),
                Field('profile_id', 'string', max_len=128),
                Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
                Field('exclude_hosting', 'bool', default=False)), tags=('reservations',)),
    Route('POST', '/v1/reservations/lease', 'reservations.lease', 'pools.read',
          'renew an existing lease', mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('lease_id', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('ttl_s', 'int', minimum=1, maximum=86400, required=True)),
          tags=('reservations',)),
    Route('POST', '/v1/reservations/release', 'reservations.release', 'pools.read',
          'release a lease', mutating=True, scope=(('pool', 'pool_id'),),
          body=(Field('lease_id', 'string', required=True, max_len=128),
                Field('pool_id', 'string', required=True, max_len=128),
                Field('state', 'string', choices=('returned', 'lost', 'consumed'))),
          tags=('reservations',)),
    Route('POST', '/v1/reservations/feedback', 'reservations.feedback', 'pools.write',
          'bounded target-aware feedback; it never changes global reputation', mutating=True,
          scope=(('pool', 'pool_id'),),
          body=(Field('pool_id', 'string', required=True, max_len=128),
                Field('endpoint_id', 'string', required=True, max_len=128),
                Field('ok', 'bool', required=True),
                Field('latency_ms', 'int', minimum=0, maximum=600000),
                Field('target_id', 'string', max_len=128),
                Field('error_code', 'string', max_len=64)), tags=('reservations',)),
)
