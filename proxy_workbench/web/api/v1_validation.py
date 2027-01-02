"""Shared /v1 field definitions and validators for queries, request bodies and batches."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from .v1_contract import MAX_PAGE_LIMIT
from .v1_errors import ApiError, field_error
from proxy_workbench.base.i18n import tr


#: A path segment.  ``@`` is allowed because a profile revision is addressed as
#: ``<profile_id>@<revision>`` (``GET /v1/profiles/{id}``); without it the
#: documented spelling could not even reach the handler that parses it.
ID_PATTERN = re.compile(r'^[A-Za-z0-9._:@-]{1,128}$')


@dataclass(frozen=True)
class Field:
    """One validated parameter.  Unknown parameters are rejected, never ignored."""
    name: str
    kind: str = 'string'          # string, int, float, bool, list, object
    required: bool = False
    default: Any = None
    choices: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    max_len: int = 4096
    max_items: int = 512
    min_items: int = 0
    shape: tuple = ()              # nested fields of an object
    allow_bool_strings: bool = True  # query parameters and legacy request bodies
    strict_integer: bool = False

    def spec(self):
        json_type = {'string': 'string', 'int': 'integer', 'float': 'number',
                     'bool': 'boolean', 'list': 'array', 'object': 'object'}[self.kind]
        out = {'type': json_type}
        if self.required:
            out['description'] = 'required'
        if self.choices:
            out['enum'] = list(self.choices)
        if self.minimum is not None:
            out['minimum'] = self.minimum
        if self.maximum is not None:
            out['maximum'] = self.maximum
        if self.kind == 'string':
            out['maxLength'] = self.max_len
        if self.kind == 'list':
            out['maxItems'] = self.max_items
            if self.min_items:
                out['minItems'] = self.min_items
        if self.shape:
            out['properties'] = {f.name: f.spec() for f in self.shape}
        return out


TRUE_VALUES = ('1', 'true', 'yes', 'on')
FALSE_VALUES = ('0', 'false', 'no', 'off')


def _validate_scalar(field, value):
    if field.kind == 'string':
        if not isinstance(value, str):
            raise field_error(field.name, tr('ожидается строка', 'a string is expected'))
        if len(value) > field.max_len:
            raise field_error(field.name, tr(f'длиннее {field.max_len} символов',
                                              f'longer than {field.max_len} characters'))
        if field.choices and value not in field.choices:
            raise field_error(field.name, ', '.join(field.choices))
        return value
    if field.kind in ('int', 'float'):
        if field.strict_integer and type(value) is not int:
            raise field_error(field.name, 'expected a JSON integer')
        if isinstance(value, str):
            try:
                if field.kind == 'int':
                    if re.fullmatch(r'[+-]?\d+', value) is None:
                        raise ValueError('not an integer')
                    value = int(value)
                else:
                    value = float(value)
            except ValueError:
                raise field_error(field.name, tr('ожидается число', 'a number is expected')) from None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise field_error(field.name, tr('ожидается число', 'a number is expected'))
        try:
            finite = math.isfinite(value)
        except OverflowError:       # An integer that no float can hold.
            finite = False
        if not finite:
            raise field_error(field.name, tr('ожидается конечное число',
                                             'a finite number is expected'))
        if field.kind == 'int':
            if isinstance(value, float) and not value.is_integer():
                raise field_error(field.name, tr('ожидается целое', 'an integer is expected'))
            value = int(value)
        if field.minimum is not None and value < field.minimum:
            raise field_error(field.name, f'>= {field.minimum:g}')
        maximum = 2 ** 63 - 1 if field.maximum is None and field.kind == 'int' else field.maximum
        if maximum is not None and value > maximum:       # The database holds no larger integer.
            raise field_error(field.name, f'<= {maximum:g}')
        return value
    if field.kind == 'bool':
        if field.allow_bool_strings and isinstance(value, str):
            if value.lower() in TRUE_VALUES:
                return True
            if value.lower() in FALSE_VALUES:
                return False
        elif isinstance(value, bool):
            return value
        raise field_error(field.name, 'true или false')
    if field.kind == 'list':
        if not isinstance(value, list):
            raise field_error(field.name, tr('ожидается список', 'a list is expected'))
        if len(value) > field.max_items:
            raise field_error(field.name, f'<= {field.max_items} items')
        if len(value) < field.min_items:
            raise field_error(field.name, tr(f'нужно не меньше {field.min_items} элементов',
                                              f'at least {field.min_items} items are required'),
                              action=tr('пустой набор целей не даёт pass',
                                        'an empty set of targets cannot pass'))
        return value
    if field.kind == 'object':
        if not isinstance(value, dict):
            raise field_error(field.name, tr('ожидается объект', 'an object is expected'))
        return validate_object(field.shape, value, field.name)
    raise field_error(field.name, 'unsupported field type')


def validate_object(fields, data, where='body'):
    """Validate a JSON object against a closed set of fields."""
    if not isinstance(data, dict):
        raise ApiError('E_VALIDATION_SCHEMA', details={'where': where})
    known = {f.name: f for f in fields}
    unknown = sorted(set(data) - set(known))
    if unknown:
        raise ApiError('E_VALIDATION_UNKNOWN_FIELD',
                       action=tr('уберите поле или используйте документированное',
                                 'remove the field or use a documented one'),
                       details={'where': where, 'fields': unknown})
    out = {}
    for f in fields:
        if f.name in data:
            out[f.name] = _validate_scalar(f, data[f.name])
        elif f.required:
            raise field_error(f.name, tr('обязательное поле', 'required field'),
                              action=tr('добавьте поле', 'add the field'))
        elif f.default is not None:
            out[f.name] = f.default
    return out


def parse_query_fields(fields, query, *, extra=()):
    """Validate a query string against a closed set of parameters."""
    values = {key: items[-1] for key, items in parse_qs(query, keep_blank_values=True).items()
              if items}
    known = {f.name: f for f in fields}
    known.update({name: Field(name, 'string', max_len=4096) for name in extra})
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise ApiError('E_VALIDATION_UNKNOWN_FIELD',
                       action=tr('уберите параметр или используйте документированный',
                                 'remove the parameter or use a documented one'),
                       details={'where': 'query', 'fields': unknown})
    return {name: _validate_scalar(known[name], text) for name, text in values.items()}


PAGE_QUERY = (Field('cursor', 'string', max_len=512),
              Field('limit', 'int', minimum=1, maximum=MAX_PAGE_LIMIT))
SOURCE_QUERY = (Field('cursor', 'string', max_len=512),
                Field('limit', 'int', minimum=1, maximum=500),
                Field('offset', 'int', minimum=0, maximum=100000),
                Field('q', 'string', max_len=200),
                *(Field(name, 'string', max_len=100) for name in
                  ('set', 'category', 'protocol', 'format', 'access', 'state', 'sort')))
COLLECTION_FIELD = Field('collection_id', 'string', max_len=128)
BATCH_ACTIONS = ('pause', 'resume', 'cancel')
BATCH_LIMIT = 50
DIGEST_LIMIT = 20
PROGRESS_WAIT_MAX = 15
JOB_BATCH_BODY = (Field('action', required=True, choices=BATCH_ACTIONS),
                  Field('job_ids', 'list', required=True, min_items=1, max_items=BATCH_LIMIT))


def progress_ids(value):
    if not isinstance(value, str) or not 1 <= len(value) <= BATCH_LIMIT * 129 - 1:
        raise field_error('ids', 'expected a bounded comma-separated list of job IDs')
    ids = value.split(',')
    if (len(ids) > BATCH_LIMIT or len(ids) != len(set(ids))
            or any(not ID_PATTERN.fullmatch(job_id) for job_id in ids)):
        raise field_error('ids', f'expected 1 to {BATCH_LIMIT} distinct job IDs')
    return ids


def validate_job_batch(data):
    """Reject the entire malformed selection before the first state change."""
    body = validate_object(JOB_BATCH_BODY, data)
    ids = body['job_ids']
    if any(type(value) is not str or not ID_PATTERN.fullmatch(value) for value in ids):
        raise field_error('job_ids', 'expected valid job identifiers')
    if len(set(ids)) != len(ids):
        raise field_error('job_ids', 'duplicate job identifier')
    return body


def canon_sorts():
    """Closed sort list, taken from the engine so API and CLI cannot diverge."""
    try:
        from proxy_workbench.proxies.checks.engine import SORTS
        return tuple(SORTS)
    except Exception:  # pragma: no cover - only when the engine is unavailable
        return ('recommended', 'quality', 'speed', 'stability', 'uptime', 'bandwidth')


def canon_protocols():
    try:
        from proxy_workbench.proxies.checks.engine import PROTOCOLS
        return tuple(PROTOCOLS)
    except Exception:  # pragma: no cover
        return ('all', 'http', 'https', 'socks4', 'socks5')


def sort_fields():
    return (Field('sort', 'string', choices=canon_sorts(), default=None),
            Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400),
            Field('include_unknown', 'bool'),
            Field('include_stale', 'bool'))


STABLE_ONLY = Field('stable_only', 'bool')
STABILITY_GRANT = (('stable_only', 'read.results.detail'),)

MATCH_GROUP_LIMIT = 8
MATCH_TOTAL_LIMIT = 1000
MATCH_PROFILE = (Field('profile_id', max_len=128, required=True),
                 Field('profile_revision', 'int', minimum=1, maximum=2**31 - 1, required=True))
MATCH_FILTERS = (Field('want', 'int', minimum=1, maximum=MATCH_TOTAL_LIMIT, required=True),
                 Field('countries', max_len=512), Field('protocol', choices=canon_protocols()),
                 Field('min_valid_seconds', 'int', minimum=0, maximum=86400, default=0),
                 Field('max_latency_ms', 'float', minimum=0, maximum=600000),
                 Field('sort', choices=('latency',)), STABLE_ONLY,
                 Field('max_items', 'int', minimum=1, maximum=5000, default=5000))
MATCH_BATCH_BODY = MATCH_PROFILE + (Field('groups', 'list', required=True, min_items=1, max_items=MATCH_GROUP_LIMIT),)


def validate_match_batch(data):
    """Validate all selections before opening a private snapshot."""
    body = validate_object(MATCH_BATCH_BODY, data)
    groups = []
    for index, group in enumerate(body['groups']):
        location = f'groups[{index}]'
        try:
            if isinstance(group, dict) and 'stable_only' in group and type(group['stable_only']) is not bool:
                raise field_error('stable_only', 'expected a boolean')
            groups.append(validate_object(MATCH_FILTERS, group, location))
        except ApiError as exc:
            exc.details['where'] = location
            raise
    if sum(group['want'] for group in groups) > MATCH_TOTAL_LIMIT:
        raise field_error('groups', f'combined want must be <= {MATCH_TOTAL_LIMIT}')
    return dict(body, groups=groups)


# These are per-job ceilings. An API caller may reduce the checker's
# default concurrency and pacing without changing the server's own quotas.
CHECK_LIMITS = (Field('max_per_host', 'int', minimum=1, maximum=20),
                Field('workers', 'int', minimum=1, maximum=128),
                Field('rate', 'int', minimum=1, maximum=100))
CHECK_BODY = (COLLECTION_FIELD,
              Field('profile_id', 'string', max_len=128),
              Field('profile_revision', 'int', minimum=1),
              Field('mode', 'string', choices=('collect_only', 'tcp', 'basic', 'full')),
              Field('want', 'int', minimum=1, maximum=100000),
              Field('max_seconds', 'int', minimum=1, maximum=86400),
              Field('budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                               Field('max_bytes', 'int', minimum=1),
                                               Field('max_items', 'int', minimum=1),
                                               Field('max_seconds', 'int', minimum=1),
                                               Field('max_cost', 'float', minimum=0))),
              Field('notes', 'string', max_len=512))
# Only multi-address checks can count distinct hosts or pause between ports.
# The API worker does not run an exit judge.
CHECK_SEARCH_BODY = CHECK_BODY + CHECK_LIMITS + (
    Field('protocol', 'string', choices=canon_protocols()),
    Field('count_what', choices=('endpoint', 'ip')),
    Field('cancel_on_goal', 'bool'),
    Field('min_host_interval_s', 'float', minimum=0, maximum=86400),
)
CHECK_REUSE_BODY = CHECK_SEARCH_BODY + (Field('reuse_fresh', 'bool'),)
REGION_FIELD = Field('region', 'object', shape=(
    Field('country', required=True, max_len=2),
    Field('revision', 'int', required=True, minimum=1, maximum=2**53 - 1, strict_integer=True),
))
RUN_BODY = CHECK_REUSE_BODY + (
    REGION_FIELD, Field('confirm_region', 'bool', allow_bool_strings=False),
    Field('local_input_ids', 'list', min_items=1, max_items=128),
    Field('require_robots', 'bool', allow_bool_strings=False),
    Field('private_find', 'bool', allow_bool_strings=False),
    Field('plan_id', max_len=48),
    Field('advance_from', max_len=20),
    Field('confirm_plan', 'bool', allow_bool_strings=False),
    Field('countries', 'string', max_len=512),
    Field('no_sources', 'bool', allow_bool_strings=False),
    Field('check_as_collected', 'bool', allow_bool_strings=False),
    Field('prioritize_sources', 'bool'),
    Field('collect_budget', 'object', shape=(Field('max_requests', 'int', minimum=1),
                                            Field('max_bytes', 'int', minimum=1),
                                            Field('max_items', 'int', minimum=1))),
)
PRIVATE_PLAN_BODY = (
    REGION_FIELD,
    Field('advance_from', max_len=20),
    Field('private_find', 'bool', allow_bool_strings=False),
    Field('no_sources', 'bool', allow_bool_strings=False),
    COLLECTION_FIELD, Field('profile_id', max_len=128), Field('profile_revision', 'int', minimum=1, maximum=2**31 - 1),
    Field('want', 'int', minimum=1, maximum=1000),
    Field('countries', max_len=512), Field('protocol', choices=canon_protocols()),
    Field('workers', 'int', minimum=1, maximum=64), Field('rate', 'int', minimum=1, maximum=100),
    Field('max_seconds', 'int', minimum=1, maximum=86400),
    Field('budget', 'object', shape=(Field('max_items', 'int', minimum=1, maximum=5000),
                                     Field('max_requests', 'int', minimum=1, maximum=1000000),
                                     Field('max_bytes', 'int', minimum=1, maximum=1024**3),
                                     Field('max_seconds', 'int', minimum=1, maximum=86400))),
)
#: One cohort of F21: a window, one profile revision and one admission
#: threshold.  A comparison is only meaningful inside one of these, and the
#: route that takes several says so instead of averaging them.
COHORT_FIELDS = (Field('start', 'float', minimum=0), Field('end', 'float', minimum=0),
                 Field('profile_id', 'string', max_len=128),
                 Field('profile_revision', 'int', minimum=1),
                 Field('collection_id', 'string', max_len=128),
                 Field('min_success', 'float', minimum=0, maximum=1),
                 Field('label', 'string', max_len=128))
#: The three F21 routes share one body so the same question cannot be answered
#: with different terms depending on which route the client happened to pick.
COMPARE_BODY = (Field('sources', 'list', required=True, min_items=1, max_items=256,
                      max_len=128),
                Field('start', 'float', minimum=0), Field('end', 'float', minimum=0),
                Field('profile_id', 'string', max_len=128),
                Field('profile_revision', 'int', minimum=1),
                Field('collection_id', 'string', max_len=128),
                Field('min_success', 'float', minimum=0, maximum=1),
                Field('family_jaccard', 'float', minimum=0, maximum=1),
                Field('sample_floor', 'int', minimum=0, maximum=1000000),
                Field('survival', 'bool'),
                Field('survival_windows', 'int', minimum=2, maximum=64),
                Field('cohort', 'object', shape=COHORT_FIELDS))
#: The rules a pool really stores.  ``quota`` is the most members with one value.
POOL_POLICY_FIELD = Field('policy', 'object', shape=(
    Field('max_age_seconds', 'int', minimum=1, maximum=30 * 86400),
    Field('countries', 'list', max_items=64), Field('cooldown_s', 'int', minimum=0, maximum=86400),
    Field('quota', 'object', shape=tuple(Field(name, 'int', minimum=1) for name in
                                         ('exit_ip', 'country', 'asn', 'protocol')))))
KEY_BODY = (Field('name', 'string', required=True, max_len=128),
            Field('purpose', 'string', max_len=256),
            Field('permissions', 'list', required=True, max_items=32),
            Field('collections', 'list', max_items=256),
            Field('pools', 'list', max_items=256),
            Field('expires_at', 'float', minimum=0),
            Field('rate_limit_requests', 'int', minimum=1, maximum=100000),
            Field('rate_limit_window_seconds', 'int', minimum=1, maximum=86400),
            Field('concurrency', 'int', minimum=1, maximum=1024),
            Field('rotation_grace_seconds', 'int', minimum=0, maximum=86400, default=0))
SUBSCRIPTION_BODY = (Field('name', 'string', required=True, max_len=128),
                     Field('collection_id', 'string', max_len=128),
                     Field('expires_at', 'float', minimum=0),
                     Field('max_age_seconds', 'int', minimum=0, maximum=30 * 86400))
