"""Opt-in offline acceptance of app profiles with the pinned Mihomo releases."""
import argparse
import gzip
import io
import json
from pathlib import Path
import secrets
import stat
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench import vpn_app_routes, vpn_distribution
from proxy_workbench.vpn_exits import Source, VpnError, parse_exit
from tests.offline_guard import offline_network
from vpn_core_lab import PROFILE


def _profile(scheme='http', credentials=False):
    owner = parse_exit(f'{scheme}://fixture:test-only@127.0.0.1:19881', source=Source.OWNER_APPROVED)
    profile = vpn_app_routes.render(
        [owner], ['busybox-exit', 'Example App', 'test_tool++'], blocked_apps=['busybox-blocked'],
        direct_apps=['busybox-direct'], confirm_direct=True,
        include_credentials=credentials, confirm=credentials)
    return profile.to_bytes(), 'exit-' + owner.id


def _preflight(directory, archive):
    data = directory / 'data'
    vpn_distribution.install(data, archive=archive)
    env = {key: str(directory) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
    count = 0
    for scheme in ('http', 'https', 'socks5', 'socks5h'):
        for credentials in (False, True):
            raw, _ = _profile(scheme, credentials)
            binary, _, version = vpn_distribution.resolve_pinned(data)
            command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory), '-p', PROFILE,
                       binary, '-t', '-d', directory, '-f', '-']
            check = subprocess.run(command, input=raw, env=env, cwd=directory, timeout=15, umask=0o077,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if check.returncode:
                raise VpnError('preflight_failed')
            count += 1
    return dict(version=version, macos_profiles_checked=count)


# PID 1 only in a NIC-less disposable guest. All four clients run copies of
# the same nc applet. Check both the per-request rule and the actual reply.
_INIT = br'''#!/bin/sh
[ "$$" = 1 ] && [ -x /run/pwb/core ] || exit 64
export PATH=/usr/bin:/usr/sbin:/bin:/sbin HOME=/run/pwb LC_ALL=C
umask 077
cd /run/pwb || exit 1
/bin/busybox --install -s >/dev/null 2>&1
fail() { echo "APP-FAILED $1"; poweroff -f; exit 1; }
mount -t proc proc /proc && mount -t sysfs sys /sys && mount -t devtmpfs dev /dev || fail mounts
[ "$(ls /sys/class/net)" = lo ] && ip link set lo up || fail isolation
modprobe loop && modprobe squashfs && mkdir /mod && mount -t squashfs -o ro,loop modloop /mod || fail modules
for module in inet_diag tcp_diag; do
    [ -d "/sys/module/$module" ] || insmod /mod/modules/"$(uname -r)"/kernel/net/ipv4/"$module".ko* || fail diag
done
./core -t -d "$HOME" -f profile.json >private.log 2>&1 || fail preflight
./core -d "$HOME" -f runtime.json >private.log 2>&1 &
pid=$!
reply() {
    cr=$(printf '\r')
    while IFS= read -r line; do
        [ "$line" = "$cr" ] || continue
        if [ "$1" = P ]; then
            printf 'HTTP/1.1 200 Connection established\r\n\r\n'
            while IFS= read -r line; do [ "$line" != "$cr" ] || break; done
        fi
        printf 'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\n%s' "$1"
        return
    done
}
serve() {
    mkfifo "$1" || fail fifo
    nc -n -l -w 20 -s 127.0.0.1 -p "$2" <"$1" | reply "$1" >"$1"
}
serve P 19881 &
proxy=$!
serve D 19882 &
direct=$!
for i in $(seq 1 200); do
    [ "$(grep -Ec ' 0100007F:4DA[89A] +00000000:0000 +0A ' /proc/net/tcp)" = 3 ] && break
    [ "$i" -lt 200 ] || fail listeners
    sleep .05
done
printf 'GET http://127.0.0.1:19882/fixture HTTP/1.1\r\nHost: 127.0.0.1:19882\r\nConnection: close\r\n\r\n' >request
check() {
    cp /bin/busybox "./busybox-$1" || fail copy
    first=$(wc -l <private.log)
    # Keep stdin open during the lookup. A half-closed socket may lose its owner.
    (cat request; sleep 1) | timeout 6 "./busybox-$1" nc -n -w 3 127.0.0.1 19880 >response || fail "client-$1"
    tail -n "+$((first+1))" private.log | grep -F '[TCP]' >verdict
    [ "$(wc -l <verdict)" = 1 ] && grep -Fq -- "--> 127.0.0.1:19882 match $2\"" verdict || fail "rule-$1"
    if [ "$3" = reject ]; then
        grep -q '^HTTP/1.1 502 ' response || fail reject
    else
        grep -q '^HTTP/1.1 200 ' response && [ "$(tail -c1 response)" = "$3" ] || fail delivery
    fi
    echo "APP-RESULT $1 $3"
}
check blocked 'ProcessName(busybox-blocked) using REJECT' reject
check unknown 'Match using REJECT' reject
check exit "ProcessName(busybox-exit) using $(cat tag)" P
check direct 'ProcessName(busybox-direct) using DIRECT' D
wait "$proxy" && wait "$direct" || fail responders
kill "$pid" && wait "$pid" || fail cleanup
[ "$(ls /sys/class/net)" = lo ] || fail network
echo "VERIFIED $(cat nonce)"
poweroff -f
'''


def _guest_files():
    raw, tag = _profile()
    runtime = json.loads(raw)
    runtime.update({'port': 19880, 'bind-address': '127.0.0.1', 'log-level': 'info',
                    'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False})
    return {'run/pwb/profile.json': raw, 'run/pwb/runtime.json': json.dumps(runtime).encode(),
            'run/pwb/tag': tag.encode()}


def _verify_receipt(result, nonce):
    lines = [line for line in result.stdout.splitlines() if line.startswith((b'APP-', b'VERIFIED '))]
    if result.returncode or lines != [
        b'APP-RESULT blocked reject', b'APP-RESULT unknown reject', b'APP-RESULT exit P',
        b'APP-RESULT direct D', b'VERIFIED ' + nonce,
    ]:
        raise VpnError('guest_check_failed')


def _guest(directory, boot, archive):
    from vm_lab import prepare

    kernel, base, modules = [prepare.local(boot / n, prepare.PINS[n])
                             for n in ('vmlinuz-virt', 'initramfs-virt', 'modloop-virt')]
    start, size = struct.unpack_from('<II', kernel, 8)
    image = prepare.verified(gzip.decompress(kernel[start:start + size]), prepare.PINS['Image'])
    pin = next(iter(vpn_distribution._pins('linux-arm64').values()))
    with vpn_distribution._local_archive(archive, pin) as packed, io.BytesIO() as unpacked:
        vpn_distribution._unpack(packed, pin, unpacked)
        core = unpacked.getvalue()
    nonce = secrets.token_hex(16).encode()
    files = {**_guest_files(), 'init': _INIT, 'run/pwb/core': core, 'run/pwb/modloop': modules,
             'run/pwb/nonce': nonce}
    (directory / 'Image').write_bytes(image)
    (directory / 'tests.cpio.gz').write_bytes(prepare.build(base, files))
    launcher = directory / 'IsolatedLinux'
    subprocess.run(['/bin/sh', prepare.HERE / 'build.sh', launcher], check=True, timeout=300,
                   stdin=subprocess.DEVNULL, capture_output=True)
    result = subprocess.run([launcher, '--kernel', directory / 'Image', '--initramfs',
                             directory / 'tests.cpio.gz', '--timeout', '45'],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=55)
    _verify_receipt(result, nonce)
    return dict(platform='linux-arm64', network='loopback', tun=False, dns=False,
                process_name=['exit', 'direct', 'reject'], unmatched='reject')


def run(archive, *, boot=None, linux_archive=None):
    if (boot is None) != (linux_archive is None):
        raise VpnError('incomplete_guest_inputs')
    if sys.platform != 'darwin' or not Path('/usr/bin/sandbox-exec').exists():
        raise VpnError('sandbox_unavailable')
    with tempfile.TemporaryDirectory(prefix='pwb-apps-') as name, offline_network() as problems:
        directory = Path(name).resolve()
        if stat.S_IMODE(directory.stat().st_mode) != 0o700:
            raise VpnError('private_directory_required')
        result = _preflight(directory, archive)
        if boot is not None:
            result['guest'] = _guest(directory, boot, linux_archive)
        if problems:
            raise VpnError('unexpected_traffic')
        return dict(ok=True, **result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, required=True, help='Pinned local macOS archive.')
    parser.add_argument('--boot', type=Path, help='Local Alpine Virt boot inputs for the optional Linux guest.')
    parser.add_argument('--linux-archive', type=Path, help='Pinned local Linux ARM64 archive for the guest.')
    try:
        result = run(**vars(parser.parse_args(argv)))
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, subprocess.SubprocessError):
        result = dict(ok=False, code='lab_failed')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
