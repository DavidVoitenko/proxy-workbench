"""What an iPhone can do without an application of ours: configuration profiles and exact steps.

Our own iPhone application would need a paid Apple organization account. A
profile does not: Settings installs encrypted DNS or the built-in IKEv2 client
from a `.mobileconfig`. The keys follow Apple's published schema
(github.com/apple/device-management, `com.apple.dnsSettings.managed` and
`com.apple.vpn.managed`), read on 2026-12-22.

The schema marks the DNS payload as deprecated from iOS and macOS 27.

Two honest limits. Encrypted DNS only helps where names are blocked, not
addresses or TLS names. IKEv2 has no disguise: a network that filters VPN
protocols stops it, and then only an application from `share.CLIENTS` helps.

An own server speaks IKEv2 after `unblock/servers/ikev2_install.py`, and `ikev2_profile.py` makes its profiles.
The script for the other own server (`unblock/servers/server.py`) sets up Mihomo, which has no IKEv2.
"""
from __future__ import annotations

from http.client import HTTPException
import ipaddress
import json
import plistlib
import re
import uuid
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from . import share
from ..nodes.model import UnblockError, host


MIME = 'application/x-apple-aspen-config'
#: DNS works from these versions. IKEv2 profiles are older than any phone still in use.
MIN_SYSTEM = {'ios': '14.0', 'macos': '11.0'}
#: iOS deletes a downloaded profile that nobody installed in this time (support.apple.com/102400).
INSTALL_WITHIN_MINUTES = 8
#: Applications that the App Store of a country did not have on 2026-12-22, by their exact numbers.
#: The other stores asked that day had all of them: AE BY EG IN KZ PK SA TM TR UA US UZ VE VN.
STORE_GAPS = {'ru': frozenset({'happ', 'streisand', 'hiddify', 'amneziavpn'}),
              'cn': frozenset(share.CLIENTS) - {'amneziawg'}}
#: Which one to try first when several take the same keys: free, one tap, plain. The one that costs money comes later.
_FIRST = ('hiddify', 'karing', 'happ', 'streisand', 'sing-box', 'clash-mi', 'shadowrocket', 'amneziawg', 'wireguard',
          'amneziavpn')
_NAMESPACE = uuid.UUID('6f1c5a52-9f1e-4c0b-8a57-2d5b7f6f0c11')

#: Public resolvers with a fixed address, so the phone does not need plain DNS to find them.
RESOLVERS = {
    'cloudflare': dict(name='Cloudflare', url='https://cloudflare-dns.com/dns-query', tls='one.one.one.one',
                       addresses=('1.1.1.1', '1.0.0.1', '2606:4700:4700::1111', '2606:4700:4700::1001')),
    'google': dict(name='Google', url='https://dns.google/dns-query', tls='dns.google',
                   addresses=('8.8.8.8', '8.8.4.4', '2001:4860:4860::8888', '2001:4860:4860::8844')),
    'quad9': dict(name='Quad9', url='https://dns.quad9.net/dns-query', tls='dns.quad9.net',
                  addresses=('9.9.9.9', '149.112.112.112', '2620:fe::fe', '2620:fe::9')),
    'adguard': dict(name='AdGuard', url='https://dns.adguard-dns.com/dns-query', tls='dns.adguard-dns.com',
                    addresses=('94.140.14.14', '94.140.15.15', '2a10:50c0::ad1:ff', '2a10:50c0::ad2:ff')),
}


def _uuid(*parts):
    """The same settings give the same identifiers, so a new download replaces the old profile."""
    return str(uuid.uuid5(_NAMESPACE, '\0'.join(parts))).upper()


def _label(value, code='invalid_name'):
    if type(value) is not str or not value.strip() or len(value) > 128 or not value.isprintable():
        raise UnblockError(code)
    return value.strip()


def _payload(kind, identifier, title, **values):
    return {'PayloadType': kind, 'PayloadVersion': 1, 'PayloadIdentifier': identifier,
            'PayloadUUID': _uuid(kind, identifier), 'PayloadDisplayName': title, **values}


def _document(identifier, title, description, payloads):
    document = {
        'PayloadType': 'Configuration', 'PayloadVersion': 1, 'PayloadIdentifier': identifier,
        'PayloadUUID': _uuid('Configuration', identifier), 'PayloadDisplayName': title,
        'PayloadDescription': description, 'PayloadOrganization': 'Proxy Workbench', 'PayloadContent': payloads,
    }
    try:
        return plistlib.dumps(document)
    except (ValueError, OverflowError):
        raise UnblockError('invalid_profile') from None


def as_file(body, name='profile') -> share.File:
    """For `share_page.SharePage(files=...)`: Safari offers to install a profile served with this type."""
    stem = re.sub(r'[^A-Za-z0-9]+', '-', name).strip('-').lower() or 'profile'
    return share.File(stem + '.mobileconfig', MIME, body)


# --- On-demand rules ---------------------------------------------------------


def _domains(values):
    if type(values) not in (list, tuple):
        raise UnblockError('invalid_domain')
    result = []
    for value in values:
        text = value.strip().removeprefix('*.').strip('.') if type(value) is str else ''
        try:
            result.append(host(text))
        except UnblockError:
            raise UnblockError('invalid_domain') from None
    return result


def _networks(names):
    if type(names) not in (list, tuple) or any(
            type(name) is not str or not 1 <= len(name.encode()) <= 32 for name in names):
        raise UnblockError('invalid_wifi_name')
    return list(names)


def _rule(action, wifi=None, interface=None, **extra):
    rule = {'Action': action}
    if interface:
        rule['InterfaceTypeMatch'] = interface
    if wifi:
        rule['SSIDMatch'] = wifi
    return {**rule, **extra}


def on_demand(*, except_wifi=(), except_domains=(), wifi=True, cellular=True) -> list:
    """When the settings apply. The system takes the first rule that matches.

    `except_wifi` are network names (home, office), `except_domains` are names that
    must keep the network's own resolver, for example a company's internal ones.
    They are for DNS only. In a VPN the same rule matches every network and starts
    the connection for no other name either, so `ikev2_profile` does not offer them.
    """
    if not wifi and not cellular:
        raise UnblockError('invalid_rules')
    names, local = _domains(except_domains), _networks(except_wifi)
    rules = [_rule('Disconnect', wifi=local, interface='WiFi')] if local else []
    rules += [_rule('Disconnect', interface=kind) for kind, on in (('WiFi', wifi), ('Cellular', cellular)) if not on]
    if names:
        rules.append(_rule('EvaluateConnection', ActionParameters=[
            {'DomainAction': 'NeverConnect', 'Domains': names}]))
    rules.append(_rule('Connect'))
    return rules


# --- Encrypted DNS -----------------------------------------------------------


def dns_profile(resolver='cloudflare', *, protocol='https', url=None, server_name=None, addresses=(), domains=(),
                except_wifi=(), except_domains=(), wifi=True, cellular=True, title=None) -> bytes:
    """A profile with DNS over HTTPS or TLS.

    `resolver` is a name from `RESOLVERS`, or None with `url` (HTTPS) or `server_name`
    (TLS) for another one. `domains` limits it to those names and their subdomains.
    """
    if protocol not in ('https', 'tls'):
        raise UnblockError('invalid_protocol')
    if resolver is not None:
        if resolver not in RESOLVERS or url or server_name or addresses:
            raise UnblockError('unknown_resolver')
        known = RESOLVERS[resolver]
        url, server_name, addresses, label = known['url'], known['tls'], known['addresses'], known['name']
    else:
        label = None
    settings = {'DNSProtocol': protocol.upper()}
    try:
        if protocol == 'https':
            parts = urlsplit(url)
            if parts.scheme != 'https' or parts.username or parts.fragment or re.search(r'\s', url):
                raise ValueError
            label = label or host(parts.hostname)
            parts.port                  # raises on a broken port
            settings['ServerURL'] = url
        else:
            settings['ServerName'] = host(server_name)
            label = label or settings['ServerName']
        if addresses:
            settings['ServerAddresses'] = [str(ipaddress.ip_address(item)) for item in addresses]
    except (TypeError, ValueError, AttributeError, UnblockError):
        raise UnblockError('invalid_resolver') from None
    if domains:
        settings['SupplementalMatchDomains'] = _domains(domains)
    identifier = 'org.proxy-workbench.dns.' + re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')
    title = _label(title or f'{label}: encrypted DNS')
    values = {'DNSSettings': settings}
    if except_wifi or except_domains or not wifi or not cellular:
        values['OnDemandRules'] = on_demand(except_wifi=except_wifi, except_domains=except_domains, wifi=wifi,
                                            cellular=cellular)
    return _document(identifier, title,
                     'Encrypts DNS requests on this device. It does not hide the addresses of sites '
                     'and does not replace a VPN. Remove it in Settings at any time.',
                     [_payload('com.apple.dnsSettings.managed', identifier + '.settings', title, **values)])


# --- IKEv2 -------------------------------------------------------------------


def _security():
    # iOS 26 dropped DES, 3DES, SHA-1 and the groups below 14. strongSwan: aes256gcm16-prfsha256-ecp256.
    return {'EncryptionAlgorithm': 'AES-256-GCM', 'IntegrityAlgorithm': 'SHA2-256', 'DiffieHellmanGroup': 19,
            'LifeTimeInMinutes': 1440}


def _authority(data):
    """One certificate, in DER or in PEM with text around."""
    from cryptography import x509

    try:
        data = data.encode() if type(data) is str else data
        certificates = (x509.load_pem_x509_certificates(data) if b'-----BEGIN' in data
                        else [x509.load_der_x509_certificate(data)])
        if len(certificates) != 1:
            raise ValueError
        return certificates[0]
    except (TypeError, ValueError, AttributeError):
        raise UnblockError('invalid_certificate') from None


def _elliptic(identity, password, authority):
    """The keys that tell the phone about an ECDSA identity. Without them it signs as RSA and is refused."""
    from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePrivateKey
    from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates
    from cryptography.x509 import NameOID

    try:
        key, certificate, _ = load_key_and_certificates(identity, None if password is None else password.encode())
    except (TypeError, ValueError, AttributeError):
        if password is None:
            return {}                   # sealed: the phone will ask for the password
        raise UnblockError('invalid_certificate') from None
    if key is None or certificate is None:
        raise UnblockError('invalid_certificate')
    if not isinstance(key, EllipticCurvePrivateKey):
        return {}
    names = (authority.subject if authority else certificate.issuer).get_attributes_for_oid(NameOID.COMMON_NAME)
    if key.key_size not in (256, 384, 521) or not names:
        raise UnblockError('invalid_certificate')
    return {'CertificateType': f'ECDSA{key.key_size}', 'ServerCertificateIssuerCommonName': names[0].value}


def ikev2_profile(server, *, remote_id=None, local_id='', username=None, password=None, shared_secret=None,
                  identity=None, identity_password=None, authority=None, always=False, all_traffic=True,
                  except_wifi=(), title=None) -> bytes:
    """A profile for your own IKEv2 server. Choose exactly one way to sign in.

    * `username` and `password`: EAP. The server proves itself with a certificate.
    * `shared_secret`: one secret for everybody, only for a server of your own.
    * `identity`: a PKCS#12 file. Without `identity_password` the phone asks for it. Then an ECDSA
      key cannot be recognized here, and the phone takes it for RSA.

    `authority` is the CA of a server without a public certificate. `always` starts
    the VPN by itself on any network except those in `except_wifi`. The secrets are
    readable in the file, so hand it over with `share_page`, never by a public link.
    """
    from cryptography.hazmat.primitives.serialization import Encoding

    server = host(server)
    remote_id = _label(remote_id or server, 'invalid_identity')
    authority = None if authority is None else _authority(authority)
    ways = [username is not None or password is not None, shared_secret is not None, identity is not None]
    if ways.count(True) != 1:
        raise UnblockError('choose_one_login')
    identifier = 'org.proxy-workbench.ikev2.' + re.sub(r'[^a-z0-9]+', '-', server.lower()).strip('-')
    title = _label(title or f'VPN {server}')
    ike = {
        'RemoteAddress': server, 'RemoteIdentifier': remote_id, 'LocalIdentifier': local_id,
        'DeadPeerDetectionRate': 'Medium', 'EnablePFS': 1, 'DisableMOBIKE': 0, 'DisableRedirect': 1,
        'EnableCertificateRevocationCheck': 0,
        'IKESecurityAssociationParameters': _security(), 'ChildSecurityAssociationParameters': _security(),
    }
    payloads = []
    if shared_secret is not None:
        if type(shared_secret) is not str or len(shared_secret) < 16:
            raise UnblockError('weak_secret')       # whoever records the handshake can guess a short one
        ike.update(AuthenticationMethod='SharedSecret', SharedSecret=shared_secret)
    elif identity is not None:
        if type(identity) is not bytes or not identity:
            raise UnblockError('invalid_certificate')
        extra = {} if identity_password is None else {'Password': identity_password}
        payloads.append(_payload('com.apple.security.pkcs12', identifier + '.identity', title,
                                 PayloadContent=identity, PayloadCertificateFileName='identity.p12', **extra))
        ike.update(AuthenticationMethod='Certificate', PayloadCertificateUUID=payloads[-1]['PayloadUUID'],
                   **_elliptic(identity, identity_password, authority))
    else:
        if not username or not password or type(username) is not str or type(password) is not str:
            raise UnblockError('invalid_credentials')
        # None with EAP on is EAP-only: the person has a password, the server has a certificate.
        ike.update(AuthenticationMethod='None', ExtendedAuthEnabled=1, AuthName=username, AuthPassword=password)
        ike['LocalIdentifier'] = local_id or username
    if authority is not None:
        payloads.append(_payload('com.apple.security.root', identifier + '.authority', title + ' CA',
                                 PayloadContent=authority.public_bytes(Encoding.DER),
                                 PayloadCertificateFileName='authority.cer'))
    if all_traffic:
        # Printers and televisions at home stay reachable, the rest cannot leave past the tunnel.
        ike.update(IncludeAllNetworks=1, ExcludeLocalNetworks=1)
    if always:
        ike.update(OnDemandEnabled=1, OnDemandRules=on_demand(except_wifi=except_wifi))
    elif except_wifi:
        raise UnblockError('invalid_rules')         # they only mean something when the VPN starts by itself
    payloads.append(_payload('com.apple.vpn.managed', identifier + '.vpn', title, VPNType='IKEv2',
                             UserDefinedName=title, IKEv2=ike))
    note = ' It also installs a certificate authority of that server.' if authority is not None else ''
    return _document(identifier, title, f'Connects this device to the IKEv2 VPN server {server}.' + note, payloads)


# --- What to install and what to press ---------------------------------------

_SETTINGS = {'ios': ('settings', 'general', 'vpn_device_management')}


def _shop(address):
    """Where an application comes from. A file from its publisher needs a permission on Android."""
    shops = {'apps.apple.com': 'app_store', 'play.google.com': 'google_play'}
    return shops.get(urlsplit(address).hostname, 'publisher')


def _step(do, **values):
    return dict(do=do, **values)


def _page_steps(trusted):
    steps = [_step('scan', app=None, inside_app=False)]
    if not trusted:
        # The page has its own certificate, so the browser warns. The computer shows the same fingerprint.
        steps.append(_step('accept_certificate', compare='fingerprint'))
    return [*steps, _step('enter_code', only_when_typed=True)]


def profile_steps(kind='dns', *, trusted=False) -> list:
    """Steps for a `.mobileconfig` on an iPhone or iPad. The interface supplies the words.

    `trusted` says that `share_page` uses the owner's certificate.
    """
    if kind not in ('dns', 'ikev2'):
        raise UnblockError('invalid_kind')
    steps = [
        _step('use_browser', browser='safari'),     # another browser saves the file without installing it
        *_page_steps(trusted), _step('tap_download'), _step('allow_download'),
        _step('open_settings', path=['settings', 'profile_downloaded'], within_minutes=INSTALL_WITHIN_MINUTES),
        _step('install_profile', unsigned=True, passcode=True),
    ]
    if kind == 'dns':
        # With several DNS profiles or DNS applications the person picks one there.
        steps.append(_step('choose_dns', path=[*_SETTINGS['ios'], 'dns']))
    else:
        steps.append(_step('turn_on_vpn', path=['settings', 'vpn']))
    return [*steps, _step('check'), _step('remove', path=list(_SETTINGS['ios']))]


def app_steps(identifier, system='ios', *, export=None, by='page', trusted=False) -> list:
    """Steps for one application: where to get it, how the keys get in, what the system asks.

    `by` is 'qr' when the QR on the computer holds the keys, 'page' for `share_page`,
    'text' when the person sends the text to the phone in their own way.
    """
    item = share.client(identifier)
    address = dict(item.install).get(system)
    if address is None:
        raise UnblockError('unsupported_system')
    if by not in ('qr', 'page', 'text') or (by == 'qr' and not (item.qr and (export is None or export.qr))):
        raise UnblockError('invalid_way')
    steps = [_step('install', app=item.name, url=address, shop=_shop(address))]
    if system == 'android' and steps[0]['shop'] == 'publisher':
        steps.append(_step('allow_unknown_app'))    # Android asks once for the browser that saved the file
    direct = export is not None and export.deeplink and system in (item.direct_systems or item.systems)
    if by == 'qr':
        steps.append(_step('scan', app=item.name, inside_app=True))
    elif by == 'page':
        steps += _page_steps(trusted)
        if direct or (trusted and item.subscribe):
            steps.append(_step('tap_open_in_app', app=item.name))
        elif item.format in ('links', 'amnezia'):
            steps += [_step('tap_copy'), _step('paste_in_app', app=item.name)]
        else:
            steps += [_step('tap_download'), _step('import_file', app=item.name)]
    elif item.format in ('links', 'amnezia'):
        steps += [_step('copy_text'), _step('paste_in_app', app=item.name)]
    else:
        steps += [_step('send_file'), _step('import_file', app=item.name)]
    # iOS asks for the passcode here, Android shows a single question.
    return [*steps, _step('connect', app=item.name), _step('allow_vpn', passcode=system == 'ios'), _step('check')]


def app_number(identifier):
    """The App Store id of a client, or None."""
    found = re.search(r'apps\.apple\.com/.*?id(\d+)', dict(share.client(identifier).install).get('ios', ''))
    return int(found[1]) if found else None


def _get(url):
    with urlopen(Request(url, headers={'User-Agent': 'proxy-workbench'}), timeout=15) as answer:
        return answer.read(4 * 1024 * 1024)


def store_availability(country, fetch=_get) -> dict:
    """{client id: True or False} for the App Store of a country, from Apple's public lookup.

    Applications disappear from single countries, and similar names by other
    publishers take their place. Only the exact number counts, so ask before
    advising. `fetch(url) -> bytes` lets the request go through a working node.
    """
    if type(country) is not str or not re.fullmatch('[A-Za-z]{2}', country):
        raise UnblockError('invalid_country')
    numbers = {item: app_number(item) for item in share.CLIENTS if app_number(item)}
    ids = ','.join(map(str, numbers.values()))
    try:
        data = json.loads(fetch(f'https://itunes.apple.com/lookup?id={ids}&country={country.lower()}'))
        present = {row['trackId'] for row in data['results']}
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        raise UnblockError('store_unavailable') from None
    return {item: number in present for item, number in numbers.items()}


#: Their sources download a list with the network code of Dart or Go, so an address without TLS in the home network works.
_RENEWS = frozenset({'karing', 'clash-mi', 'sing-box', 'hiddify'})


def renews(identifier) -> bool:
    """Whether the application may take the address of `share_home.Feed`. Checked in its source, not guessed."""
    return identifier in _RENEWS


def recommend(nodes, system='ios', *, available=None, country=None) -> list:
    """Applications for these nodes: those that take the most of them first, then those that need the fewest taps:
    one tap, a code for the camera of the application, a file.

    `available` is the answer of `store_availability`, `country` the store of the person for `STORE_GAPS`.
    A client that is not in that store is left out.
    """
    from ..nodes.model import unique

    pool, rows, ready = unique(nodes), [], {}
    missing = STORE_GAPS.get((country or '').lower(), ()) if system == 'ios' and available is None else ()
    for item in share.CLIENTS.values():
        if system not in item.systems or item.id in missing or (
                available is not None and available.get(item.id) is False):
            continue
        try:
            export = share.export(pool, item.id, allow_public=True, ready=ready)
        except UnblockError as exc:
            if exc.code not in ('nothing_supported', 'no_nodes'):
                raise
            continue
        tap = bool(export.deeplink and system in (item.direct_systems or item.systems))
        place = _FIRST.index(item.id) if item.id in _FIRST else len(_FIRST)
        rows.append(((-export.count, not tap, export.qr is None, place), dict(
            id=item.id, name=item.name, count=export.count, skipped=len(export.skipped), one_tap=tap,
            qr=export.qr is not None, url=dict(item.install)[system])))
    return [row for _, row in sorted(rows, key=lambda entry: entry[0])]
