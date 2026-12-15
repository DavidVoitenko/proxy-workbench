"""One-line personal TXT exports. Only field names and separators are portable."""
import re
import unicodedata
from urllib.parse import quote

from .personal import PersonalError


_FIELDS = {'{scheme}', '{host}', '{port}', '{username}', '{password}', '{country}', '{note}'}
_CREDENTIALS = {'{username}', '{password}'}
_ENCODED = _CREDENTIALS | {'{country}', '{note}'}


def _encode(value):
    if not isinstance(value, str) or any(unicodedata.category(char) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'}
                                         for char in value):
        raise PersonalError('invalid_record')
    # Also escape a leading minus (the only formula prefix left by quote).
    encoded = quote(value, safe='')
    return '%2D' + encoded[1:] if encoded.startswith('-') else encoded


class ExportTemplate:
    """Parse once per batch. No free text, format specs or attribute lookup."""

    def __init__(self, source):
        if not isinstance(source, str) or len(source) > 128:
            raise PersonalError('invalid_template')
        self.parts = re.split(r'([ :/@,;|]+)', source)
        fields = self.parts[::2]
        names = set(fields)
        if not names <= _FIELDS or len(names) != len(fields):
            raise PersonalError('invalid_template')
        self.needs_credentials = bool(names & _CREDENTIALS)

    def render(self, endpoint, item, resolved=None):
        # A scoped IPv6 zone can contain arbitrary text even after normalization.
        if '{host}' in self.parts and '%' in endpoint.host:
            raise PersonalError('invalid_record')
        values = {
            '{scheme}': endpoint.scheme,
            '{host}': f'[{endpoint.host}]' if endpoint.ip_version == 6 else endpoint.host,
            '{port}': str(endpoint.port),
            '{country}': item.get('country') or '',
            '{note}': item.get('note') or '',
            '{username}': resolved.username if resolved else '',
            '{password}': resolved.password if resolved else '',
        }
        # The endpoint has already passed the shared canonicalizer. Keep the
        # brackets and colons in IPv6 hosts so URL templates remain usable.
        return ''.join(_encode(values[part]) if part in _ENCODED else values.get(part, part)
                       for part in self.parts)
