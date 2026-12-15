"""Verify TLS trust and source fetching in a packaged CLI using a local HTTPS origin."""
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ListHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/list':
            self.send_error(404)
            return
        body = b'192.0.2.1:8080\n'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def verify(command):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        certificate, key = root / 'fixture.pem', root / 'fixture.key'
        config = root / 'openssl.cnf'
        config.write_text('[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ext\n'
                          '[dn]\nCN=localhost\n[ext]\nsubjectAltName=IP:127.0.0.1\n'
                          'basicConstraints=critical,CA:TRUE\n', encoding='ascii')
        subprocess.run(['openssl', 'req', '-new', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-config', str(config), '-days', '1', '-keyout', str(key), '-out', str(certificate)],
                       check=True, stderr=subprocess.PIPE)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        with ThreadingHTTPServer(('127.0.0.1', 0), ListHandler) as server:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            server.socket.settimeout(4)
            thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
            thread.start()
            sources = root / 'sources.json'
            sources.write_text(json.dumps([f'https://127.0.0.1:{server.server_port}/list']), encoding='ascii')
            try:
                for trusted in (False, True):
                    data = root / ('trusted' if trusted else 'untrusted')
                    env = os.environ.copy()
                    env.pop('SSL_CERT_FILE', None)
                    if trusted:
                        env['SSL_CERT_FILE'] = str(certificate)
                    subprocess.run([*command, 'collect', '--data', str(data), '--sources', str(sources),
                                    '--allow-private-sources', '--source-timeout', '5', '--json'],
                                   env=env, check=True, timeout=30)
                    report = json.loads((data / 'sources-report.json').read_text(encoding='utf-8'))
                    row, = report['sources']
                    if trusted:
                        if not row['complete'] or row['error'] or report['raw_rows'] != 1:
                            raise RuntimeError('The packaged collector rejected the trusted fixture')
                    elif row['complete'] or not row['error'] or report['raw_rows']:
                        raise RuntimeError('The collector accepted an untrusted HTTPS origin')
            finally:
                server.shutdown()
                thread.join(timeout=5)
        print('The packaged CLI rejected an untrusted certificate and fetched the trusted HTTPS fixture.')


if __name__ == '__main__':
    verify(sys.argv[1:] or [sys.executable, '-m', 'proxy_workbench'])
