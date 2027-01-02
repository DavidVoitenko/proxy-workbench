"""Owner HTTP through a real worker and SOCKS listener with simulated Windows APIs."""

import asyncio
import base64
import json
import os
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack, nullcontext
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.base import paths
from proxy_workbench.vpn.ssh import port as ssh_port
from proxy_workbench.vpn.ssh import port_desktop_windows as transport
from proxy_workbench.vpn.ssh import port_panel as panel
from proxy_workbench.vpn.ssh import port_windows as win
from tests.desktop import test_ssh_panel183 as posix
from tests.support.offline_guard import offline_network


def _available(fd):
    return 2048 if select.select([fd], [], [], 0)[0] else 0


def _windows(root):
    # Synthetic local files. Reuse the production pin format, SSH command
    # builder, file stamps and per-connection subprocess cleanup.
    session = object.__new__(win._Session)
    session.kernel = object()
    session.exe = PureWindowsPath(r"C:\Windows\System32\OpenSSH\ssh.exe")
    session.profile_root = lambda: root
    session.current = lambda: not (root / "revoked").exists()

    def directory(path):
        if path.name == "shared" or path.is_symlink() or not path.is_dir():
            raise ssh_port.VpnError("private_directory_required")
        return ssh_port.wireguard_nm._stamp(path.lstat())

    def read(raw, *, private):
        path = Path(raw)
        assert private == (path.name != "host.pub")
        return path.read_bytes(), ssh_port.wireguard_nm._stamp(path.lstat())

    session.directory = directory
    session.read = read
    return nullcontext(session)


def _worker(home, cause):
    from httpcore._backends.anyio import AnyIOStream

    root = Path(home) / ".proxy-workbench-ssh"
    jobs = []

    def own(kernel):
        if cause == "job":
            raise ssh_port.VpnError("ssh_unavailable")
        jobs.append(os.getpid())

    async def tls(self, ssl_context, server_hostname, timeout):
        assert ssl_context.check_hostname and server_hostname == "files.example.test"
        return self

    async def connect(self, command):
        assert jobs == [os.getpid()]
        assert command[-3:] == ["-W", "93.184.216.35:443", "93.184.216.34"]
        assert "StrictHostKeyChecking=yes" in command
        script = """
import sys
stream = sys.stdin.buffer
if stream.readline() == b'GET / HTTP/1.1\\r\\n':
    while stream.readline() not in (b'\\r\\n', b''):
        pass
    sys.stdout.buffer.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 7\\r\\n\\r\\nprivate')
    sys.stdout.buffer.flush()
    stream.read()
"""
        return await asyncio.create_subprocess_exec(
            sys.executable, "-c", script, stdin=subprocess.PIPE, stdout=subprocess.PIPE
        )

    if cause == "changed":
        (root / "files" / "profile.json").write_text("{}")
    panel.sys = SimpleNamespace(platform="win32")
    win.session = lambda: _windows(root)
    win._path = lambda raw: PureWindowsPath("C:/Keys") / Path(raw).name
    win._own_children = own
    win._Session.connect = connect
    AnyIOStream.start_tls = tls
    if os.name != "nt":
        transport._available = _available
    # The windowed executable may have no Python standard streams.
    with patch.multiple(sys, stdin=None, stdout=None), offline_network():
        return __main__.main(sys.argv[3:])


class WindowsDesktop(unittest.TestCase):
    # Exercise the same owner request, redaction checks and JS flow as POSIX.
    request = posix.Desktop.request
    review = posix.Desktop.review
    controls = posix.Desktop.controls

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / ".proxy-workbench-ssh"
        self.folder = self.root / "files"
        self.folder.mkdir(parents=True)
        self.spec = {
            "server": "93.184.216.34",
            "ssh_port": 2222,
            "user": "test",
            "seconds": 60,
            "allow": "files.example.test=93.184.216.35:443",
        }
        self.profile = self.folder / "profile.json"
        self.profile.write_text(json.dumps(self.spec))
        self.key = self.folder / "host.pub"
        self.key.write_bytes(
            b"[93.184.216.34]:2222 ssh-ed25519 "
            + base64.b64encode(ssh_port._PREFIX + bytes(32))
        )
        self.identity = self.folder / "identity"
        self.identity.write_bytes(
            b"-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----"
        )
        self.app = SimpleNamespace(
            mutex=threading.RLock(),
            data=self.home,
            _gui_port=12345,
            token="owner",
            vpn_preview=None,
            gateway=None,
        )
        self.server = SimpleNamespace(
            server_port=12345, server_address=("127.0.0.1", 12345), app=self.app
        )
        self.host = SimpleNamespace(
            platform="win32",
            _quitting=False,
            _quit_lock=threading.Lock(),
            _open_on_ready=False,
            _defer_gateway=False,
            observer=None,
            updater=None,
            instance=None,
            tray=None,
            layout=None,
        )
        for module in (desktop, gui, panel):
            self.enterContext(
                patch.object(module, "sys", Mock(wraps=sys, platform="win32"))
            )
        with (
            patch.object(desktop, "journal"),
            patch.object(desktop, "frozen", return_value=False),
        ):
            desktop.DesktopHost.adopt(self.host, self.server)
        self.panel = self.app._ssh_port
        self.addCleanup(self.panel.close)
        self.enterContext(
            patch.object(win, "session", side_effect=lambda: _windows(self.root))
        )
        self.job = self.enterContext(patch.object(win, "_own_children"))
        self.cause = ""
        self.command = self.enterContext(
            patch.object(
                paths,
                "worker_command",
                side_effect=lambda *args: [
                    sys.executable,
                    "-m",
                    "tests.vpn.ssh.test_sshdesktop198",
                    str(self.home),
                    self.cause,
                    *args,
                ],
            )
        )
        spawn = subprocess.Popen

        def launch(command, **kwargs):
            self.assertTrue(kwargs["close_fds"])
            self.assertEqual(kwargs["creationflags"], 0x08000000)
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            if os.name != "nt":
                kwargs.pop("creationflags")
            return spawn(command, **kwargs)

        if os.name != "nt":
            self.enterContext(patch.object(transport, "_available", _available))
        self.enterContext(
            patch.object(
                transport,
                "subprocess",
                Mock(
                    wraps=subprocess,
                    Popen=launch,
                    PIPE=subprocess.PIPE,
                    DEVNULL=subprocess.DEVNULL,
                ),
            )
        )
        self.preview = {"action": "preview", "profile": "files"}
        self.transcript = []

    def test_owner_review_launch_https_status_and_stop(self):
        self.assertIn('src="/ssh-port.js"', self.request())
        self.assertFalse(hasattr(self.app, "_wireguard_port"))
        self.assertTrue(self.request({"action": "status"})["windows"])
        self.assertEqual(self.request({"action": "list"})["profiles"], ["files"])
        approval = self.review()
        self.command.assert_not_called()
        row = self.request(approval)
        self.assertEqual(row.get("state"), "listening", row)
        self.command.assert_called_once_with("--ssh-desktop")
        self.job.assert_not_called()
        self.assertRegex(row["password"], r"^[A-Za-z0-9_-]{32}$")
        child = self.panel.child
        with socket.create_connection(("127.0.0.1", row["port"]), timeout=3) as sock:
            sock.sendall(b"\x05\x01\x02\x01\x09workbench\x03bad")
            with sock.makefile("rb") as reply:
                self.assertEqual(reply.read(4), b"\x05\x02\x01\x01")
        check = self.request({"action": "check", "session": row["session"]})
        self.assertEqual(check["https"], {"result": "checking"})
        deadline = time.monotonic() + 6
        while check["https"]["result"] == "checking" and time.monotonic() < deadline:
            time.sleep(0.1)
            check = self.request({"action": "status"})
        self.assertEqual(check["https"]["result"], "passed", check)
        self.assertEqual(self.request({"action": "status"})["session"], row["session"])
        self.assertEqual(
            self.request({"action": "stop", "session": row["session"]})["state"],
            "closed",
        )
        self.assertEqual(child.process.poll(), 0)
        self.assertNotIn(row["password"], json.dumps(self.transcript[4:]))
        if shutil.which("node"):
            self.controls()

    def test_no_launch_without_matching_owner_profile_and_approval(self):
        self.request(self.preview, status=403, token="other")
        self.request(self.preview, status=403, origin="https://other.example")
        self.server.server_address = ("0.0.0.0", 12345)
        self.request(self.preview, status=404)
        self.server.server_address = ("127.0.0.1", 12345)
        (self.root / "shared").mkdir()
        self.assertEqual(self.request({"action": "list"})["profiles"], ["files"])
        for name in (
            "shared",
            "../files",
            "FILES",
            "files:stream",
            str(self.folder),
            None,
        ):
            self.assertFalse(self.request(dict(self.preview, profile=name))["ok"])
        for change in ({"confirm": 1}, {"confirmation": "wrong"}, {"identity": "key"}):
            approval = self.review()
            self.assertFalse(self.request(dict(approval, **change))["ok"])
            self.assertFalse(self.request(approval)["ok"])
        approval = self.review()
        self.app.gateway = SimpleNamespace(lan=True)
        self.assertFalse(self.request(approval)["ok"])
        self.app.gateway = None
        approval = self.review()
        self.profile.write_text(json.dumps(dict(self.spec, allow="93.184.216.36:443")))
        self.assertFalse(self.request(approval)["ok"])
        self.key.write_bytes(self.key.read_bytes().split(b" ", 1)[1])
        self.assertFalse(self.request(self.preview)["ok"])
        with patch.object(
            win, "session", side_effect=ssh_port.VpnError("ordinary_user_required")
        ):
            self.assertFalse(self.request({"action": "list"})["ok"])
        self.command.assert_not_called()
        self.job.assert_not_called()

    def test_worker_denial_does_not_leave_a_session(self):
        for self.cause in ("job", "changed"):
            result = self.request(self.review())
            self.assertFalse(result["ok"])
            self.assertNotIn("password", result)
            self.assertIsNone(self.panel.child)
            self.assertIsNone(self.panel.session)
        self.job.assert_not_called()

    def test_owner_loss_or_revocation_ends_child(self):
        for cause in ("pipe", "gateway", "files"):
            row = self.request(self.review())
            self.assertEqual(row.get("state"), "listening", row)
            child = self.panel.child
            if cause == "pipe":
                child.owner.close()
            elif cause == "gateway":
                self.app._host_vpn_generation = 1
            else:
                (self.root / "revoked").touch()
            child.process.wait(5)
            self.request({"action": "status"})
            self.assertIsNone(self.panel.child)
            self.assertIsNone(self.panel.session)


class WindowsPermissions(unittest.TestCase):
    def test_profile_directory_pins_names_and_requires_owner_only_access(self):
        session = object.__new__(win._Session)
        session.kernel = kernel = Mock()
        session.advapi = object()
        session.sid = sid = "S-1-5-21-1-2-3-1234"
        session.private = win._private
        session.files = []
        session.stack = self.enterContext(ExitStack())
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        target = root / "files"
        target.mkdir()
        session.identity = target / "identity"
        self.enterContext(patch.object(win, "_path", side_effect=lambda raw: raw))
        kernel.CreateFileW.return_value = 19
        kernel.GetDriveTypeW.return_value = 3
        kernel.GetFileAttributesW.return_value = 0
        descriptor = self.enterContext(
            patch.object(win, "_descriptor", return_value=f"O:{sid}D:P(A;;FA;;;{sid})")
        )
        session.directory(target)
        path, access, sharing, _, _, flags, _ = kernel.CreateFileW.call_args.args
        self.assertEqual(path, str(target))
        self.assertTrue(access & 0x20000)  # READ_CONTROL
        self.assertFalse(sharing & 4)  # deny rename/delete
        self.assertEqual(flags, 0x02200000)  # open directory and reparse point itself
        self.assertTrue(session.current())
        descriptor.return_value += "(A;;FR;;;WD)"
        self.assertFalse(session.current())
        with self.assertRaises(ssh_port.VpnError):
            session.directory(target)
        descriptor.reset_mock()
        kernel.GetFileAttributesW.return_value = stat.FILE_ATTRIBUTE_REPARSE_POINT
        with self.assertRaises(ssh_port.VpnError):
            session.directory(target)
        descriptor.assert_not_called()
        kernel.CreateFileW.reset_mock()
        kernel.GetDriveTypeW.return_value = 4
        with self.assertRaises(ssh_port.VpnError):
            session.directory(target)
        kernel.CreateFileW.assert_not_called()
        session.stack.close()
        kernel.CloseHandle.assert_called()

    def test_profile_uses_os_account_instead_of_portable_home(self):
        session = object.__new__(win._Session)
        session.advapi = Mock()
        session.kernel = Mock()
        userenv = Mock()

        def resolve(token, home, size):
            home.value = r"C:\Users\Ava"
            return True

        userenv.GetUserProfileDirectoryW.side_effect = resolve
        with (
            patch.object(win.c, "WinDLL", create=True, return_value=userenv),
            patch.object(win, "Path", PureWindowsPath),
            patch.dict(os.environ, {"USERPROFILE": r"D:\other"}),
        ):
            self.assertEqual(
                session.profile_root(),
                PureWindowsPath(r"C:\Users\Ava\.proxy-workbench-ssh"),
            )
            userenv.GetUserProfileDirectoryW.side_effect = None
            userenv.GetUserProfileDirectoryW.return_value = False
            with self.assertRaises(ssh_port.VpnError):
                session.profile_root()
        self.assertEqual(session.kernel.CloseHandle.call_count, 2)


if __name__ == "__main__":
    raise SystemExit(_worker(sys.argv[1], sys.argv[2]))
