"""No other application on the phone gets into the VPN through a port of ours.

Some VPN applications open a proxy without a password on 127.0.0.1. Every application on the phone can then use it, and one that
looks for a VPN learns the address of the server. Each place of ours that listens is named here together with what guards it, so
a new one cannot appear without a look at its guard.
"""
from pathlib import Path
import re
import unittest

PHONE = Path(__file__).resolve().parents[2] / 'native' / 'android-vpn'
#: file: (how often it listens, the line that keeps strangers out)
DOORS = {
    # Sharing with other devices (2 TCP listeners on the Wi-Fi/hotspot address, plus 1 ephemeral UDP bind probe closed at once to refuse every own IPv4 of the phone).
    'engine/beside.go': (3, '!besideAllowLoopback && (peer == host || isOwnIPv4(peerIP))'),
    'engine/beside_udp.go': (1, '!fromIP.Is4() || fromIP != a.peerIP'),
    # The loopback SOCKS5 door for tor, guarded by a random secret of this run.
    'engine/tor.go': (1, 'subtle.ConstantTimeCompare([]byte(word), []byte(w.secret)) != 1'),
    # The check over the cable, one site and one client, with a new password of 32 random bytes each time.
    'src/usb/UsbProxy.java': (1, 'service.refusal(input, from.getOutputStream(), password)'),
    # The page with files for a device beside the phone. It gives out these files and opens nothing. On a television it takes one text
    # from a phone instead, which fills a page that asks the person, see TypeScreen.
    'src/servers/LocalPage.java': (1, 'token.append("abcdefghjkmnpqrstuvwxyz23456789".charAt(random.nextInt(31)))'),
    # The channel to our own engine, not a port. Another application is refused by its number.
    'src/session/CoreProcess.java': (1, 'peer.getPeerCredentials().getUid() != android.os.Process.myUid()'),
}
LISTENS = {
    '.go': r'\b(?:net|tls|http|pt|quic|unix|syscall)\.(?:Listen\w*|Serve\w*)\s*\(|\bListenConfig\s*\{'
           r'|\.(?:ListenAndServe(?:TLS)?|ListenTCP|ListenUDP)\s*\(',
    '.java': r'\bnew\s+(?:[\w.]+\.)?(?:(?:Local|SSL)?Server|Datagram|Multicast)Socket\s*\('
             r'|\b(?:ServerSocket|AsynchronousServerSocket|Datagram)Channel\s*\.\s*open\s*\(|\bcreateServerSocket\s*\(',
}


class Doors(unittest.TestCase):
    def test_every_place_that_listens_is_known_and_guarded(self):
        found = {}
        for path in sorted([*(PHONE / 'engine').rglob('*.go'), *(PHONE / 'src').rglob('*.java')]):
            if path.name.endswith('_test.go'):
                continue
            count = len(re.findall(LISTENS[path.suffix], path.read_text(encoding='utf-8')))
            if count:
                found[path.relative_to(PHONE).as_posix()] = count
        self.assertEqual(found, {name: count for name, (count, _) in DOORS.items()})
        for name, (_, guard) in DOORS.items():
            self.assertIn(guard, (PHONE / name).read_text(encoding='utf-8'), name)

    def test_the_sharing_for_the_phone_itself_is_on_only_in_tests(self):
        for path in (PHONE / 'engine').rglob('*.go'):
            if not path.name.endswith('_test.go'):
                self.assertNotRegex(path.read_text(encoding='utf-8'), r'besideAllowLoopback\s*=\s*true', path.name)

    def test_the_core_gets_no_port_of_its_own(self):
        # The core knows these words for its own proxy ports. Its only entrance here is the tunnel of Android.
        for path in (PHONE / 'engine').rglob('*.go'):
            if not path.name.endswith('_test.go'):
                self.assertNotRegex(path.read_text(encoding='utf-8'),
                                    r'"(?:mixed-port|socks-port|redir-port|tproxy-port|external-controller|listeners)"'
                                    r'|\bReCreate(?:Mixed|HTTP|Socks|Redir|TProxy)\b', path.name)

    def test_listener_patterns_catch_library_and_channel_doors(self):
        go = re.compile(LISTENS['.go'])
        for call in ('pt.ListenSocks("tcp4", "127.0.0.1:0")', 'tls.Listen("tcp", ":0", cfg)',
                     'http.ListenAndServe(":0", nil)', 'net.ListenUnix("unix", addr)',
                     'net.ListenUDP("udp4", addr)', 'quic.ListenAddr(":0", tlsCfg, nil)',
                     'net.ListenConfig{', 'server.ListenAndServeTLS (', 'network.ListenTCP('):
            self.assertIsNotNone(go.search(call), call)
        self.assertIsNone(go.search('node.ListenPacketContext(ctx, m)'))

        java = re.compile(LISTENS['.java'])
        for call in ('new SSLServerSocket(', 'new MulticastSocket(', 'ServerSocketChannel.open(',
                     'AsynchronousServerSocketChannel.open(', 'DatagramChannel.open(', 'createServerSocket(',
                     'new java.net.ServerSocket (', 'new\nandroid.net.LocalServerSocket(', 'DatagramChannel . open('):
            self.assertIsNotNone(java.search(call), call)

    def test_build_checks_the_inventory_and_exercises_local_clients(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertLess(build.index('python3 -I -B ../../tests/android/test_android_doors.py'), build.index('go test '))
        for test in ('usb.UsbProxyTest', 'servers.LocalPageTest', 'session.RecoveryTest', 'state.AutoNetTest'):
            self.assertIn(test, build)
        for name, guard, access in (
            ('engine/tor.go', 'subtle.ConstantTimeCompare', 'far := w.ready[b.line]'),
            ('engine/tor.go', 'subtle.ConstantTimeCompare', 'conn.Reject()'),
            ('engine/beside.go', 'isOwnIPv4(peerIP)', 'go h.serveConn('),
            ('src/servers/LocalPage.java', 'if (!neighbour(peer.getLocalAddress(), from))', 'workers.execute('),
            ('src/usb/UsbProxy.java', 'if (refusal != null)', 'connector.connect('),
            ('src/session/CoreProcess.java', 'peer.getPeerCredentials().getUid()', 'return peer;'),
        ):
            source = (PHONE / name).read_text(encoding='utf-8')
            self.assertLess(source.index(guard), source.index(access), name)
        usb_protocol = (PHONE / 'src/usb/UsbProtocol.java').read_text(encoding='utf-8')
        self.assertNotIn('"proxy-workbench"', usb_protocol)


if __name__ == '__main__':
    unittest.main()
