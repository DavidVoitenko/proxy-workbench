"""The page behind the own server: page.py ADDRESS PORT LOG. It says hello and writes down who has asked."""
import http.server
import json
import sys
import time


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f'through the server\n{self.client_address[0]}\n'.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        with open(sys.argv[3], 'a') as log:
            log.write(json.dumps(dict(at=round(time.time(), 1), asked=self.path[:80], by=self.client_address[0])) + '\n')

    def log_message(self, *_):
        pass


if __name__ == '__main__':
    http.server.ThreadingHTTPServer((sys.argv[1], int(sys.argv[2])), Page).serve_forever()
