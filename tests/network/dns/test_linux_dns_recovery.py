"""The active Linux connection may disappear between two nmcli requests."""
import os

from proxy_workbench.network.dns import system_apply as apply
from tests.network.dns.test_system_dns import FakeNM, SwitchCase, code_of, done


class LinuxDNS(SwitchCase):
    @staticmethod
    def tool(name):
        return '/usr/bin/' + name

    def test_disconnect_during_preview_cannot_return_a_partial_profile(self):
        for field in ('ipv4.dns', 'ipv6.ignore-auto-dns', 'ipv6.method'):
            system = FakeNM()

            def run(args, **kw):
                if args[-1] == '11-aa' and field in args:
                    del system.data['11-aa']
                return system(args, **kw)

            with self.subTest(field=field):
                backend = apply.NetworkManager(run, tool=self.tool)
                self.assertEqual(code_of(backend.read), 'read_failed')
                self.assertFalse(system.applied)

    def test_deleted_profile_is_omitted_as_a_whole_during_recovery(self):
        system = FakeNM()

        def run(args, **kw):
            if args[-1] == '11-aa' and 'ipv6.dns' in args:
                del system.data['11-aa']
            return system(args, **kw)

        backend = apply.NetworkManager(run, tool=self.tool)
        result = backend.read(['11-aa/ipv4.dns', '11-aa/ipv6.dns', '22-bb/ipv4.dns'])
        self.assertEqual(result, {'22-bb/ipv4.dns': ''})

    def test_failed_connection_listing_has_a_safe_code(self):
        backend = apply.NetworkManager(lambda *a, **kw: done(code=10), tool=self.tool)
        self.assertEqual(code_of(backend.read), 'read_failed')

    def test_stub_detection_is_bounded_and_follows_the_normal_resolved_link(self):
        target = self.folder / 'stub-resolv.conf'
        link = target
        if os.name == 'posix':
            link = self.folder / 'resolv.conf'
            link.symlink_to(target)
        target.write_bytes(b'nameserver 127.0.0.53\n')
        self.assertTrue(apply._resolved_in_use(lambda *a: done(), self.tool, link))
        target.write_bytes(b'nameserver 127.0.0.53\n#' + b'a' * 65536)
        self.assertFalse(apply._resolved_in_use(lambda *a: done(), self.tool, link))
