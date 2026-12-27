"""Private hand-off, changes reviewed over SSH and failure paths of the Linux worker."""
import ast
import base64
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from proxy_workbench.unblock.nodes import formats, profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import install, server, strong, strong_plan, strong_worker
from . import test_unblock_server as local

ADDRESS = '203.0.113.8'
TARGET = 'linux-amd64'


def facts(*pairs):
    return dict(target=TARGET, limited=True, state=(
        dict(auto=False, version=server.core_version(), sets=list(pairs)) if pairs else None))


def worker():
    space = {}
    raw = strong_worker.program().decode('ascii')
    ast.parse(raw, feature_version=(3, 8))
    # Only the Linux entry point takes a flock. Exercise the worker itself on every host.
    with patch.dict('sys.modules', {} if os.name == 'posix' else {'fcntl': Mock(spec=[])}):
        exec(raw.removesuffix(strong_worker._MAIN), space)
    if os.name == 'nt':
        # The simulated server has POSIX file modes. Keep actual exclusive writes and replacements.
        space['os'] = Mock(wraps=os, O_NOFOLLOW=0, fchmod=Mock(),
                           O_WRONLY=os.O_WRONLY, O_CREAT=os.O_CREAT, O_EXCL=os.O_EXCL)
    return space


class Entrances(unittest.TestCase):
    def test_device_keys_and_round_trip(self):
        item = strong_plan.create(ADDRESS, local.COVER)
        original = strong_plan.Set.load(item.to_dict())
        self.assertEqual(original, item)
        self.assertNotIn(item.to_dict()['seed'], repr(item))
        config, awg, ports, rules = strong_plan.render([item])
        self.assertEqual(ports, [('tcp', 443), ('udp', 443), ('udp', 51820)])
        self.assertEqual(rules['ufw'], ['allow 443/tcp', 'allow 443/udp', 'allow 51820/udp'])
        self.assertIn('pwb_strong', rules['table'])
        self.assertNotIn(server.ACCOUNT, rules['table'])
        reality, hysteria = config['listeners']
        self.assertTrue(reality['decryption'].startswith(strong_plan.HYBRID + '0s.'))
        self.assertEqual(hysteria['obfs'], 'salamander')
        self.assertEqual(len(awg['listeners']), 1)
        self.assertIn('169.254.0.0/16', awg['deny'])
        seen = set()
        for device in strong_plan.DEVICES:
            payload, qr = item.transfer(device)
            self.assertNotIn('\n', payload)
            self.assertIn('viewBox=', qr)
            nodes = formats.parse(payload).nodes
            self.assertEqual(nodes, item.nodes(device))
            self.assertFalse(seen.intersection(nodes))
            seen.update(nodes)
            a, b, c = nodes
            self.assertTrue(a.options['encryption'].startswith(strong_plan.HYBRID + '1rtt.'))
            self.assertTrue(a.options['reality-opts']['support-x25519mlkem768'])
            self.assertTrue(b.options['fingerprint'] == item.plan.fingerprint)
            self.assertTrue(b.options['password'] == hysteria['users'][device])
            self.assertIn('amnezia-wg-option', c.options)
            self.assertIn('allowed_ip=' + c.options['ip'] + '/32', awg['listeners'][0])
            self.assertNotIn(base64.b64decode(c.options['private-key']).hex(), awg['listeners'][0])
            doc = profile.build(nodes, profile.Options(strategy='fallback'), mixed_port=6789)
            group = next(row for row in doc['proxy-groups'] if row['type'] == 'fallback')
            self.assertEqual(group['proxies'], ['Reality', 'Hysteria 2', 'AmneziaWG'])
            self.assertEqual(group['empty-fallback'], 'REJECT')

    def test_legacy_is_unchanged(self):
        plan = local.plan()
        files = server.render_server(plan)
        self.assertNotIn('pwb-strong', str(files))
        self.assertNotIn('decryption', json.loads(files['config.yaml'])['listeners'][0])
        self.assertEqual(server.ports(plan), [('tcp', 443), ('udp', 443)])
        self.assertNotIn('pwb-strong', install._program().decode())
        deployed = install._files(plan)[2][1].decode()
        self.assertIn("re.match('-N pwb-[0-9a-f]{12}-', row)", deployed)
        self.assertIn("re.match('-A (INPUT|OUTPUT) .*-j pwb-[0-9a-f]{12}-', row)", deployed)
        self.assertNotIn('@prefix@', deployed)

    def test_rotate_then_finish_or_cancel(self):
        rotate = strong.parse(['rotate', ADDRESS, '--cover', local.COVER, '--port', '8443', '--awg-port', '35000'])
        before = facts([443, 51820])
        request, item, pairs = strong.prepare(rotate, before)
        self.assertEqual(before['state']['sets'], [[443, 51820]])
        self.assertEqual(pairs, [[8443, 35000], [443, 51820]])
        self.assertEqual(len(request['rules']['ufw']), 6)
        other = strong.prepare(rotate, before)[1]
        self.assertFalse(set(item.nodes('phone')).intersection(other.nodes('phone')))
        with self.assertRaisesRegex(UnblockError, 'finish_rotation_first'):
            strong.prepare(rotate, facts(*pairs))
        for action, keep in [('finish', pairs[0]), ('rollback', pairs[1])]:
            request, item, left = strong.prepare(strong.parse([action, ADDRESS]), facts(*pairs))
            self.assertEqual(left, [keep])
            self.assertIsNone(item)
            self.assertEqual(len(request['rules']['ufw']), 3)
        for number in [443, 51820, 35000, 0, 65536]:
            rotate.port = number
            with self.assertRaises(UnblockError):
                strong.prepare(rotate, before)

    def test_invalid_facts_never_enter_a_command(self):
        args = strong.parse(['remove', ADDRESS])
        for bad in [dict(facts(), target='../../'), facts([0, 22]), facts([True, 80]), facts([80, '90']),
                    facts([1, 2], [3, 4], [5, 6]), facts([1, 1]), facts(['x', 'y']), dict(facts(), state=[])]:
            with self.assertRaises(UnblockError):
                strong.prepare(args, bad)
        args = strong.parse(['install', ADDRESS, '--cover', local.COVER])
        with self.assertRaisesRegex(UnblockError, 'firewall_required'):
            strong.prepare(args, dict(facts(), limited=False))

    def test_cli_review_files_and_cancel(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'transfer'
        self.enterContext(patch.object(install, 'scan_host_key', return_value=dict(host_key=local.KEY)))
        self.enterContext(patch.object(server, 'check_cover', return_value=server.Cover(local.COVER)))
        remote = self.enterContext(patch.object(install, '_remote', new=AsyncMock(side_effect=[
            facts(), facts(), dict(applied=True)])))
        build = self.enterContext(patch.object(strong, 'build_awg', return_value=b'ELF-fixture-abc240'))
        out = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        args = ['install', ADDRESS, '--cover', local.COVER, '--out', str(folder)]
        with patch('builtins.input', side_effect=['yes', 'no']):
            self.assertEqual(strong.main(args), 0)
        self.assertEqual(remote.await_count, 1)
        self.assertFalse(folder.exists())
        build.assert_not_called()
        self.assertIn('udp/51820', out.getvalue())
        with patch('builtins.input', side_effect=['yes', 'yes']):
            self.assertEqual(strong.main(args), 0)
        apply = remote.await_args
        self.assertEqual(apply.kwargs['blob'], b'ELF-fixture-abc240')
        self.assertEqual(apply.args[1]['action'], 'install')
        self.assertFalse('ELF-fixture-abc240' in str(apply.args))
        self.assertEqual(len(list(folder.iterdir())), 4)
        for device in strong_plan.DEVICES:
            output = folder / (device + '.txt')
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            parsed = formats.parse(output.read_text())
            self.assertEqual(len(parsed.nodes), 3)
            self.assertFalse(parsed.nodes[0].options['uuid'] in out.getvalue())
            self.assertFalse(parsed.nodes[1].options['password'] in out.getvalue())
            self.assertFalse(parsed.nodes[2].options['private-key'] in out.getvalue())

    def test_units_and_firewall_are_separate(self):
        units = strong_worker.units()
        for label in ('pwb-strong', 'pwb-strong-awg'):
            unit = units[label + '@.service']
            self.assertIn('User=pwb-strong\nGroup=pwb-strong', unit)
            self.assertIn('NoNewPrivileges=yes', unit)
            self.assertNotIn('CAP_NET_ADMIN', unit)
        self.assertIn('OnCalendar=daily', units[strong_worker.TIMER])
        space = worker()
        space['tool'] = Mock(return_value=subprocess.CompletedProcess([], 0, '-N pwb-000000000000-out\n'))
        self.assertFalse(space['chain_commands']('iptables', []))

    def test_invalid_update_rejected_and_failed_start_rolls_back(self):
        space = worker()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        old, new = 'v1.0.1', 'v1.0.2'
        binary = b'new binary'
        raw = gzip.compress(binary)
        pin = dict(archive=f'mihomo-{TARGET}-{new}.gz', size=len(binary), archive_size=len(raw),
                   sha256=hashlib.sha256(binary).hexdigest(), archive_sha256=hashlib.sha256(raw).hexdigest())
        doc = dict(version=new, targets={TARGET: pin})
        row = dict(auto=True, sets=[[443, 51820]], version=old)
        self.assertIsNone(space['new_pin'](doc, new, TARGET))
        with self.assertRaisesRegex(space['Stop'], 'invalid_pin'):
            space['new_pin'](dict(doc, version='v1.2.3/../abc'), old, TARGET)
        space.update(PROGRAMS=str(folder), RECORD=str(folder / 'state'), download=Mock(return_value=raw),
                     run=Mock(), wait_ready=Mock(), check=Mock())
        active = folder / 'mihomo'
        active.write_bytes(b'old')
        def update():
            reply = io.BytesIO(json.dumps(doc).encode())
            reply.geturl = lambda: space['MANIFEST']
            with patch('urllib.request.urlopen', return_value=reply):
                space['update'](row, TARGET)
        for key in ('sha256', 'archive_sha256'):
            with patch.dict(pin, {key: '0' * 64}), self.assertRaisesRegex(space['Stop'], 'core_mismatch'):
                update()
            self.assertEqual(active.read_bytes(), b'old')
        space['wait_ready'].side_effect = [space['Stop']('start_failed'), None]
        with self.assertRaisesRegex(space['Stop'], 'start_failed'):
            update()
        self.assertEqual(active.read_bytes(), b'old')
        self.assertEqual(space['run'].call_count, 2)
        space['wait_ready'].side_effect = None
        update()
        self.assertEqual(active.read_bytes(), binary)
        self.assertEqual(json.loads((folder / 'state').read_text())['version'], new)
        self.assertFalse((folder / 'mihomo.old').exists())


@unittest.skipUnless(os.environ.get('JAVA_HOME') and shutil.which('javac'), 'needs a JDK')
class Phone(unittest.TestCase):
    def test_android_scanner_and_paste_have_the_same_node_ids_as_desktop(self):
        phone = Path(__file__).resolve().parents[3] / 'native/android-vpn'
        java = Path(os.environ['JAVA_HOME']) / 'bin'
        needs_android = re.compile(r'^import android|android\.os\.|Context context|extends Screen', re.M)
        names = [p for p in (phone / 'src').rglob('*.java') if not needs_android.search(p.read_text('utf-8'))]
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = work / 'ReadCode.java'
        source.write_text('''
import java.io.DataInputStream;
import org.proxyworkbench.vpn.qr.QrReader;
import org.proxyworkbench.vpn.servers.OpenNodes;
public class ReadCode {
    public static void main(String[] args) throws Exception {
        DataInputStream in = new DataInputStream(System.in);
        String line = in.readUTF();
        int n = in.readInt();
        byte[] image = new byte[n*n];
        in.readFully(image);
        String code = QrReader.read(image, n, n, n);
        for (String text : new String[]{line, code}) {
            OpenNodes set = OpenNodes.EMPTY.add(OpenNodes.parse(text));
            if (set.mode != OpenNodes.Mode.AUTO) throw new AssertionError();
            for (OpenNodes.Node node : set.nodes) System.out.println(node.key);
        }
    }
}''', encoding='utf-8')
        compiled = subprocess.run([java / 'javac', '-nowarn', '-encoding', 'UTF-8', '-d', work, *names,
                                   'tests/unit/state/Texts.java', source], cwd=phone, timeout=180, capture_output=True)
        self.assertEqual(compiled.returncode, 0, compiled.stderr[-900:])
        item = strong_plan.create(ADDRESS, local.COVER)
        line, svg = item.transfer('phone')
        side = int(re.search(r'viewBox="0 0 (\d+)', svg)[1])
        rows = [bytearray([255] * side) for _ in range(side)]
        for col, row, count in re.findall(r'M(\d+),(\d+)h(\d+)v1h-', svg):
            rows[int(row)][int(col):int(col) + int(count)] = bytes(int(count))
        image = b''.join(bytes(v for v in row for _ in range(5)) * 5 for row in rows)
        data = struct.pack('>H', len(line)) + line.encode() + struct.pack('>I', side * 5) + image
        result = subprocess.run([java / 'java', '-cp', work, 'ReadCode'], input=data, capture_output=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        expect = [node.key for node in item.nodes('phone')]
        self.assertTrue(result.stdout.decode().splitlines() == expect * 2)
