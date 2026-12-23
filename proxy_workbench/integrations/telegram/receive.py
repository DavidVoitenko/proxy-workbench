"""Read Workbench's private Telegram pages as data. Never load HTML or run its script."""
from dataclasses import dataclass
import hashlib
import json
import re
from secrets import token_hex
import time

from proxy_workbench.proxies.own import desk as personal
from . import profile


# Permit only the exporter's measurement captions. They are discarded, even
# when recent. No text from the page is interpreted as a check or a policy.
_UTC = r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} UTC'
_MS = r'[0-9]{1,24}(?:\.[0-9]{1,24})?(?:e[+-][0-9]{1,3})? ms'
_SOCKS = re.compile(rf'<p>Recorded latency (?:{_MS}|unavailable)<br>\nChecked {_UTC}<br>\nMeasurement expires {_UTC}</p>')
_MT = rf'<p>Initial MTProto reply · {_MS} · {_UTC}</p>'
_DOUBLE = (rf'<p>Source row (?:[1-9]|[12][0-9]|3[0-2]) · Worst latency {_MS}<br>'
           rf'Initial MTProto reply · {_MS} · {_UTC}<br>Recheck · {_MS} · {_UTC}</p>')
_EXPIRES = rf'<p>Measurement expires {_UTC}</p>'
#: The line of the project: plain words without markup. Older pages and computers with the line off have none.
_SIGN = re.compile(r'<footer><small><span lang="en">[^<>]{1,200}</span><br>[^<>]{1,100}</small></footer>\n(?=</main>)')


def _parse(text):
    # Exported QR codes are generated from the anchor in the same section.
    # Rebuild the complete page using trusted local templates and encoder.
    # This also verifies the visible authority, order, IDs, script and CSP.
    sections = text.split('<section>\n', profile.MAX_BATCH + 1)[1:]
    if not 1 <= len(sections) <= profile.MAX_BATCH:
        raise ValueError
    socks, mt, rows = [], [], []
    seen = set()
    authenticated = False
    mt_pattern = None
    for section in sections:
        details = section.partition('\n')[2].partition('\n<div id="qr')[0]
        href = section.partition(' href="')[2].partition('"')[0]
        if len(href) > 240:
            raise ValueError
        link = href.replace('&amp;', '&')
        if link.startswith('tg://socks?'):
            item = profile._socks_link(link)
            if (not _SOCKS.fullmatch(details) or profile._endpoint(item.endpoint.canonical) != item.endpoint
                    or socks and authenticated != (item.username is not None)):
                raise ValueError
            authenticated = item.username is not None
            credentials = (item.username, item.password) if authenticated else None
            canonical = profile._socks_uri(item.endpoint, credentials)
            socks.append((item.endpoint.authority, canonical, details))
        else:
            item, = profile._mtproto_rows(link.encode('ascii'), (), links=True).values()
            if mt_pattern is None:
                mt_pattern = _DOUBLE if details.startswith('<p>Source row ') else _MT if details else ''
                if socks:
                    if not mt_pattern:
                        raise ValueError
                    mt_pattern += _EXPIRES
            if not re.fullmatch(mt_pattern, details):
                raise ValueError
            mt.append((item.authority, item.link, details))
        if item.endpoint in seen:
            raise ValueError
        seen.add(item.endpoint)
        rows.append(item)
    sign = _SIGN.search(text)
    if profile._render(socks, mt, authenticated, sign=sign[0] if sign else '') != text.encode('utf-8'):
        raise ValueError
    return rows


@dataclass(frozen=True)
class _Receipt:
    deadline: float
    digest: bytes
    indices: dict
    file_unlocked: bool


def desktop(desk, action, body):
    """Under the desk lock. Keep only the file digest and single-use random handles."""
    preview = desk._telegram_preview
    desk._telegram_preview = None
    reading = action == 'telegram-read'
    expected = {'page'} if reading else {'page', 'select', 'storage', 'confirm', 'confirm_credentials'}
    if body.keys() != expected:
        raise personal.PersonalError('invalid_request')
    text = body['page']
    if type(text) is not str or not 1 <= len(text) <= 65536:
        raise personal.PersonalError('telegram_page')
    try:
        raw = text.encode('utf-8')
        if len(raw) > 65536:
            raise ValueError
        digest = hashlib.sha256(raw).digest()
        rows = _parse(text)
    except (ValueError, personal.PersonalError):
        raise personal.PersonalError('telegram_page') from None
    if reading:
        indices = {token_hex(16): i for i in range(len(rows))}
        unlocked = desk._file is not None
        desk._telegram_preview = _Receipt(time.monotonic() + personal.PREVIEW_SECONDS, digest, indices, unlocked)
        return dict(seconds=personal.PREVIEW_SECONDS, file_unlocked=unlocked, rows=[
            dict(token=token, protocol=item.endpoint.scheme, address=item.endpoint.authority,
                 authenticated=isinstance(item, personal.Entry) and item.username is not None)
            for token, item in zip(indices, rows)])

    if body['confirm'] is not True or body['confirm_credentials'] is not True:
        raise personal.PersonalError('confirmation_required')
    selected = body['select']
    if (not isinstance(preview, _Receipt) or time.monotonic() >= preview.deadline or preview.digest != digest
            or type(selected) is not list or not 1 <= len(selected) <= len(rows)
            or any(type(token) is not str or token not in preview.indices for token in selected)
            or len(set(selected)) != len(selected)):
        raise personal.PersonalError('telegram_page_changed')
    chosen = [rows[preview.indices[token]] for token in selected]
    socks = [item for item in chosen if isinstance(item, personal.Entry)]
    mt = [dict(server=item.endpoint.host, port=item.endpoint.port, secret=item.secret.hex())
          for item in chosen if isinstance(item, profile._MTProto)]
    storage = body['storage']
    if (socks and storage not in ('session', 'file') or not socks and storage is not None
            or storage == 'file' and not preview.file_unlocked):
        raise personal.PersonalError('invalid_request')
    result = dict(added=0, skipped=0, mtproto=len(mt))
    if socks:
        outcome = desk._add_entries(desk._store(storage), socks, personal._meta({}))
        if storage == 'file':
            desk._save_file()
        result.update(outcome)
    if mt:
        result['content'] = json.dumps(mt, indent=2) + '\n'
    return result
