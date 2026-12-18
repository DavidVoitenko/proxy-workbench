"""Anonymity policy and evidence from a validated echo judge."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

from .probe_contract import (
    E_VALIDATION_SCHEMA, E_VALIDATION_FIELD, E_VALIDATION_ANONYMITY_REQUIRED, JUDGE_INVALID,
    JUDGE_CHALLENGE, JUDGE_UNVERIFIED, ProbeError,
)
from .probe_targets import LIMITS, _number, _reject_unknown, _MEDIA_TYPE_RE, _validate_url


# --------------------------------------------------------------------------
# anonymity
# --------------------------------------------------------------------------

ANONYMITY_LEVELS = ('transparent', 'anonymous', 'elite', 'unknown')
MIN_LEVELS = ('any', 'transparent', 'anonymous', 'elite')
LEVEL_RANK = {'unknown': -1, 'transparent': 0, 'anonymous': 1, 'elite': 2}

# Headers a proxy adds and an echo judge returns back.  CGI-style names
# (``HTTP_X_FORWARDED_FOR``) match through the optional "http-" prefix.
PROXY_REVEALING_HEADERS = (
    'via', 'x-forwarded-for', 'x-forwarded', 'forwarded-for', 'forwarded', 'x-real-ip',
    'client-ip', 'x-client-ip', 'x-originating-ip', 'x-proxy-id', 'proxy-connection',
    'x-bluecoat-via',
)
_HEADER_PATTERNS = tuple(
    (name, re.compile(r'(?<![a-z0-9-])(?:http-)?' + re.escape(name) + r'["\']?\s*[:=]'))
    for name in PROXY_REVEALING_HEADERS
)
_IPV4 = re.compile(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')
_IPV6 = re.compile(r'(?<![0-9a-f:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![0-9a-f:])', re.I)
_EXIT_IP = re.compile(
    r'(?:remote[-_ ]addr|client[-_ ]ip|origin|visitor|visitor_ip|"ip"|"addr")["\']?\s*(?:=>|[:=])\s*'
    r'["\']?([0-9a-f:.]{3,45})', re.I)
_CHALLENGE_MARKERS = (
    'captcha', 'recaptcha', 'hcaptcha', 'cf-browser-verification', '__cf_chl', 'px-captcha',
    'checking your browser', 'just a moment', 'attention required', 'enable javascript and cookies',
    'verify you are a human', 'unusual traffic from your computer', 'ddos protection by',
    'ray id', 'cf-error-details',
)


@dataclass(frozen=True)
class JudgeSpec:
    """A validated echo judge the user configured themselves."""

    url: str
    max_bytes: int = 65_536
    content_type: str | None = None
    require_echo_address: bool = True

    def to_public(self) -> dict:
        return {'url': self.url, 'max_bytes': self.max_bytes, 'content_type': self.content_type,
                'require_echo_address': self.require_echo_address}


def validate_judge_spec(data) -> JudgeSpec | None:
    if not data:
        return None
    if not isinstance(data, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Judge анонимности: ожидается объект.')
    _reject_unknown(data, ('url', 'max_bytes', 'content_type', 'require_echo_address'),
                    'Judge анонимности')
    url = str(data.get('url') or '').strip()
    if not url:
        return None
    url = _validate_url(url, 'anonymity.judge_url')
    max_bytes = _number(data.get('max_bytes'), 'anonymity.max_bytes', LIMITS['judge_max_bytes'],
                        integer=True, default=65_536)
    content_type = data.get('content_type')
    if content_type is not None:
        if not isinstance(content_type, str) or not _MEDIA_TYPE_RE.fullmatch(content_type.strip()):
            raise ProbeError(E_VALIDATION_FIELD, 'anonymity.content_type: ожидается media-type.')
        content_type = content_type.strip()
    require = data.get('require_echo_address', True)
    if type(require) is not bool:
        raise ProbeError(E_VALIDATION_FIELD, 'anonymity.require_echo_address должен быть логическим.')
    return JudgeSpec(url=url, max_bytes=max_bytes, content_type=content_type, require_echo_address=require)


def validate_min_level(value) -> str:
    if value in (None, ''):
        return 'any'
    if not isinstance(value, str) or value not in MIN_LEVELS:
        raise ProbeError(E_VALIDATION_FIELD, 'Уровень анонимности: any, transparent, anonymous или elite.')
    return value


def require_anonymity(minimum: str, judge: JudgeSpec | None) -> JudgeSpec | None:
    """Return the judge a required level needs, or raise.

    A required anonymity level is never silently downgraded to ``any``: the user
    either configures a judge or gets an error that says what to do.
    """
    minimum = validate_min_level(minimum)
    if minimum == 'any':
        return None
    if judge is None:
        raise ProbeError(E_VALIDATION_ANONYMITY_REQUIRED,
                         f'Требование анонимности {minimum} без judge-пробы выполнить нельзя: укажите '
                         'anonymity.url (эхо-адрес, например собственный http-эндпоинт) или снизьте '
                         'min_anonymity до any. Молча проверять без judge нельзя — уровень был бы выдуман.')
    return judge


def extract_addresses(text) -> tuple[str, ...]:
    """Every IP literal in a judge body, private ones included.

    A self-hosted judge may echo a loopback or LAN address, so the usual
    "only global addresses" filter would throw away the very answer the user
    configured.  Whether an address is ours is decided by the bootstrap set.
    """
    if isinstance(text, (bytes, bytearray)):
        text = text.decode('utf-8', errors='replace')
    found = []
    for match in _IPV4.findall(text) + _IPV6.findall(text):
        try:
            address = ipaddress.ip_address(match.strip('.:'))
        except ValueError:
            continue
        value = address.compressed
        if value not in found:
            found.append(value)
    return tuple(found)


def looks_like_challenge(text) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _CHALLENGE_MARKERS)


def reveal_signals(text) -> tuple[str, ...]:
    normalized = text.lower().replace('_', '-')
    return tuple(name for name, pattern in _HEADER_PATTERNS if pattern.search(normalized))


def labelled_exit_address(text) -> str | None:
    for match in _EXIT_IP.findall(text):
        try:
            address = ipaddress.ip_address(match.strip('.:'))
        except ValueError:
            continue
        return address.compressed
    return None


@dataclass(frozen=True)
class AnonymityOutcome:
    """A judge verdict.  ``elite`` is only reachable through a validated echo."""

    level: str
    signals: tuple[str, ...] = ()
    code: str | None = None
    exit_ip: str | None = None
    confirmed: bool = False
    ms: float | None = None

    def to_public(self) -> dict:
        return {'level': self.level, 'signals': list(self.signals), 'code': self.code,
                'exit_ip': self.exit_ip, 'confirmed': self.confirmed, 'ms': self.ms}


def classify_echo(body, own_ips, *, judge_verified=True, spec: JudgeSpec | None = None) -> AnonymityOutcome:
    """Classify one judge echo without ever promoting an unverified answer.

    ``own_ips`` is the bootstrap set from a direct judge request, already
    stripped of the judge's own server addresses.  ``judge_verified`` says that
    this direct request really did show one of our addresses — without it the
    "no leak" branch proves nothing, so the level stays ``unknown``.
    """
    if isinstance(body, (bytes, bytearray)):
        raw = bytes(body)
        text = raw.decode('utf-8', errors='replace')
    else:
        raw = b''
        text = str(body or '')
    if len(raw) > (spec.max_bytes if spec else 65_536) * 4:
        return AnonymityOutcome(level='unknown', code=JUDGE_INVALID, signals=('body_too_large',))
    if not text.strip():
        return AnonymityOutcome(level='unknown', code=JUDGE_INVALID, signals=('empty_body',))
    if looks_like_challenge(text):
        return AnonymityOutcome(level='unknown', code=JUDGE_CHALLENGE, signals=('challenge_page',))
    addresses = extract_addresses(text)
    exit_address = labelled_exit_address(text) or (addresses[0] if addresses else None)
    own = {str(item) for item in (own_ips or ())}
    leaked = [item for item in addresses if item in own]
    if leaked:
        return AnonymityOutcome(level='transparent', signals=('real_ip',), exit_ip=exit_address, confirmed=True)
    signals = reveal_signals(text)
    if signals:
        return AnonymityOutcome(level='anonymous', signals=signals, exit_ip=exit_address, confirmed=True)
    if not own:
        return AnonymityOutcome(level='unknown', code=JUDGE_UNVERIFIED, signals=('no_baseline',),
                                exit_ip=exit_address)
    if not judge_verified:
        return AnonymityOutcome(level='unknown', code=JUDGE_UNVERIFIED, signals=('judge_unverified',),
                                exit_ip=exit_address)
    # An echo that names no address proves nothing, whatever else it contains.
    # Only an explicit ``require_echo_address: false`` relaxes this, and a
    # self-hosted judge that answers without an address is the usual reason.
    require_address = True if spec is None else bool(spec.require_echo_address)
    if require_address and not exit_address:
        return AnonymityOutcome(level='unknown', code=JUDGE_INVALID, signals=('no_echo_address',))
    return AnonymityOutcome(level='elite', signals=(), exit_ip=exit_address, confirmed=True)


def anonymity_allows(value, minimum) -> bool:
    """Whether a verdict (or a row with one) meets the required level."""
    if minimum in (None, 'any'):
        return True
    if isinstance(value, AnonymityOutcome):
        level = value.level
    elif isinstance(value, dict):
        level = (value.get('anonymity') or value).get('level', 'unknown')
    else:
        level = 'unknown'
    return LEVEL_RANK.get(level, -1) >= LEVEL_RANK.get(minimum, 1)
