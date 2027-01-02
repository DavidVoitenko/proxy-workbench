"""Brackets without end in a small file or answer. Python ends them with a RecursionError, which is no ValueError.

The readers of the data of strangers get such inputs in tests/fuzz. Here are the other places that read a file or an answer.
"""
import base64
import unittest

from proxy_workbench.base import vault
from proxy_workbench.proxies.checks import probe_capabilities
from proxy_workbench.proxies.providers import cost
from proxy_workbench.proxies.sources import catalog
from proxy_workbench.unblock.nodes import opens
from proxy_workbench.web.api import v1_contract

NESTS = ('[' * 250_000, '{"a":' * 50_000)
API_LONGEST = 60_000            # A cursor stands in an address.


class Deep(unittest.TestCase):
    def test_a_list_of_video_parts_has_none(self):
        self.assertEqual(probe_capabilities.parse_media_manifest(b'{"segments": ' + NESTS[0].encode()), ())

    def test_a_downloaded_catalog_is_refused(self):
        for nest in NESTS:
            with self.assertRaises(catalog.CatalogError):
                catalog.decode_catalog_bytes(nest.encode())

    def test_a_list_of_opened_sites_is_damaged(self):
        for nest in NESTS:
            self.assertIsNone(opens.parse_opens(nest))
            self.assertIsNone(opens.parse_opens(nest.encode()))

    def test_a_price_is_refused_with_its_code(self):
        for nest in NESTS:
            with self.assertRaises(cost.Invalid) as refused:
                cost._parse_json(nest.encode(), invalid_code='invalid_quote')
            self.assertEqual(str(refused.exception), 'invalid_quote')

    def test_a_sealed_file_is_corrupt(self):
        header = NESTS[0][:vault.MAX_HEADER_BYTES].encode()
        raw = vault.MAGIC + len(header).to_bytes(4) + header + bytes(vault.NONCE_BYTES + 32)
        with self.assertRaises(vault.VaultCorruptError):
            vault._parse_envelope(raw)

    def test_a_place_in_the_list_of_events_is_unreadable(self):
        cursor = base64.urlsafe_b64encode(NESTS[0][:API_LONGEST].encode()).decode().rstrip('=')
        with self.assertRaises(v1_contract.field_error('cursor', '').__class__):
            v1_contract.decode_cursor(cursor)


if __name__ == '__main__':
    unittest.main()
