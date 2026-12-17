"""One private timing sample from the signed GET's own HTTPX trace."""
from __future__ import annotations

import json
from time import monotonic_ns

from . import branding


MAX_HAR_BYTES = 4096
PLACEHOLDER = 'https://owner.invalid/'
SCOPE_FIELD = '_workbenchOwnerScope'
COMMENT = 'Signed GET. URL and date are placeholders. Wait includes response headers.'
TRANSFER_ERRORS = frozenset({'timeout', 'fetch_failed', 'unsupported_encoding',
                             'incomplete_body', 'invalid_length', 'too_large'})


def result_for_status(status):
    if 200 <= status < 300:
        return 'success'
    if status in (301, 302, 303, 307, 308):
        return 'redirect'
    return 'http_error' if status >= 400 else 'other_status'


def _ms(start, end):
    return round((end - start) / 1_000_000, 3)


class Capture:
    """Keep scalar measurements only. CONNECT and the GET share a trace."""

    def __init__(self, scope):
        self.scope = scope
        self.start = self.tls = self.secure = self.send = self.sent = self.headers = self.end = None
        self.request_size = -1
        self.version = ''
        self.status = 0
        self.received = 0

    def trace(self, event, info):
        if event == 'connection.connect_tcp.started':
            self.start = monotonic_ns()
        elif event == 'proxy.start_tls.started':
            self.tls = monotonic_ns()
        elif event == 'proxy.start_tls.complete':
            self.secure = monotonic_ns()
        elif event == 'http11.send_request_headers.started' and info['request'].method == b'GET':
            request = info['request']
            # HTTP/1.1 request line, h11's "name: value" lines and terminating CRLF.
            self.request_size = (len(b'GET  HTTP/1.1\r\n\r\n') + len(request.url.target)
                                 + sum(len(k) + len(v) + 4 for k, v in request.headers))
            self.send = monotonic_ns()
        elif self.send is not None and event == 'http11.send_request_body.complete':
            self.sent = monotonic_ns()
        elif self.sent is not None and event == 'http11.receive_response_headers.complete':
            self.headers = monotonic_ns()
            version, status, _, _ = info['return_value']
            self.version = {b'HTTP/1.0': 'HTTP/1.0', b'HTTP/1.1': 'HTTP/1.1'}.get(version, '')
            self.status = status if 100 <= status <= 599 else 0
        elif self.sent is not None and event in ('http11.receive_response_headers.failed',
                                                  'http11.receive_response_body.failed',
                                                  'http11.receive_response_body.complete'):
            self.end = monotonic_ns()

    def finish(self):
        if self.end is None:
            self.end = monotonic_ns()

    def document(self, error=None):
        if (None in (self.start, self.send, self.sent, self.end)
                or (error is not None and error not in TRANSFER_ERRORS)
                or (error is None and not self.status)):
            raise ValueError('incomplete_trace')
        outcome = error or result_for_status(self.status)
        size = self.received if outcome == 'success' else -1
        timings = {
            'dns': -1, 'blocked': -1, 'connect': _ms(self.start, self.send),
            'ssl': _ms(self.tls, self.secure) if None not in (self.tls, self.secure) else -1,
            'send': _ms(self.send, self.sent),
            'wait': _ms(self.sent, self.headers if self.headers is not None else self.end),
            'receive': _ms(self.headers, self.end) if self.headers is not None else 0,
        }
        entry = {
            'startedDateTime': '1970-01-01T00:00:00.000Z',
            'time': _ms(self.start, self.end), 'timings': timings, '_result': outcome,
            'request': {'method': 'GET', 'url': PLACEHOLDER, 'httpVersion': 'HTTP/1.1',
                        'headers': [], 'cookies': [], 'queryString': [],
                        'headersSize': self.request_size, 'bodySize': 0},
            'response': {'status': self.status, 'statusText': '', 'httpVersion': self.version,
                         'headers': [], 'cookies': [], 'redirectURL': '',
                         'headersSize': -1, 'bodySize': size, '_receivedBytes': self.received,
                         'content': {'size': size, 'mimeType': ''}},
            'cache': {},
        }
        document = {'log': {
            'version': '1.2',
            'creator': {'name': branding.PRODUCT_NAME, 'version': branding.PRODUCT_VERSION},
            'comment': COMMENT, SCOPE_FIELD: self.scope,
            'entries': [entry],
        }}
        if len(json.dumps(document, allow_nan=False).encode()) > MAX_HAR_BYTES:
            raise ValueError('oversized_trace')
        return document
