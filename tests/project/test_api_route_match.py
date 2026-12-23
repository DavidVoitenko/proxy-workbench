"""Route matching picks the handler and fills the Allow header.

match_route and allowed_methods were only exercised indirectly through
full requests; these cases pin the matching rules themselves, including
that every route in the table can be found by its own method and path.
"""
import re
import unittest

from proxy_workbench.web.api.v1 import ROUTES, allowed_methods, match_route


class ApiRouteMatch(unittest.TestCase):
    def test_match_route_finds_a_fixed_path(self):
        route, params = match_route('GET', '/v1/health')
        self.assertIsNotNone(route)
        self.assertEqual(route.operation, 'service.health')
        self.assertEqual(params, {})

    def test_match_route_reads_the_id_parameter(self):
        route, params = match_route('GET', '/v1/keys/abc')
        self.assertIsNotNone(route)
        self.assertEqual(route.operation, 'keys.get')
        self.assertEqual(params, {'id': 'abc'})

    def test_match_route_prefers_a_fixed_path_over_a_parameter(self):
        # /v1/sources/catalog must not be read as /v1/sources/{id}.
        route, params = match_route('GET', '/v1/sources/catalog')
        self.assertIsNotNone(route)
        self.assertEqual(route.operation, 'sources.catalog')
        self.assertEqual(params, {})

    def test_match_route_rejects_wrong_method_unknown_and_outside_paths(self):
        for method, path in [
            ('POST', '/v1/health'),      # right path, wrong method
            ('GET', '/v1/no-such-thing'),  # unknown path
            ('GET', '/health'),          # outside /v1
            ('GET', '/v2/health'),       # outside /v1
        ]:
            with self.subTest(method=method, path=path):
                self.assertEqual(match_route(method, path), (None, {}))

    def test_allowed_methods_are_sorted(self):
        self.assertEqual(allowed_methods('/v1/keys'), ['GET', 'POST'])
        self.assertEqual(
            allowed_methods('/v1/keys/abc'), ['DELETE', 'GET', 'PATCH'])

    def test_allowed_methods_unknown_path_is_empty(self):
        self.assertEqual(allowed_methods('/v1/no-such-thing'), [])
        self.assertEqual(allowed_methods('/health'), [])

    def test_every_route_is_found_by_its_own_method_and_path(self):
        for route in ROUTES:
            path = re.sub(r'\{[^}]+\}', 'abc123', route.path)
            with self.subTest(method=route.method, path=route.path):
                found, params = match_route(route.method, path)
                self.assertIsNotNone(found)
                self.assertEqual(found.operation, route.operation)
                for name in re.findall(r'\{([^}]+)\}', route.path):
                    self.assertEqual(params[name], 'abc123')


if __name__ == '__main__':
    unittest.main()
