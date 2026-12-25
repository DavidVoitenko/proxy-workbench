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
    # Sharing with other devices. It listens on the address in the Wi-Fi only, and not for the phone itself.
    'engine/beside.go': (2, '!besideAllowLoopback && peer == h.host'),
    'engine/beside_udp.go': (1, '!fromIP.Is4() || fromIP != a.peerIP'),
    # The check over the cable, one site and one client, with a new password of 32 random bytes each time.
    'src/usb/UsbProxy.java': (1, 'service.refusal(input, from.getOutputStream(), password)'),
    # The page with files for a device beside the phone. It gives out these files and opens nothing.
    'src/servers/LocalPage.java': (1, 'token.append("abcdefghjkmnpqrstuvwxyz23456789".charAt(random.nextInt(31)))'),
    # The channel to our own engine, not a port. Another application is refused by its number.
    'src/session/CoreProcess.java': (1, 'peer.getPeerCredentials().getUid() != android.os.Process.myUid()'),
}
LISTENS = {'.go': r'\bnet\.Listen(?:Packet|TCP|UDP|Config)?\(|\bListenConfig\{', '.java': r'\bnew (?:Local)?ServerSocket\(|\bnew DatagramSocket\('}


class Doors(unittest.TestCase):
    def test_every_place_that_listens_is_known_and_guarded(self):
        found = {}
        for path in sorted([*(PHONE / 'engine').glob('*.go'), *(PHONE / 'src').rglob('*.java')]):
            if path.name.endswith('_test.go'):
                continue
            count = len(re.findall(LISTENS[path.suffix], path.read_text(encoding='utf-8')))
            if count:
                found[path.relative_to(PHONE).as_posix()] = count
        self.assertEqual(found, {name: count for name, (count, _) in DOORS.items()})
        for name, (_, guard) in DOORS.items():
            self.assertIn(guard, (PHONE / name).read_text(encoding='utf-8'), name)

    def test_the_sharing_for_the_phone_itself_is_on_only_in_tests(self):
        for path in (PHONE / 'engine').glob('*.go'):
            if not path.name.endswith('_test.go'):
                self.assertNotRegex(path.read_text(encoding='utf-8'), r'besideAllowLoopback\s*=\s*true', path.name)

    def test_the_core_gets_no_port_of_its_own(self):
        # The core knows these words for its own proxy ports. Its only entrance here is the tunnel of Android.
        for path in (PHONE / 'engine').glob('*.go'):
            if not path.name.endswith('_test.go'):
                self.assertNotRegex(path.read_text(encoding='utf-8'),
                                    r'"(?:mixed-port|socks-port|redir-port|tproxy-port|external-controller|listeners)"'
                                    r'|\bReCreate(?:Mixed|HTTP|Socks|Redir|TProxy)\b', path.name)


if __name__ == '__main__':
    unittest.main()
