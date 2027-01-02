"""The reusable connections to the controller of the core, against a real server on loopback."""
import socket
import threading
import time
import unittest

from proxy_workbench.unblock.connection import warm

ANSWER = b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok'


class LoopbackPoolTests(unittest.TestCase):
    def serve(self, behaviour):
        """`behaviour(number, connection)` for each request, counted over all connections."""
        server = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(server.close)
        self.asked, opened = [], []
        self.addCleanup(lambda: [item.close() for item in opened])

        def talk(connection):
            try:
                while data := connection.recv(4096):
                    self.asked.append(data)
                    behaviour(len(self.asked), connection)
            except OSError:
                pass

        def accept():
            try:
                while True:
                    opened.append(server.accept()[0])
                    threading.Thread(target=talk, args=(opened[-1],), daemon=True).start()
            except OSError:
                pass
        threading.Thread(target=accept, daemon=True).start()
        pool = warm.LoopbackPool('127.0.0.1', server.getsockname()[1], 'secret')
        self.addCleanup(pool.close)
        return pool

    def test_a_silent_core_is_not_asked_a_second_time(self):
        pool = self.serve(lambda number, connection: connection.sendall(ANSWER) if number == 1 else None)
        self.assertEqual(pool.call('GET', '/one', None, 5, max_body=100), (200, b'ok'))
        begun = time.monotonic()
        with self.assertRaises(TimeoutError):
            pool.call('PUT', '/two', b'{}', 1, max_body=100)
        self.assertLess(time.monotonic() - begun, 1.9)
        self.assertEqual(sum(b'/two' in item for item in self.asked), 1)

    def test_a_connection_that_the_core_has_closed_is_replaced(self):
        def once(number, connection):
            connection.sendall(ANSWER)
            if number == 1:
                connection.close()
        pool = self.serve(once)
        for _ in range(2):
            self.assertEqual(pool.call('GET', '/one', None, 5, max_body=100), (200, b'ok'))


if __name__ == '__main__':
    unittest.main()
