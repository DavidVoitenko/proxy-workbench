"""In-memory record of host names the program itself contacted since start.

Installed once per process via :func:`install` (or :func:`session` / :func:`child`).
Never writes to disk in the main process, never records paths, queries, user info,
loopback/private addresses, or bare IP literals. Kept in memory up to ``MAX_HOSTS``
distinct names; anything beyond that is counted as one number.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

MAX_HOSTS = 400
_OVERFLOW_HASH_CAP = 10_000
SEARCH_FILE = 'asked-search.json'
FLUSH_INTERVAL = 5.0
_MAX_SEARCH_BYTES = 256 * 1024
_URLLIB_WINDOW_S = 2.0

REASON_ORDER = (
    'lists', 'updates', 'check', 'address', 'names', 'countries',
    'calls', 'tor', 'warp', 'cloud', 'chosen', 'unknown',
)

SUFFIX_REASONS = {
    'asn.cymru.com': 'check',
    'bash.ws': 'address',
    'bl.blocklist.de': 'check',
    'bl.spamcop.net': 'check',
    'dnsbl.dronebl.org': 'check',
    'dnsel.torproject.org': 'check',
    'github.io': 'check',
    'origin.asn.cymru.com': 'check',
    'origin6.asn.cymru.com': 'check',
    'zen.spamhaus.org': 'check',
}

_LOCAL_TLDS = frozenset({'localhost', 'local', 'localdomain', 'lan', 'internal'})
_PROXY_POOL_NAMES = frozenset({'HTTPProxy', 'SOCKSProxy', 'AsyncHTTPProxy', 'AsyncSOCKSProxy'})

#: Known host names the program itself can contact, mapped to a plain reason key.
REASONS = {
    # lists: public server/proxy/filter lists and their mirrors
    'adguardteam.github.io': 'lists',
    'cdn.jsdelivr.net': 'lists',
    'cdn.statically.io': 'lists',
    'fastly.jsdelivr.net': 'lists',
    'gcore.jsdelivr.net': 'lists',
    'openproxylist.xyz': 'lists',
    'proxio.io': 'lists',
    'proxmint.com': 'lists',
    'proxysniper.com': 'lists',
    'raw.githack.com': 'lists',
    'raw.githubusercontent.com': 'lists',
    'testingcf.jsdelivr.net': 'lists',
    'www.proxylistplus.com': 'lists',
    'www.vpngate.net': 'lists',

    # updates: releases, binaries, and project website
    'api.github.com': 'updates',
    'downloads.sourceforge.net': 'updates',
    'github.com': 'updates',
    'objects.githubusercontent.com': 'updates',
    'proxyworkbench.com': 'updates',
    'release-assets.githubusercontent.com': 'updates',
    's3.amazonaws.com': 'updates',
    'storage.googleapis.com': 'updates',

    # check: connectivity, speed, reachability, DNSBL, relay meeting, and health checks
    'api.anthropic.com': 'check',
    'api.mistral.ai': 'check',
    'api.openai.com': 'check',
    'api.telegram.org': 'check',
    'aparat.com': 'check',
    'archive.org': 'check',
    'asn.cymru.com': 'check',
    'ayabank.com': 'check',
    'azenv.net': 'check',
    'bale.ai': 'check',
    'bl.blocklist.de': 'check',
    'bl.spamcop.net': 'check',
    'cachefly.cachefly.net': 'check',
    'capcut.com': 'check',
    'chat.deepseek.com': 'check',
    'chat.mistral.ai': 'check',
    'chatgpt.com': 'check',
    'claude.ai': 'check',
    'connectivitycheck.gstatic.com': 'check',
    'copilot.microsoft.com': 'check',
    'digikala.com': 'check',
    'discord.com': 'check',
    'disneyplus.com': 'check',
    'dnsbl.dronebl.org': 'check',
    'dnsel.torproject.org': 'check',
    'duckduckgo.com': 'check',
    'example.com': 'check',
    'g.whatsapp.net': 'check',
    'gemini.google.com': 'check',
    'github.io': 'check',
    'gosuslugi.ru': 'check',
    'grok.com': 'check',
    'habr.com': 'check',
    'httpbin.org': 'check',
    'kbzbank.com': 'check',
    'letsencrypt.org': 'check',
    'm.youtube.com': 'check',
    'max.ru': 'check',
    'netflix.com': 'check',
    'origin.asn.cymru.com': 'check',
    'origin6.asn.cymru.com': 'check',
    'overpass-api.de': 'check',
    'ozon.ru': 'check',
    'primevideo.com': 'check',
    'proxycheck.io': 'check',
    'proxyjudge.us': 'check',
    'realm.hy2.io': 'check',
    'rutube.ru': 'check',
    'signal.org': 'check',
    'speed.cloudflare.com': 'check',
    'store.steampowered.com': 'check',
    't.me': 'check',
    'telegram.org': 'check',
    'twitch.tv': 'check',
    'ubuntu.com': 'check',
    'us02web.zoom.us': 'check',
    'vimeo.com': 'check',
    'vk.com': 'check',
    'web.telegram.org': 'check',
    'web.whatsapp.com': 'check',
    'wikipedia.org': 'check',
    'www.anthropic.com': 'check',
    'www.apple.com': 'check',
    'www.bamsoftware.com': 'check',
    'www.bbc.com': 'check',
    'www.bing.com': 'check',
    'www.capcut.com': 'check',
    'www.cloudflare.com': 'check',
    'www.debian.org': 'check',
    'www.disneyplus.com': 'check',
    'www.eff.org': 'check',
    'www.facebook.com': 'check',
    'www.gnu.org': 'check',
    'www.google.com': 'check',
    'www.gstatic.com': 'check',
    'www.iana.org': 'check',
    'www.instagram.com': 'check',
    'www.kbzpay.com': 'check',
    'www.lg.com': 'check',
    'www.linkedin.com': 'check',
    'www.microsoft.com': 'check',
    'www.midjourney.com': 'check',
    'www.mozilla.org': 'check',
    'www.msftconnecttest.com': 'check',
    'www.msftncsi.com': 'check',
    'www.netflix.com': 'check',
    'www.openstreetmap.org': 'check',
    'www.perplexity.ai': 'check',
    'www.primevideo.com': 'check',
    'www.python.org': 'check',
    'www.reddit.com': 'check',
    'www.samsung.com': 'check',
    'www.sony.com': 'check',
    'www.tiktok.com': 'check',
    'www.twitch.tv': 'check',
    'www.vimeo.com': 'check',
    'www.whatsapp.com': 'check',
    'www.wikipedia.org': 'check',
    'www.yahoo.com': 'check',
    'www.youtube.com': 'check',
    'x.com': 'check',
    'ya.ru': 'check',
    'yandex.ru': 'check',
    'youtube.com': 'check',
    'zen.spamhaus.org': 'check',
    'zoom.us': 'check',

    # address: external IP and DNS leak checks
    'api64.ipify.org': 'address',
    'bash.ws': 'address',
    'checkip.amazonaws.com': 'address',
    'ifconfig.me': 'address',
    'ipify.org': 'address',

    # names: DNS resolvers
    'cloudflare-dns.com': 'names',
    'common.dot.dns.yandex.net': 'names',
    'dns.adguard-dns.com': 'names',
    'dns.google': 'names',
    'dns.msftncsi.com': 'names',
    'dns.nextdns.io': 'names',
    'dns.quad9.net': 'names',
    'dns10.quad9.net': 'names',
    'doh.dns.sb': 'names',
    'dot.sb': 'names',
    'one.one.one.one': 'names',
    'protective.joindns4.eu': 'names',
    'unfiltered.adguard-dns.com': 'names',
    'unfiltered.joindns4.eu': 'names',
    'use-application-dns.net': 'names',

    # countries: IP-to-country and ASN databases
    'db-ip.com': 'countries',
    'download.db-ip.com': 'countries',
    'iptoasn.com': 'countries',

    # calls: STUN reachability checks
    'global.stun.twilio.com': 'calls',
    'stun.cloudflare.com': 'calls',
    'stun.l.google.com': 'calls',
    'stun.nextcloud.com': 'calls',
    'stun.sip.us': 'calls',

    # tor: Tor bundles, bridges, and Snowflake
    '1723079976.rsc.cdn77.org': 'tor',
    'archive.torproject.org': 'tor',
    'bridges.torproject.org': 'tor',
    'cdn.zk.mk': 'tor',
    'dist.torproject.org': 'tor',
    'mirrors.mit.edu': 'tor',
    'snowflake-broker.torproject.net': 'tor',
    'snowflake.torproject.net': 'tor',
    'tor.eff.org': 'tor',
    'www.cdn77.com': 'tor',

    # warp: Cloudflare WARP registration and endpoint
    'api.cloudflareclient.com': 'warp',
    'engage.cloudflareclient.com': 'warp',

    # cloud: optional VPS, CDN, proxy-provider, container, and browser integrations
    'api.decodo.com': 'cloud',
    'api.digitalocean.com': 'cloud',
    'api.fastly.com': 'cloud',
    'api.gcore.com': 'cloud',
    'api.hetzner.cloud': 'cloud',
    'api.oxylabs.io': 'cloud',
    'api.proxy-cheap.com': 'cloud',
    'api.scaleway.com': 'cloud',
    'api.vultr.com': 'cloud',
    'api.w.org': 'cloud',
    'app.octobrowser-mirror1.com': 'cloud',
    'app.octobrowser-mirror1.net': 'cloud',
    'app.octobrowser-mirror1.org': 'cloud',
    'app.octobrowser.net': 'cloud',
    'auth.docker.io': 'cloud',
    'dolphin-anty-api.com': 'cloud',
    'gate.decodo.com': 'cloud',
    'ghcr.io': 'cloud',
    'production.cloudfront.docker.com': 'cloud',
    'proxy-seller.com': 'cloud',
    'proxy.webshare.io': 'cloud',
    'registry-1.docker.io': 'cloud',
    'resi-api.iproyal.com': 'cloud',
}

#: Host literals in source code that the program itself does not request automatically:
#: documentation/licence/store links, passive blockpage signatures, SSRF blocklists,
#: XML namespaces, local service placeholders, and non-host filenames.
ONLY_LINKS = frozenset({
    # Non-host literals and local/test placeholders
    '10.10',
    'agent.example.test',
    'example.org',
    'fixture.invalid',
    'gui-address.json',
    'host.docker.internal',
    'kubernetes.default',
    'kubernetes.default.svc',
    'kubernetes.default.svc.cluster.local',
    'owner.invalid',
    'proxies.sqlite3',
    'replay.invalid',
    'service.example.test',
    'site-blocked.ru',
    'synth.invalid',
    'trace.invalid',
    'turn.example.org',
    'vpn.example.org',
    'workbench.invalid',

    # XML namespaces
    'schemas.xmlsoap.org',

    # Cloud metadata names that workload_proxy blocks (never requested)
    'instance-data.ec2.internal',
    'metadata.azure.com',
    'metadata.azure.internal',
    'metadata.goog',
    'metadata.google.internal',
    'metadata.hetzner.cloud',
    'metadata.oraclecloud.com',
    'metadata.packet.net',
    'metadata.platformequinix.com',
    'metadata.tencentyun.com',

    # Passive ISP blockpage match patterns in diagnose_net.py / field_report.py
    'blackhole.beeline.ru',
    'block.ip.center.rt.ru',
    'block.mgts.ru',
    'block.rt.ru',
    'blocked.akado.ru',
    'blocked.mgts.ru',
    'blocked.mts.ru',
    'blocked.netbynet.ru',
    'blocked.tinkoff.ru',
    'blockpage.xl.co.id',
    'dom.ru',
    'eais.rkn.gov.ru',
    'erblock.crimea.com',
    'forbidden.yota.ru',
    'fz139.ttk.ru',
    'internet-positif.org',
    'internet.ir',
    'internet.mts.by',
    'internetbaik.telkomsel.com',
    'internetpositif.uzone.id',
    'lamanlabuh.aduankonten.id',
    'lawfilter.ertelecom.ru',
    'lighthouse.du.ae',
    'm.megafonpro.ru',
    'mercusuar.uzone.id',
    'peyvandha.ir',
    'proxy.etisalat.ae',
    'reestr.mitc.uz',
    'subblock.mts.ru',
    't2blocked.com',
    'trustpositif.kominfo.go.id',
    'unblock.mts.ru',
    'warning.rt.ru',
    'www.a1.by',
    'www.ufanet.ru',

    # Documentation, licence, store, and external-app links shown to the user
    'app.hiddify.com',
    'apps.apple.com',
    'changedetection.io',
    'developer.android.com',
    'docs.dolphin-anty-cdn.com',
    'docs.dolphin-anty.com',
    'docs.incogniton.com',
    'docs.octobrowser.net',
    'docs.undetectable.io',
    'docs.v2raytun.com',
    'explorer.ooni.org',
    'git.zx2c4.com',
    'gologin.com',
    'guide.morelogin.com',
    'help.adspower.com',
    'help.kameleo.io',
    'hiddify.com',
    'img.shields.io',
    'itunes.apple.com',
    'localapi-doc-en.adspower.com',
    'multilogin.com',
    'opendatacommons.org',
    'openwrt.org',
    'play.google.com',
    'signal.tube',
    'sing-box.sagernet.org',
    'slsa.dev',
    'support.morelogin.com',
    'wa.me',
    'www.happ.su',
    'www.wireguard.com',
})

_lock = threading.Lock()
_installed = False
_httpx_wrapped = False
_httpx_hook = None
_started_at = time.time()
_entries: dict[str, list] = {}
_overflow_hashes: set[bytes] = set()
_overflow_more = 0
_seq = 0
_direct_seq: dict[str, int] = {}
_last_urllib: dict[int, tuple[str, float]] = {}
_dirty = False
_active_child = False
_clean_cache: dict[str, str | None] = {}
_BAD_HOST_CHAR = re.compile(r'[\x00-\x20\x7f:/?@#\\[\]%]')
_CLEAN_CACHE_MAX = 512


def _clean_host(value):
    """Return lowercase ASCII/IDNA host name, or None for loopback, local, empty, malformed, or bare IP values."""
    if type(value) is str:
        cached = _clean_cache.get(value, ...)
        if cached is not ...:
            return cached
        raw = value
    elif isinstance(value, bytes):
        try:
            raw = value.decode('ascii')
        except UnicodeDecodeError:
            return None
        cached = _clean_cache.get(raw, ...)
        if cached is not ...:
            return cached
    else:
        return None
    if not raw or len(raw) > 255 or _BAD_HOST_CHAR.search(raw):
        return None
    name = raw.rstrip('.').lower()
    if '..' in name or name.startswith('.'):
        return None
    dot = name.rfind('.')
    if dot <= 0 or len(name) > 253:
        return None
    if not name.isascii():
        try:
            name = name.encode('idna').decode('ascii').lower()
        except UnicodeError:
            return None
        if len(name) > 253 or '..' in name or name.startswith('.'):
            return None
        dot = name.rfind('.')
        if dot <= 0:
            return None
    tld = name[dot + 1:]
    if not tld or tld.isdigit() or tld in _LOCAL_TLDS:
        return None
    if name == 'home.arpa' or name.endswith('.home.arpa'):
        return None
    if name[0].isdigit() and tld.startswith('0x'):
        try:
            socket.inet_aton(name)
            return None
        except OSError:
            pass
    if len(_clean_cache) >= _CLEAN_CACHE_MAX:
        _clean_cache.clear()
    _clean_cache[raw] = name
    return name


def _record(name, direct, *, from_urllib=False, now=None, upgrade_urllib=False):
    global _seq, _overflow_more, _dirty
    ts = time.time() if now is None else now
    if from_urllib or upgrade_urllib:
        mono = time.monotonic()
        tid = threading.get_ident()
    with _lock:
        _seq += 1
        seq = _seq
        if upgrade_urllib:
            recent = _last_urllib.pop(tid, None)
            if recent is not None and recent[0] == name and mono - recent[1] <= _URLLIB_WINDOW_S:
                existing = _entries.get(name)
                if existing is not None:
                    existing[2] = ts
                    existing[3] = True
                    _direct_seq[name] = seq
                    _dirty = True
                    return
        elif from_urllib:
            if len(_last_urllib) > 64:
                _last_urllib.clear()
            _last_urllib[tid] = (name, mono)
        entry = _entries.get(name)
        if entry is not None:
            entry[0] += 1
            entry[2] = ts
            if direct:
                entry[3] = True
                _direct_seq[name] = seq
            _dirty = True
            return
        if len(_entries) >= MAX_HOSTS:
            digest = hashlib.blake2b(name.encode('ascii', 'ignore'), digest_size=8).digest()
            if digest not in _overflow_hashes:
                if len(_overflow_hashes) < _OVERFLOW_HASH_CAP:
                    _overflow_hashes.add(digest)
                else:
                    _overflow_more += 1
                _dirty = True
            return
        _entries[name] = [1, ts, ts, bool(direct)]
        if direct:
            _direct_seq[name] = seq
        _dirty = True


def _note_direct(raw_host):
    try:
        name = _clean_host(raw_host)
        if name is not None:
            _record(name, True, upgrade_urllib=bool(_last_urllib))
    except Exception:
        pass


def _note_urllib(url):
    try:
        host = urlsplit(url).hostname
        if host is None:
            return
        name = _clean_host(host)
        if name is not None:
            _record(name, False, from_urllib=True)
    except Exception:
        pass


def _audit(event, args):
    if event == 'socket.getaddrinfo' or event == 'socket.gethostbyname':
        if args and args[0]:
            _note_direct(args[0])
    elif event == 'urllib.Request':
        if args and isinstance(args[0], str):
            _note_urllib(args[0])


def _transport_uses_proxy(client, url):
    try:
        getter = getattr(client, '_transport_for_url', None)
        if getter is None:
            return True
        transport = getter(url)
        pool = getattr(transport, '_pool', None)
        if pool is not None:
            return type(pool).__name__ in _PROXY_POOL_NAMES
        if getattr(transport, '_proxy', None) is not None or getattr(transport, 'proxy', None) is not None:
            return True
        return False
    except Exception:
        return True


def _record_httpx(client, request, response, before_seq):
    try:
        req_url = request.url if request is not None else None
        req_host = req_url.host if req_url is not None else None
        history = response.history if response is not None else None
        final_url = response.request.url if response is not None and response.request is not None else None
        final_host = final_url.host if final_url is not None else None
        if not history and (not final_host or final_host == req_host):
            name = _clean_host(req_host)
            if name is None:
                return
            if _transport_uses_proxy(client, req_url):
                _record(name, False)
                return
            with _lock:
                if _direct_seq.get(name, 0) > before_seq:
                    return
            _record(name, True)
            return
        seen = {}
        if req_host:
            name = _clean_host(req_host)
            if name is not None:
                seen[name] = req_url
        if history:
            for hop in history:
                hop_url = hop.request.url
                name = _clean_host(hop_url.host)
                if name is not None:
                    seen[name] = hop_url
        if final_host:
            name = _clean_host(final_host)
            if name is not None:
                seen[name] = final_url
        for name, url in seen.items():
            if _transport_uses_proxy(client, url):
                _record(name, False)
                continue
            with _lock:
                if _direct_seq.get(name, 0) > before_seq:
                    continue
            _record(name, True)
    except Exception:
        pass


def _wrap_httpx_module(httpx_mod):
    global _httpx_wrapped
    with _lock:
        if _httpx_wrapped:
            return
        orig_sync = httpx_mod.Client.send
        orig_async = httpx_mod.AsyncClient.send

        def sync_send(self, request, *args, **kwargs):
            before = _seq
            response = None
            try:
                response = orig_sync(self, request, *args, **kwargs)
                return response
            finally:
                _record_httpx(self, request, response, before)

        async def async_send(self, request, *args, **kwargs):
            before = _seq
            response = None
            try:
                response = await orig_async(self, request, *args, **kwargs)
                return response
            finally:
                _record_httpx(self, request, response, before)

        httpx_mod.Client.send = sync_send
        httpx_mod.AsyncClient.send = async_send
        _httpx_wrapped = True


class _WrappingLoader:
    """Delegate module execution and wrap httpx once it finishes loading."""

    def __init__(self, loader):
        self._loader = loader

    def create_module(self, spec):
        creator = getattr(self._loader, 'create_module', None)
        return creator(spec) if creator is not None else None

    def exec_module(self, module):
        self._loader.exec_module(module)
        _wrap_httpx_module(module)

    def __getattr__(self, name):
        return getattr(self._loader, name)


class _HttpxImportHook:
    """Meta-path hook that avoids importing httpx eagerly at app startup."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname != 'httpx':
            return None
        with _lock:
            if self in sys.meta_path:
                sys.meta_path.remove(self)
        spec = importlib.util.find_spec(fullname)
        if spec is None or spec.loader is None or not hasattr(spec.loader, 'exec_module'):
            return spec
        spec.loader = _WrappingLoader(spec.loader)
        return spec


def _wrap_httpx():
    global _httpx_hook
    with _lock:
        if _httpx_wrapped:
            return
        loaded = sys.modules.get('httpx')
    if loaded is not None:
        _wrap_httpx_module(loaded)
        return
    with _lock:
        if _httpx_wrapped or _httpx_hook is not None:
            return
        _httpx_hook = _HttpxImportHook()
        sys.meta_path.insert(0, _httpx_hook)


def install():
    """Install the audit hook and httpx wrappers once per process."""
    global _installed, _started_at
    with _lock:
        if _installed:
            return False
        _started_at = time.time()
        _installed = True
        sys.addaudithook(_audit)
    _wrap_httpx()
    return True


def reset():
    """Clear in-memory records (used by tests)."""
    global _started_at, _overflow_more, _seq, _dirty
    with _lock:
        _started_at = time.time()
        _entries.clear()
        _overflow_hashes.clear()
        _overflow_more = 0
        _seq = 0
        _direct_seq.clear()
        _last_urllib.clear()
        _dirty = False


def reason_of(host, chosen=()):
    """Return the plain reason key for ``host``."""
    name = (host or '').rstrip('.').lower()
    if not name:
        return 'unknown'
    found = REASONS.get(name)
    if found is not None:
        return found
    if chosen:
        if name in chosen:
            return 'chosen'
        part = name
        while '.' in part:
            part = part.partition('.')[2]
            if part in chosen:
                return 'chosen'
    for suffix, reason in SUFFIX_REASONS.items():
        if name == suffix or name.endswith('.' + suffix):
            return reason
    return 'unknown'


def _read_search_file(data):
    """Read child search entries without raising or mutating global state."""
    if data is None:
        return None
    path = Path(data) / SEARCH_FILE
    try:
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(_MAX_SEARCH_BYTES + 1)
        if len(raw) > _MAX_SEARCH_BYTES:
            return None
        doc = json.loads(raw.decode('utf-8'))
        if not isinstance(doc, dict):
            return None
        entries = doc.get('entries')
        if not isinstance(entries, dict):
            return None
        more = doc.get('more', 0)
        more = int(more) if isinstance(more, (int, float)) and not isinstance(more, bool) and more >= 0 else 0
        cleaned = {}
        for raw_host, row in entries.items():
            if len(cleaned) >= MAX_HOSTS:
                more += 1
                continue
            name = _clean_host(raw_host)
            if name is None or not isinstance(row, list) or len(row) != 4:
                continue
            count, first, last, direct = row
            if (isinstance(count, bool) or not isinstance(count, (int, float)) or count <= 0
                    or isinstance(first, bool) or not isinstance(first, (int, float))
                    or isinstance(last, bool) or not isinstance(last, (int, float))
                    or not isinstance(direct, bool)):
                continue
            cleaned[name] = [int(count), float(first), float(last), direct]
        return cleaned, more
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _write_search_file(data, entries, more):
    """Atomically write ``<data>/asked-search.json`` with private permissions (0600)."""
    target_dir = Path(data)
    target = target_dir / SEARCH_FILE
    if target_dir.is_symlink() or not target_dir.is_dir() or target.is_symlink():
        return False
    payload = json.dumps({'entries': entries, 'more': int(more)}, sort_keys=True, separators=(',', ':')).encode('utf-8')
    fd = None
    temp_path = None
    try:
        fd, temp_path = tempfile.mkstemp(dir=target_dir, prefix='.' + SEARCH_FILE + '.')
        try:
            stream = os.fdopen(fd, 'wb')
        except BaseException:
            with suppress(OSError):
                os.close(fd)
            raise
        with stream:
            if hasattr(os, 'fchmod'):
                with suppress(OSError, NotImplementedError):
                    os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
        with suppress(OSError):
            os.chmod(temp_path, 0o600)
        for attempt in range(5):
            try:
                os.replace(temp_path, target)
                temp_path = None
                return True
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
        return False
    except OSError:
        return False
    finally:
        if fd is not None:
            with suppress(OSError):
                os.close(fd)
        if temp_path is not None:
            with suppress(OSError):
                os.unlink(temp_path)


def clear_search_file(data):
    """Delete ``<data>/asked-search.json`` if present."""
    if data is None:
        return
    with suppress(OSError):
        (Path(data) / SEARCH_FILE).unlink(missing_ok=True)


def _merge_maps(base, extra):
    merged = {name: list(row) for name, row in base.items()}
    overflow = 0
    for name, row in extra.items():
        existing = merged.get(name)
        if existing is not None:
            existing[0] += row[0]
            existing[1] = min(existing[1], row[1])
            existing[2] = max(existing[2], row[2])
            existing[3] = existing[3] or row[3]
        elif len(merged) < MAX_HOSTS:
            merged[name] = list(row)
        else:
            overflow += 1
    return merged, overflow


def snapshot(data=None, chosen=()):
    """Return a JSON-safe snapshot of recorded hosts without writing to disk."""
    chosen_set = frozenset(h.rstrip('.').lower() for h in chosen if isinstance(h, str) and h)
    with _lock:
        started_at = _started_at
        local_entries = {name: list(row) for name, row in _entries.items()}
        more = len(_overflow_hashes) + _overflow_more
    child_data = _read_search_file(data)
    if child_data is not None:
        child_entries, child_more = child_data
        local_entries, overflow = _merge_maps(local_entries, child_entries)
        more += child_more + overflow
    rows = []
    for name, (count, first, last, direct) in local_entries.items():
        rows.append({
            'host': name,
            'count': count,
            'first': first,
            'last': last,
            'direct': bool(direct),
            'reason': reason_of(name, chosen_set),
        })
    order = {reason: idx for idx, reason in enumerate(REASON_ORDER)}
    rows.sort(key=lambda item: (order.get(item['reason'], len(order)), -item['last'], item['host']))
    return {
        'started_at': started_at,
        'rows': rows,
        'more': more,
        'search_included': True,
    }


@contextmanager
def session(data):
    """Install the recorder for the main app process and clean up the search file."""
    install()
    clear_search_file(data)
    try:
        yield
    finally:
        clear_search_file(data)


@contextmanager
def child(data):
    """Install the recorder in the proxy-search child and flush periodically."""
    global _active_child, _dirty
    install()
    if data is None:
        yield
        return
    with _lock:
        if _active_child:
            nested = True
        else:
            nested = False
            _active_child = True
    if nested:
        yield
        return
    baseline = _read_search_file(data)
    base_entries, base_more = baseline if baseline is not None else ({}, 0)
    stop = threading.Event()
    flush_lock = threading.Lock()

    def flush():
        global _dirty
        with flush_lock:
            with _lock:
                if not _dirty:
                    return
                flushed_seq = _seq
                current = {name: list(row) for name, row in _entries.items()}
                current_more = len(_overflow_hashes) + _overflow_more
            if not current and not current_more:
                return
            merged, overflow = _merge_maps(base_entries, current)
            if _write_search_file(data, merged, base_more + current_more + overflow):
                with _lock:
                    if _seq == flushed_seq:
                        _dirty = False

    def loop():
        while not stop.wait(FLUSH_INTERVAL):
            flush()

    worker = threading.Thread(target=loop, name='asked-flush', daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=5.0)
        flush()
        with _lock:
            _active_child = False
