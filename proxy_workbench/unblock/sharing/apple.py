"""Apple profiles stay in memory and leave only through the home HTTPS listener."""
from __future__ import annotations

import hmac
import ipaddress
import plistlib
import re
import secrets
from urllib.parse import urlsplit
from xml.parsers.expat import ExpatError

from ..nodes.model import UnblockError
from . import ios_profile, share_page


MAX_PROFILE = 256 * 1024
MINUTES = 5


def check_wifi(ssid, password):
    for text, low, high, code in ((ssid, 1, 32, 'invalid_wifi_name'), (password, 8, 63, 'invalid_password')):
        if (type(text) is not str or len(text) > high or not text.isprintable()
                or not low <= len(text.encode()) <= high):
            raise UnblockError(code)


def wifi_profile(ssid, password, pac_url, *, direct=False):
    """Apple device-management, mdm/profiles/com.apple.wifi.managed.yaml (2026-12-26)."""
    check_wifi(ssid, password)
    if type(direct) is not bool or type(pac_url) is not str or len(pac_url) > 160:
        raise UnblockError('invalid_request')
    try:
        parts = urlsplit(pac_url)
        host = str(ipaddress.IPv4Address(parts.hostname))
        if (not (share_page._is_home(host) or ipaddress.ip_address(host).is_loopback)
                or not parts.port or pac_url != f'http://{host}:{parts.port}{parts.path}'
                or not re.fullmatch(r'/[a-zA-Z0-9_-]{24,64}\.pac', parts.path)):
            raise ValueError
    except (ValueError, TypeError):
        raise UnblockError('invalid_url') from None
    identifier = 'org.proxy-workbench.wifi.' + ios_profile._uuid(ssid).lower()
    title = f'Proxy Workbench Wi-Fi ({ssid})'
    payload = ios_profile._payload('com.apple.wifi.managed', identifier + '.network', title,
                                   SSID_STR=ssid, EncryptionType='WPA2', Password=password,
                                   ProxyType='Auto', ProxyPACURL=pac_url, ProxyPACFallbackAllowed=direct)
    return ios_profile._document(identifier, title, 'Wi-Fi · ' + ('Proxy / DIRECT' if direct else 'Proxy'), [payload])


def ikev2_file(text):
    """Accept the XML export of unblock ikev2, without opening any path from a request."""
    if type(text) is not str or not 0 < len(text) <= MAX_PROFILE or '<!ENTITY' in text:
        raise UnblockError('invalid_profile')
    try:
        raw = text.encode('utf-8')
        if len(raw) > MAX_PROFILE or b'\0' in raw:
            raise ValueError
        document = plistlib.loads(raw, fmt=plistlib.FMT_XML)
        payloads = document['PayloadContent']
        if (document['PayloadType'] != 'Configuration' or type(payloads) is not list
                or not 1 <= len(payloads) <= 3 or document.get('PayloadRemovalDisallowed')):
            raise ValueError
        vpn, = (item for item in payloads if item['PayloadType'] == 'com.apple.vpn.managed')
        if (vpn['VPNType'] != 'IKEv2' or not isinstance(vpn['IKEv2']['RemoteAddress'], str)
                or not vpn['IKEv2']['RemoteAddress'].strip()
                or any(item['PayloadType'] not in ('com.apple.vpn.managed', 'com.apple.security.root',
                                                   'com.apple.security.pkcs12') for item in payloads)):
            raise ValueError
        # Send only the tree we inspected. Duplicate keys must not change meaning in Apple's parser.
        raw = plistlib.dumps(document)
        if len(raw) > MAX_PROFILE:
            raise ValueError
    except (ValueError, TypeError, LookupError, AttributeError, OverflowError, RecursionError,
            ExpatError, plistlib.InvalidFileException):
        raise UnblockError('invalid_profile') from None
    return ios_profile.as_file(raw, 'ikev2')


class ProfilePage(share_page.SharePage):
    """One exact GET consumes the file even if the transfer breaks. HEAD never grants access."""

    def __init__(self, file, *, prepare=None, **place):
        super().__init__(files=[file], minutes=MINUTES, **place)
        self._prepare = prepare
        self.complete = None
        self._name = file.name
        self.delivery = secrets.token_hex(12)

    @property
    def url(self):
        return f'{self.address}/f/{self._token}/0/{self._name}'

    def _open(self, code, retry, peer):
        raise UnblockError('denied')   # No second way to obtain this URL through the regular page.

    def _end(self, state):
        try:
            super()._end(state)
        finally:
            self._prepare = None

    def _fetch(self, path, peer, count):
        with self._lock:
            if (self._state != 'waiting' or self._clock() >= self._deadline or not self._allows(peer)
                    or not hmac.compare_digest(path.encode(), self.url[len(self.address):].encode())):
                return None, None
            if not count:
                return self._files[0], None
            self._state, self._peer, self._active = 'opened', peer, 1
            file, prepare = self._files.pop(), self._prepare
            self._prepare = None
        try:
            return (prepare(peer, file) if prepare else file), None
        except Exception:
            self._sent(path, False)
            return None, None

    def _sent(self, path, whole):
        complete, self.complete = self.complete, None
        if complete:
            try:
                complete(whole)
            except Exception:
                whole = False
        with self._lock:
            self._active, self._received, self._deadline = 0, whole, self._clock()
            if whole and self._state == 'closed':
                self._state = 'delivered'  # The response left while Cancel was draining the listener.
