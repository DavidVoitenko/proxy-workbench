"""Shared media-suffix and exact-domain filter for traffic-saving listeners and rotation tiers."""
from __future__ import annotations

from urllib.parse import unquote_to_bytes

from proxy_workbench.base import route_policy

MEDIA_SUFFIXES = (
    b'.jpg', b'.jpeg', b'.jfif', b'.png', b'.apng', b'.gif', b'.webp', b'.avif', b'.bmp', b'.ico',
    b'.svg', b'.svgz', b'.tif', b'.tiff', b'.heic', b'.heif', b'.jxl',
    b'.mp4', b'.m4v', b'.mov', b'.webm', b'.mkv', b'.avi', b'.mpg', b'.mpeg', b'.ogv', b'.flv',
    b'.3gp', b'.m3u8', b'.m4s', b'.mpd', b'.mp3', b'.m4a', b'.ogg', b'.oga', b'.wav', b'.flac',
    b'.aac', b'.opus', b'.weba', b'.woff', b'.woff2', b'.otf', b'.ttf', b'.ttc', b'.eot',
)
_MEDIA_SUFFIXES = MEDIA_SUFFIXES


def _split_authority(authority: str, default_port: int = 80) -> tuple[str, int]:
    """Extract the host without importing gateway.server (avoids circular load)."""
    host, port = route_policy._authority(authority, default_port)
    return str(host), port


class MediaFilter:
    """Block media URL suffixes on plain HTTP and exact configured domain names.

    Only a refusal count leaves the filter; no URLs or hostnames are logged.
    """

    def __init__(self, names=()):
        domains = set()
        for value in names:
            host = route_policy._host(value)
            if not isinstance(host, str) or '.' not in host or host in domains:
                raise ValueError('invalid_request')
            domains.add(host)
        self.domains = frozenset(domains)
        self.blocked = 0

    @classmethod
    def from_request(cls, body):
        enabled, names = body.get('save_traffic', False), body.get('media_domains', [])
        if type(enabled) is not bool or type(names) is not list or len(names) > 100 or (names and not enabled):
            raise ValueError('invalid_request')
        return cls(names) if enabled else None

    def matches(self, host, url=None) -> bool:
        """Pure check used both by personal listeners and by rotation tier rules."""
        # SOCKS5 decoded IDNA. Compare its original ASCII name, never
        # resolving it or trying to infer a domain from an IP address.
        name = host if host.isascii() else host.encode('idna').decode('ascii')
        blocked = name.lower().removesuffix('.') in self.domains
        if url is not None and url.lower().startswith('http://'):
            # The gateway already required absolute HTTP form. Strip the
            # query before finding the path, including a slash in a query.
            authority, _, path = url[7:].partition('?')[0].partition('#')[0].partition('/')
            if '?' in host or '#' in host:
                # Absolute URL with a query and no slash after the authority.
                name, _ = _split_authority(authority, 80)
                blocked = name.lower().removesuffix('.') in self.domains
            blocked = blocked or unquote_to_bytes(path).lower().endswith(MEDIA_SUFFIXES)
        return blocked

    def blocks(self, host, url=None) -> bool:
        blocked = self.matches(host, url)
        if blocked:
            self.blocked += 1
        return blocked
