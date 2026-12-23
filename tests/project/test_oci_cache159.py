"""Plan and rebuild an offline CI cache through the Workbench entry point."""
from unittest.mock import patch

from tests.integrations.test_oci_cache140 import LayoutFixture


class CompactTests(LayoutFixture):
    def test_confirmed_subset_with_shared_layer_and_exact_budget(self):
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network access')))
        first = self.add(self.one)
        second = self.add(self.two, 'ci/test')
        index = self.index(self.one, self.two)
        self.add(dict(digest=index), 'ci/all')
        source = {path.name: path.read_bytes() for path in self.cache.iterdir()}
        output = self.base / 'new cache'
        allow = ('--allow', 'ci/team/base@' + self.one['digest'], '--allow', 'ci/test@' + self.two['digest'])

        def compact(limit, *extra, target=output, ok=True):
            return self.cli('compact', '--output', target, *allow, '--max-bytes', limit, *extra, ok=ok)

        estimate = compact(1, ok=False)
        self.assertEqual(estimate['code'], 'byte_limit')
        self.assertNotIn('plan_id', estimate)
        total = estimate['total_bytes']
        self.assertEqual(compact(total - 1, ok=False)['code'], 'byte_limit')
        plan = compact(total)
        self.assertFalse(plan['published'])
        self.assertEqual(plan['roots'], 2)
        self.assertEqual(plan['objects'], 6)
        self.assertEqual(plan['logical_bytes'], first['bytes'] + second['bytes'])
        self.assertEqual(plan['shared_bytes'], self.layer['size'])
        self.assertEqual(plan['saved_bytes'], self.layer['size'])
        self.assertEqual(plan['bytes'], plan['logical_bytes'] - self.layer['size'])
        self.assertEqual(total, plan['bytes'] + plan['reference_bytes'])
        confirm = ('--confirm', plan['plan_id'])
        self.assertEqual(compact(total + 1, *confirm, ok=False)['code'], 'plan_mismatch')
        other = self.base / 'different'
        self.assertEqual(compact(total, *confirm, target=other, ok=False)['code'], 'plan_mismatch')
        self.assertFalse(other.exists())
        self.assertEqual(compact(total, *confirm, target=self.cache / 'child', ok=False)['code'],
                         'separate_cache_required')
        self.assertFalse(output.exists())
        self.assertEqual({p.name: p.read_bytes() for p in self.cache.iterdir()}, source)

        layer = self.cache / self.layer['digest'][7:]
        layer.write_bytes(b'X' * self.layer['size'])
        self.assertEqual(compact(total, *confirm, ok=False)['code'], 'digest_mismatch')
        self.assertFalse(output.exists())
        layer.write_bytes(source[layer.name])

        self.assertEqual(compact(total, *confirm), dict(plan, published=True))
        self.assertEqual(compact(total, *confirm, ok=False)['code'], 'cache_exists')
        self.assertEqual(self.cli('verify', *allow, cache=output),
                         dict(ok=True, bytes=plan['bytes'], objects=plan['objects']))
        self.cli('verify', '--allow', 'ci/all@' + index, cache=output, ok=False)
        self.assertFalse((output / index[7:]).exists())
        self.assertEqual(sum(p.stat().st_size for p in output.iterdir()), total)
        for path in output.iterdir():
            self.assertFalse(path.samefile(self.cache / path.name))
            self.assertEqual(path.read_bytes(), source[path.name])
        self.assertEqual({p.name: p.read_bytes() for p in self.cache.iterdir()}, source)
        self.assertFalse(list(self.base.glob('.compact-*')))
