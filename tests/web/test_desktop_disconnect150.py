"""Closing the browser midway through a response must not trigger a second response."""
import unittest
from unittest.mock import Mock

from proxy_workbench.web.app import Handler


class DesktopDisconnect(unittest.TestCase):
    def handler(self):
        client = object.__new__(Handler)
        client.close_connection = False
        client.headers = {}
        client.wfile = Mock()
        client.send_header = Mock()
        client.send_response = Mock()
        client.end_headers = Mock()
        return client

    def test_disconnect_before_and_after_headers(self):
        for stage in ('headers', 'body', 'not_modified'):
            with self.subTest(stage=stage):
                client = self.handler()
                if stage == 'body':
                    client.wfile.write.side_effect = BrokenPipeError()
                else:
                    client.end_headers.side_effect = ConnectionResetError()
                if stage == 'not_modified':
                    client.headers['If-None-Match'] = '"abc"'
                client.respond(200, {'items': []}, etag='abc')
                client.send_response.assert_called_once_with(304 if stage == 'not_modified' else 200)
                self.assertTrue(client.close_connection)

    def test_other_io_errors_remain_visible(self):
        client = self.handler()
        client.wfile.write.side_effect = OSError('fixture')
        with self.assertRaisesRegex(OSError, 'fixture'):
            client.respond(200, {})
