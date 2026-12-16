"""Read on stdin by Python in a disposable, offline, read-only container."""
from contextlib import closing
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import socket
import ssl
import sys
import threading


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append(self.path)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def verify(mode, digest):
    assert [name for _, name in socket.if_nameindex()] == ['lo']
    assert os.statvfs('/').f_flag & os.ST_RDONLY
    assert not Path('/run/secrets/company_ca').exists()
    mounted = Path('/run/company-ca.pem')
    if mode == 'mounted':
        assert os.environ['SSL_CERT_FILE'] == str(mounted)
        assert os.statvfs(mounted).f_flag & os.ST_RDONLY
        assert hashlib.sha256(mounted.read_bytes()).hexdigest() == digest
    else:
        assert mode == 'clean'
        assert 'SSL_CERT_FILE' not in os.environ and not mounted.exists()

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain('/fixture/chain.pem', '/fixture/server.key')
    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        server.requests = []
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.handle_request, daemon=True)
        worker.start()
        with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, timeout=5)) as client:
            try:
                client.request('GET', '/probe')
                assert client.getresponse().status == 204 and mode == 'mounted'
            except ssl.SSLCertVerificationError:
                assert mode == 'clean'
        worker.join(5)
        assert not worker.is_alive()
        assert server.requests == (['/probe'] if mode == 'mounted' else [])
    print('HTTP 204' if mode == 'mounted' else 'TLS rejected')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    verify(*sys.argv[1:])
