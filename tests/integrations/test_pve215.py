"""Destructive opt-in acceptance test for a new offline Debian CT in a disposable VM."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import unittest


DIRECTORY = Path(__file__).resolve().parents[2] / "integrations/proxmox"
PCT = "/usr/sbin/pct"
CT = "105"
EXEC = [PCT, "exec", CT, "--keep-env", "0", "--"]
PYTHON = ["/usr/bin/python3", "-I", "-B"]
ACCOUNT = [*EXEC, "/usr/sbin/runuser", "-u", "proxy-workbench", "--", *PYTHON]

# Run inside the CT as the dedicated user. Match the exact guest helper and
# arguments, pin the process with a pidfd and wait for the trial to start.
INTERRUPT = """
import hashlib, os, signal, sys, time
from pathlib import Path
base = Path('/var/lib/proxy-workbench')
a, b, helper = sys.argv[1:]
def started():
    for exe in Path('/proc').glob('[0-9]*/exe'):
        try:
            if exe.samefile(base / 'releases' / a / 'bin/python'):
                return True
        except OSError:
            continue
    return False

deadline = time.monotonic() + 25
while time.monotonic() < deadline:
    if (base / '.deploy.pending').exists():
        for proc in Path('/proc').glob('[0-9]*'):
            try:
                if proc.stat().st_uid != os.getuid():
                    continue
                fd = os.pidfd_open(int(proc.name))
                try:
                    args = (proc / 'cmdline').read_bytes().split(b'\\0')
                    if (args[:4] == [b'/usr/bin/python3', b'-I', b'-B', b'-c']
                            and args[5:] == [b'rollback-managed', a.encode(), b.encode(), b'']
                            and hashlib.sha256(args[4]).hexdigest() == helper
                            and (base / 'current').readlink() == Path('releases') / b
                            and started()):
                        signal.pidfd_send_signal(fd, signal.SIGKILL)
                        print('interrupted', proc.name)
                        raise SystemExit(0)
                finally:
                    os.close(fd)
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
    time.sleep(.025)
raise SystemExit('missed rollback trial')
"""


@unittest.skipUnless(sys.platform == "linux" and os.environ.get("PWB_NEW_OFFLINE_PVE_105") == "1",
                     "requires a disposable offline VM with pct and a fresh unprivileged CT 105")
class RealPct(unittest.TestCase):
    def cli(self, action, *options, refused=False):
        result = subprocess.run([*PYTHON, DIRECTORY / "deploy.py", action, "--ctid", CT, "--apply", *options],
                                capture_output=True, timeout=600, text=True)
        print(action, result.returncode, result.stdout.strip(), result.stderr.strip(), flush=True)
        self.assertEqual(result.returncode, int(refused))
        if refused:
            self.assertEqual(json.loads(result.stderr), {"status": "refused", "action": action})
        else:
            return json.loads(result.stdout)

    def test_deploy_recover_replay_rollback(self):
        self.assertEqual(os.geteuid(), 0)
        self.assertEqual([name for _, name in socket.if_nameindex()], ["lo"])
        config = subprocess.check_output([PCT, "config", CT, "--current", "1"], text=True).splitlines()
        self.assertIn("unprivileged: 1", config)
        self.assertIn("ostype: debian", config)
        self.assertFalse(any(line.startswith(("net", "mp", "dev", "hookscript", "lxc.", "lock:"))
                             for line in config))
        guest = subprocess.check_output([*EXEC, *PYTHON, "-c", """
import os, pwd, socket
from pathlib import Path
assert Path('/run/systemd/container').read_text().strip() == 'lxc'
assert Path('/proc/1/comm').read_text().strip() == 'systemd'
assert [name for _, name in socket.if_nameindex()] == ['lo']
for kind in ('uid', 'gid'):
    inside, outside, count = map(int, Path('/proc/self/' + kind + '_map').read_text().split())
    assert inside == 0 and outside > 0 and count == 65536
assert not os.path.lexists('/var/lib/proxy-workbench')
try:
    pwd.getpwnam('proxy-workbench')
except KeyError:
    pass
else:
    raise SystemExit(1)
print('Debian', Path('/etc/debian_version').read_text().strip(), 'systemd, unprivileged LXC, lo')
"""], text=True, timeout=30)
        print(guest.strip(), flush=True)
        pct = runpy.run_path(str(DIRECTORY / "deploy.py"))["pct"]
        probe = [*PYTHON, "-c", "import os; print(os.getenv('PWB_PVE_PROBE', 'absent'))"]
        env = {"PWB_PVE_PROBE": "synthetic", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
        self.assertEqual(subprocess.check_output([PCT, "exec", CT, "--keep-env", "1", "--", *probe],
                                                 env=env, text=True, timeout=30).strip(), "synthetic")
        previous = os.environ.get("PWB_PVE_PROBE")
        os.environ["PWB_PVE_PROBE"] = "synthetic"
        try:
            self.assertEqual(pct("exec", CT, "--", *probe), "absent")
            print("pct exec environment probe passed", flush=True)
        finally:
            if previous is None:
                del os.environ["PWB_PVE_PROBE"]
            else:
                os.environ["PWB_PVE_PROBE"] = previous
        kit = Path(os.environ["PWB_BUNDLES"])
        a, b = os.environ["PWB_RELEASE_A"], os.environ["PWB_RELEASE_B"]
        self.assertNotEqual(a, b)
        releases = [(kit / "a.zip", a), (kit / "b.zip", b)]
        for bundle, digest in releases:
            with bundle.open("rb") as stream:
                self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), digest)
        for bundle, digest in releases:
            options = ["--create-user"] if digest == a else []
            active = self.cli("deploy", "--bundle", bundle, "--sha256", digest, *options)
            self.assertTrue(active["deployed"])
            self.assertEqual(active["current"], digest)
            if digest == a:
                subprocess.run([*ACCOUNT, "-c", """
import json, time
from pathlib import Path
p = Path('/var/lib/proxy-workbench/data/exports/ranked.json')
p.parent.mkdir(exist_ok=True)
now = time.time()
p.write_text(json.dumps([dict(proxy='http://192.0.2.1:8080', reliability=1,
    min_target_reliability=1, latency_ms=100, jitter_ms=1, score=90,
    successes=3, requests=3, checked_at=now, valid_until=now + 3600, samples=[], country=None)]))
"""], check=True, timeout=30)
        self.assertEqual(self.cli("snapshot")["available"], 1)

        rollback = ("rollback", "--sha256", a, "--from-sha256", b)
        helper = hashlib.sha256((DIRECTORY / "guest.py").read_bytes()).hexdigest()
        with subprocess.Popen([*ACCOUNT, "-c", INTERRUPT, a, b, helper],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as watcher:
            try:
                self.cli(*rollback, refused=True)
            finally:
                print(watcher.communicate(timeout=35)[0], flush=True)
            self.assertEqual(watcher.returncode, 0)
        pending = self.cli("status")
        self.assertTrue(pending["recovery_pending"])
        self.assertEqual((pending["candidate"], pending["previous"]), (a, b))
        attempt = pending["recovery_id"]
        self.assertRegex(attempt, "^[a-f0-9]{32}$")
        other = f"{int(attempt, 16) ^ 1:032x}"
        recover = ("recover", "--sha256", a, "--recovery-id")
        self.cli(*recover, other, refused=True)
        for replayed in (False, True):
            recovered = self.cli(*recover, attempt)
            self.assertTrue(recovered["recovered"] and recovered["ready"])
            self.assertEqual(recovered["current"], b)
            self.assertIs(recovered["replayed"], replayed)
            pid = int(subprocess.check_output([*ACCOUNT, "-c", """
from pathlib import Path
target = Path('/var/lib/proxy-workbench/current/bin/python')
for exe in Path('/proc').glob('[0-9]*/exe'):
    try:
        if exe.samefile(target):
            print(exe.parent.name)
    except OSError:
        continue
"""], timeout=30))
            print("service PID", pid, flush=True)
            if not replayed:
                original = pid
            else:
                self.assertEqual(pid, original)
        self.assertTrue(self.cli(*rollback)["rolled_back"])
        self.cli(*recover, attempt, refused=True)
        status = self.cli("status")
        self.assertEqual(status, dict(status="active", ready=True, current=a, previous=b, enabled=True))
        snapshot = self.cli("snapshot")
        self.assertEqual((snapshot["available"], snapshot["depth"]), (1, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
