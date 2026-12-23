"""Offline administrator handoff. No installation, privilege request or launch."""

from __future__ import annotations

import hashlib
import hmac
import os
import plistlib
import re
import sys
from pathlib import Path

from proxy_workbench.base import local_files as corporate_bundle
from ..devices import bundle as device_bundle
from .. import core as vpn_core, distribution as vpn_distribution
from ..exits import VpnError
from ..clients.profile_review import approved_default

LABEL = "org.proxyworkbench.personal-tun"
BASE = Path("/Library/PrivilegedHelperTools/ProxyWorkbench")
IPV6_PROFILE = {
    "ipv6_tcp": "via_approved_https",
    "direct_ipv6": False,
    "udp": "blocked_except_intercepted_dns",
}


def _launchd():
    """Only the fixed, separately signed helper can run. No startup or keepalive."""
    program = (BASE / "vpn-helper").as_posix()
    return plistlib.dumps(
        {
            "Label": LABEL,
            "Program": program,
            "ProgramArguments": [program, "macos-service"],
            "UserName": "root",
            "GroupName": "wheel",
            "WorkingDirectory": BASE.as_posix(),
            "Umask": 0o077,
            "RunAtLoad": False,
            "KeepAlive": False,
            "HardResourceLimits": {"Core": 0},
            "SoftResourceLimits": {"Core": 0},
            "StandardInPath": "/dev/null",
            "StandardOutPath": "/dev/null",
            "StandardErrorPath": "/dev/null",
        },
        fmt=plistlib.FMT_XML,
        sort_keys=True,
    )


def plan(profile, output, data, *, confirm_owner, confirm=None, confirm_ipv6=False):
    if sys.platform != "darwin" or os.getuid() != os.geteuid() or os.geteuid() == 0:
        raise VpnError("ordinary_macos_user_required")
    if confirm_owner is not True:
        raise VpnError("confirmation_required")
    source = corporate_bundle.local_path(profile)
    directory = corporate_bundle.local_path(output)
    if os.path.lexists(directory):
        raise VpnError("output_exists")
    parent = directory.parent.lstat()
    vpn_distribution._safe(parent, directory=True)
    raw = device_bundle._read(source, 65536)
    exit_, resolver = approved_default(raw, target="macos", ipv6_tcp=confirm_ipv6)
    path, pin, version = vpn_distribution.resolve_pinned(data)
    engine = vpn_core.Mihomo(path, pin, expected_version=version)
    status = engine.check(
        [exit_], default_resolver=resolver, target="macos",
        ipv6_tcp=confirm_ipv6, reviewed_default=raw if confirm_ipv6 else None,
    )
    if status is not vpn_core.CheckStatus.OK:
        raise VpnError(status.code)
    # The input profile is the only file containing credentials. Do not copy
    # it to the review folder. The administrator checks it before installation.
    files = {
        LABEL + ".plist": _launchd(),
        "default.sha256": (hashlib.sha256(raw).hexdigest() + "\n").encode("ascii"),
    }
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in files.items()}
    review = {
        "ok": True,
        "installed": False,
        "started": False,
        "core": version,
        "core_sha256": pin,
        "target": vpn_distribution._target(),
        "profile_check": "syntax_only",
        "signed_helper_required": True,
        "firewall_verified": False,
        "sha256": hashes,
    }
    if review['target'] == 'darwin-amd64' and path.name == f'mihomo-darwin-amd64-compatible-{version}':
        review['cpu'] = 'compatible'
    if confirm_ipv6:
        review.update(IPV6_PROFILE)
    digest = hashlib.sha256(b"proxy-workbench/mac-service/v1")
    for value in (
        os.fsencode(source),
        os.fsencode(directory),
        os.fsencode(path),
        bytes.fromhex(pin),
        version.encode("ascii"),
        raw,
        *files.values(),
    ):
        digest.update(hashlib.sha256(value).digest())
    if confirm is None:
        return dict(review, written=False, confirmation=digest.hexdigest())
    if (
        type(confirm) is not str
        or not re.fullmatch("[a-f0-9]{64}", confirm)
        or not hmac.compare_digest(confirm, digest.hexdigest())
    ):
        raise VpnError("plan_changed")

    def check():
        if vpn_distribution.resolve_pinned(data) != (
            path,
            pin,
            version,
        ) or not hmac.compare_digest(raw, device_bundle._read(source, 65536)):
            raise VpnError("plan_changed")

    device_bundle._publish(directory, parent, files, check)
    return dict(review, written=True)
