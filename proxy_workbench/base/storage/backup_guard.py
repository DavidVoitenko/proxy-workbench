"""Recognize legacy plaintext credentials before copying a SQLite database.

A proxy URL can be a primary key in several historical tables. Never edit it
in a backup or silently discard its rows. The caller refuses the snapshot and
leaves the source in place for credential migration.
"""
from __future__ import annotations

import base64
import json
import re
from urllib.parse import unquote

from proxy_workbench.proxies.checks.probes import SAFE_HEADERS


# Match values, not field names in schema documentation, access references,
# verifier hashes, labels, or the public prefix of an issued workbench key.
_CREDENTIAL = re.compile(
    r'(?:^pass|password|passwd|pwd|token|secret|apikey|providerkey|webshare(?:dedicated)?key|proxycheapkey|proxysellerkey|decodokey|oxylabskey|listuuid|iproyal(?:resi(?:dential)?)?key|'
    r'privatekey|presharedkey|authorization|cookie|signature|^auth|^credential[s]?)$')
_PROVIDERS = {'webshare', 'websharededicated', 'proxycheap', 'proxyseller', 'decodo', 'oxylabs',
              'iproyal', 'iproyalresi', 'iproyalresidential'}
_REFERENCE = re.compile(r'(?:sec_[0-9a-f]{32}|(?:ref|href|url|auth)-[0-9a-f]{16})\Z')
_IN_TEXT = re.compile(
    r'://[^/@\s"<>]+@'
    r'|(?:^|[\s/=])[^\s:/@=]+:[^\s/@]+@'
    r'|(?:^|[\s/=])[^\s:/@=]+@(?:\[[\da-f:.]+\]|[\w.-]+):\d{1,5}\b'
    r'|(?:^|[\s/=])(?:\[[\da-f:.]+\]|[\w-]+(?:\.[\w-]+)+):\d{1,5}:[^:@\s]+:\S'
    r'|pwg_[A-Za-z0-9_-]{43}'  # vpn_grants: device token, including /sub/<token>
    r'|/v1/proxies/lists/[0-9a-f-]{36}'  # Oxylabs list selector.
    r'|/api/v2/subscription/plan/[0-9]+(?:/|\b)'
    r'|/api/v(?:2/proxy/list|3/proxy/config)/?\?[^\s#"<>]*?\bplan_id=[0-9]+'
    r'|/personal/api/v2/[a-z0-9_-]+(?:/|$)'  # Proxy-Seller places the key in the URL.
    r'|\bpwk_[A-Za-z0-9_-]{12}_[A-Za-z0-9_-]+'
    r'|\bBearer[ \t]+[A-Za-z0-9_+./=-]+'
    r'|\bBasic[ \t]+[A-Za-z0-9+/]{12,}={0,2}'
    r'|^[ \t]*Token[ \t]+\S'
    r'|https?://(?:hooks\.[^/\s"]+/|[^/\s"]+/(?:[^/\s"]+/)*(?:web)?hooks?/)[^\s"<>]+',
    re.IGNORECASE | re.MULTILINE)
_ASSIGNMENT = re.compile(
    r'\b(?:(?:webshare(?:[-_ ]?dedicated)?|decodo|oxylabs|iproyal(?:[-_ ]?resi(?:dential)?)?|proxy[-_]?(?:cheap|seller)|provider)[-_ ]?key|api[-_ ]?(?:key|secret)|'
    r'(?:private|pre[-_ ]?shared)[-_ ]?key|authorization|password|passwd|token|secret|cookie)\s*[:=]\s*(\S+)',
    re.IGNORECASE)
# A nested URL can introduce another query without an intervening ampersand.
_QUERY = re.compile(r'[?&;#]([^?&;#=\s]+)=([^?&;#\s"<>]+|(?=\?))')
_HINT = re.compile(r'pass|pwd|token|secret|key|auth|cookie|signature|hook|pw[kg]_|basic\s|bearer\s|'
                   r'@|[?&#;%]|:\d{1,5}:|/personal/api/v2/|/v1/proxies/lists/|/api/v2/subscription/plan/', re.IGNORECASE)


_SHORT_BASIC_RE = re.compile(r'\bBasic\s+([A-Za-z0-9+/]{2,11}={0,2})(?![A-Za-z0-9+/=])', re.I)


def _embedded_auth(text: str) -> bool:
    if re.search(r'\bBearer\s+\S', text, re.I):
        return True
    for match in _SHORT_BASIC_RE.finditer(text):
        try:
            if b':' in base64.b64decode(match[1] + '=' * (-len(match[1]) % 4), validate=True):
                return True
        except ValueError:
            continue
    return False


def _key(name):
    return re.sub(r'[\s_.-]', '', name.lower())


def _plaintext(value):
    return (value.strip().lower() not in ('', '<redacted>', '[redacted]', '…', '...')
            and bool(value.strip('*'))
            and not re.fullmatch(r'(?:vault|keyring)://[^\s?#@]+', value)
            and not _REFERENCE.fullmatch(value))


def _layers(value):
    # Bound work for repeatedly wrapped redirect parameters. Refuse an
    # ambiguous value instead of trusting a partially decoded string.
    for _ in range(5):
        yield value
        if '%' not in value:
            return
        decoded = unquote(value)
        if decoded == value:
            return
        value = decoded
    yield None


def _private_device_list(text):
    # vpn_devices.render_base64 encodes one complete URI list. Limit decoding
    # to the Base64 prefixes for "htt" and "soc", leaving ordinary hashes alone.
    text = text.strip()
    if not text.startswith(('aHR0', 'c29j')):
        return False
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError:
        return False
    return bool(re.search(rb'^(?:https?|socks5h?)://[^/@\s]+@', raw, re.MULTILINE))


def unique_members(pairs):
    # A SQLite copy preserves duplicate members even if the last one is safe.
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def contains_credential(value, *, field='', webhook=False, extra_check=None):
    """Inspect stored values and nested exports. Transfer adds stricter text checks."""
    webhook = webhook or 'webhook' in field
    headers = field.endswith(('headers', 'headersjson', 'headerrefs', 'headerrefsjson'))
    if isinstance(value, dict):
        # Webshare is the default for a provider preview without a source.
        provider = (field in _PROVIDERS or field == 'provider'
                    or value.get('storage') in ('session', 'system', 'file')
                    or any(isinstance(value.get(key), str) and _key(value[key]) in _PROVIDERS
                           for key in ('source', 'provider')))
        dedicated = field == 'websharededicated' or any(
            isinstance(value.get(key), str) and _key(value[key]) == 'websharededicated'
            for key in ('source', 'provider'))
        for key, item in value.items():
            # URLs can be dictionary keys as well as values.
            if extra_check or key.lower().startswith(('pwk_', 'pwg_')) or not key.isidentifier():
                if contains_credential(key, extra_check=extra_check):
                    return True
            name = _key(key)
            if '%' in key:
                for decoded in _layers(key):
                    if decoded is None:
                        return True
                    name = _key(decoded)
            if ((provider and name == 'key') or (dedicated and name == 'planid')
                    or (field in ('auth', 'credentials') and name in ('key', 'value'))):
                name = 'providerkey'
            if headers:
                # The source desk stores references, even for public headers.
                public = key.lower() in SAFE_HEADERS and 'headerrefs' not in field
                if (not isinstance(item, str) or '\r' in item or '\n' in item
                        or (not public and _plaintext(item))):
                    return True
            if contains_credential(item, field=name, webhook=webhook, extra_check=extra_check):
                return True
        return False
    if isinstance(value, list):
        return any(contains_credential(item, field=field, webhook=webhook, extra_check=extra_check)
                   for item in value)
    if isinstance(value, bytes):
        value = value.decode('utf-8-sig', 'replace')
    if not isinstance(value, str):
        return type(value) in (int, float) and bool(_CREDENTIAL.search(field))
    for text in _layers(value):
        if text is None or (extra_check and extra_check(text)):
            return True
        if (_CREDENTIAL.search(field) or (webhook and '://' in text)) and _plaintext(text):
            return True
        if text.lstrip().startswith(('{', '[', '"')):
            try:
                parsed = json.loads(text, object_pairs_hook=unique_members)
            except json.JSONDecodeError:
                pass  # A free-text field may start with a bracket or quote.
            except ValueError:
                return True
            else:
                return contains_credential(parsed, field=field, webhook=webhook, extra_check=extra_check)
        if headers and _plaintext(text):
            return True
        if _private_device_list(text):
            return True
        if not _HINT.search(text):
            continue
        if _IN_TEXT.search(text) or any(_plaintext(m[1]) for m in _ASSIGNMENT.finditer(text)):
            return True
        for match in _QUERY.finditer(text):
            name, item = match.groups()
            name = _key(unquote(name))
            if name in ('key', 'auth', 'sig', 'session') or _CREDENTIAL.search(name):
                if not item or _plaintext(unquote(item)):
                    return True
            # A quoted JSON parameter must be parsed before another decode
            # of the surrounding URL exposes delimiters inside the document.
            if '%' in item:
                nested = unquote(item).lstrip()
                if nested.startswith(('{', '[', '"')) and contains_credential(nested, extra_check=extra_check):
                    return True
    return False


def path_contains_credential(path):
    """The same for a local path. `D:\\@Programs` is a drive and a folder there, and no login with a password."""
    return contains_credential(str(path).replace('\\', '/'))


# The two common forms written by db.endpoint_id and the address normalizer.
# Match whole values only. Any userinfo, escapes, suffix or nested payload
# must go through the full inspection, even in a column named "id".
_ENDPOINT_ID = re.compile(r'[0-9a-f]{16}')
_IPV4_ADDRESS = re.compile(r'(?:https?|socks[45]h?)://(?:[0-9]{1,3}\.){3}[0-9]{1,3}:[0-9]+')

# Exact audit records written by the import API. "refuse" describes the
# credential policy. Never exempt a user-provided field with the same name.
_IMPORT_POLICY = (
    '{"allow_private_endpoints":true,"credentials":"refuse"}',
    '{"allow_private_endpoints":false,"credentials":"refuse"}',
)


def database_contains_credentials(conn):
    """Stream rows, including WITHOUT ROWID tables and pre-versioning schemas."""
    for (table,) in conn.execute(
            "SELECT name FROM main.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        identifier = '"' + table.replace('"', '""') + '"'
        cursor = conn.execute(f'SELECT * FROM main.{identifier}')
        fields = [_key(column[0]) for column in cursor.description]
        audit_op = fields.index('operation') if table == 'audit_log' and 'operation' in fields else None
        if _key(table) in _PROVIDERS | {'provider', 'provideraccount', 'providercleanup'}:
            # Even a column named ref must actually hold a reference.
            fields = ['providerkey' if field in ('key', 'ref') else field for field in fields]
        # Most endpoint columns are NULL until they have been measured.
        # Avoid parsing empty cells. Check runtime types, never declared
        # affinities: SQLite can store text even in an INTEGER column.
        numeric_secrets = {name for name in fields if _CREDENTIAL.search(name)}
        for row in cursor:
            for field, value in zip(fields, row):
                if value is None:
                    continue
                if type(value) is int or type(value) is float:
                    if field in numeric_secrets:
                        return True
                elif type(value) is str and field in ('id', 'endpointid') and _ENDPOINT_ID.fullmatch(value):
                    continue
                elif type(value) is str and field in ('canonical', 'proxy') and _IPV4_ADDRESS.fullmatch(value):
                    continue
                elif (audit_op is not None and field == 'scopejson' and row[audit_op] == 'import.policy'
                      and value in _IMPORT_POLICY):
                    continue
                elif contains_credential(value, field=field):
                    return True
    return False
