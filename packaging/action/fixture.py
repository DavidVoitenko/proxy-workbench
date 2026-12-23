"""A page on 127.0.0.1:18080 and an HTTP proxy on 127.0.0.1:18081, only for the test of action.yml in a workflow."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from urllib.request import ProxyHandler, build_opener


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(b'the right page')

    def answer(self, body):
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Proxy(Page):
    def do_GET(self):
        if not self.path.startswith('http://127.0.0.1:18080/'):     # no way out into the internet
            return self.send_error(403)
        with build_opener(ProxyHandler({})).open(self.path, timeout=5) as response:
            self.answer(response.read())


if __name__ == '__main__':
    threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', 18080), Page).serve_forever, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', 18081), Proxy).serve_forever()
