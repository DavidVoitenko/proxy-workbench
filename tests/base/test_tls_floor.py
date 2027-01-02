"""Old versions of TLS are never offered. Python sees to it since 3.10, and CodeQL does not know that."""
import ssl
import unittest

import httpx

from proxy_workbench.base import tls


class Floor(unittest.TestCase):
    def test_no_context_of_the_program_offers_less_than_tls_1_2(self):
        contexts = (tls.default_context(), ssl.create_default_context(), ssl.create_default_context(ssl.Purpose.CLIENT_AUTH),
                    ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT), ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER),
                    httpx.create_ssl_context(trust_env=False))
        for context in contexts:
            self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)


if __name__ == '__main__':
    unittest.main()
