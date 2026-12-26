"""Check public VPN Gate relays twice in disposable Linux containers on GitHub Actions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
from itertools import islice, zip_longest
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

from fresh_servers import fresh_quality, left_out, speed_class, valid_country  # noqa: E402
from proxy_workbench.network.line_check import SPEED  # noqa: E402
from proxy_workbench.unblock.nodes.proxy_check import TEST_URL, TRACE_URL  # noqa: E402
from proxy_workbench.unblock.sharing import builtin_profile as profile  # noqa: E402
from proxy_workbench.unblock.sharing.iphone_profiles import _atomic_write_bytes  # noqa: E402

SOURCE = 'https://www.vpngate.net/api/iphone/'
TRACE_ALTERNATE = 'https://www.cloudflare.com/cdn-cgi/trace'
PROFILE = 'iphone-builtin.mobileconfig'
MAX_SOURCE = 4 * 1024 * 1024
MAX_CANDIDATES = 100
WORKERS = 4
RECHECK_WAIT = 60
HEADER = ('#HostName,IP,Score,Ping,Speed,CountryLong,CountryShort,NumVpnSessions,Uptime,'
          'TotalUsers,TotalTraffic,LogType,Operator,Message,OpenVPN_ConfigData_Base64')
RESTRICTED = re.compile(r'academic|research only|\bonly\b|restrict|commercial|private use|do not use', re.I)


def interleave(rows, country):
    groups = defaultdict(list)
    for row in rows:
        groups[country(row)].append(row)
    return [row for batch in zip_longest(*groups.values()) for row in batch if row is not None]


def candidates(body: bytes, excluded: frozenset[str]) -> list[str]:
    """The iPhone feed does not have an L2TP flag. Only the tunnel can confirm support."""
    if type(body) is not bytes or not 0 < len(body) <= MAX_SOURCE or body.count(b'\n') > 1024:
        raise ValueError('bad source size')
    text = body.decode('utf-8-sig').replace('\r\n', '\n')
    if '\r' in text:
        raise ValueError('bad source line endings')
    lines = text.rstrip('\n').split('\n')
    if lines[:2] != ['*vpn_servers', HEADER] or lines[-1] != '*':
        raise ValueError('unexpected VPN Gate response')
    places = {}
    restricted = set()
    for line in lines[2:-1]:
        if not 0 < len(line) <= 65536 or '\0' in line:
            continue
        try:
            row = next(csv.reader([line], strict=True))
        except csv.Error:
            continue
        if len(row) != 15:
            continue
        host, ip = row[:2]
        if not profile.public_ipv4(ip):
            continue
        if RESTRICTED.search(' '.join(row[12:14])) or left_out.wanted_out([ip, host + '.opengw.net'], excluded):
            restricted.add(ip)
            continue
        code = valid_country(row[6])
        if code and re.fullmatch('[a-zA-Z0-9-]{1,63}', host):
            places.setdefault(ip, code)
    for ip in restricted:
        places.pop(ip, None)
    return interleave(places, places.get)[:MAX_CANDIDATES]


def fetch(url, limit):
    # No redirect, retry, or second download of the list in the recheck.
    data = subprocess.run(['curl', '-4fsS', '--max-time', '25', '--max-filesize', str(limit),
                           '--write-out', '%{response_code}', url],
                          check=True, stdout=subprocess.PIPE, timeout=30).stdout
    if data[-3:] != b'200' or not 3 < len(data) <= limit + 3:
        raise ValueError('incomplete download')
    return data[:-3]


# Executed only by the disposable container. No host paths, credentials or Docker socket.
# Bind every site check to PPP and allow only the VPN transport over eth0.
TUNNEL = r"""
umask 077
ulimit -f 2048
peer="$1"
gateway=$(ip -4 route show default | awk 'NR==1 {print $3}')
ip route add "$peer/32" via "$gateway" dev eth0
iptables -A OUTPUT -o eth0 -d "$peer" -p udp -m multiport --dports 500,4500 -j ACCEPT || exit 11
iptables -A OUTPUT -o eth0 -d "$peer" -p udp --dport 1701 -m policy --dir out --pol ipsec -j ACCEPT || exit 11
iptables -A OUTPUT -o eth0 -j DROP || exit 11
cat >/etc/ipsec.conf <<EOF
config setup
    uniqueids=no
conn gate
    keyexchange=ikev1
    authby=secret
    type=transport
    left=%defaultroute
    leftprotoport=17/1701
    right=$peer
    rightid=%any
    rightprotoport=17/1701
    forceencaps=yes
    ike=aes256-sha1-modp2048,aes128-sha1-modp2048,aes256-sha1-modp1024,aes128-sha1-modp1024!
    esp=aes256-sha1,aes128-sha1!
    keyingtries=1
    auto=add
EOF
echo ': PSK "vpn"' >/etc/ipsec.secrets
mkdir -p /run/xl2tpd
cat >/etc/xl2tpd/xl2tpd.conf <<EOF
[global]
port = 1701
[lac gate]
lns = $peer
pppoptfile = /etc/ppp/gate
autodial = yes
redial = no
EOF
cat >/etc/ppp/gate <<EOF
logfile /tmp/ppp
name vpn
password vpn
noauth
refuse-eap
refuse-pap
refuse-chap
refuse-mschap
noipv6
noccp
nodefaultroute
noipdefault
ipcp-accept-local
ipcp-accept-remote
mtu 1300
mru 1300
EOF
ipsec start >/dev/null 2>&1 || exit 10
for i in $(seq 1 30); do
    if ipsec status gate 2>/dev/null | grep -q gate; then break; fi
    sleep .1
done
# Refuse plaintext L2TP, even if the security association drops.
iptables -A OUTPUT -p udp --dport 1701 -m policy --dir out --pol none -j DROP || exit 11
iptables -A INPUT -p udp --dport 1701 -m policy --dir in --pol none -j DROP || exit 11
timeout 12 ipsec up gate >/tmp/ike 2>&1 || {
    grep -qi 'NO_PROPOSAL_CHOSEN' /tmp/ike && exit 13
    grep -qi 'received packet' /tmp/ike && exit 14
    exit 12
}
# IKE can finish before the transport policy appears in the status output.
for i in $(seq 1 20); do
    if ipsec status gate | grep -q INSTALLED; then break; fi
    [ "$i" -lt 20 ] || exit 15
    sleep .1
done
xl2tpd -D >/tmp/l2tp 2>&1 &
daemon=$!
for i in $(seq 1 105); do
    kill -0 "$daemon" 2>/dev/null || exit 16
    if ip -4 addr show dev ppp0 2>/dev/null | grep -q 'inet '; then break; fi
    sleep .2
done
ip -4 addr show dev ppp0 2>/dev/null | grep -q 'inet ' || {
    # Report only the failed stage, never peer messages or the PPP log.
    if [ -f /tmp/ppp ]; then
        grep -qiE 'LCP: timeout|LCP terminated|Modem hangup' /tmp/ppp && exit 22
        grep -qiE 'authentication failed|refused to authenticate|no suitable secret' /tmp/ppp && exit 23
        grep -qiE 'IPCP:|authentication succeeded|remote IP address' /tmp/ppp && exit 24
        grep -q 'Connect: ppp' /tmp/ppp && exit 25
    fi
    grep -q 'Call established' /tmp/l2tp && exit 18
    exit 17
}
ip route replace default dev ppp0
printf 'nameserver 1.1.1.1\nnameserver 8.8.8.8\noptions timeout:2 attempts:1\n' >/etc/resolv.conf
get() {
    limit="$1" out="$2" url="$3"
    shift 3
    curl -4fs --interface 'if!ppp0' --max-time 6 --max-filesize "$limit" -A WorkbenchVPN \
         -o "$out" -w '%{response_code} %{size_download} %{time_total} %{speed_download}\n' "$@" "$url"
}
get 1024 /tmp/test "$2" || exit 19
trace=$(get 4096 /tmp/trace "$3") || {
    # As in the desktop app, try the other endpoint if the first is unreachable.
    case "$?" in
        6|7|28) trace=$(get 4096 /tmp/trace "$6") || exit 20 ;;
        *) exit 20 ;;
    esac
}
echo "$trace"
# Match the seed engine's bounded sample and its alternate range source.
measure() {
    rc=0
    sample=$(get 512000 /dev/null "$@") || rc=$?
    # A curl timeout may still have yielded enough data to measure.
    case "$rc $sample" in
        "0 200 "*|"0 206 "*|"28 200 "*|"28 206 "*) ;;
        *) return 1 ;;
    esac
    set -- $sample
    [ "$#" = 4 ] && [ "$2" -ge 32768 ] && [ "$2" -le 512000 ] || return 1
    echo "$sample"
}
measure "$4" || measure "$5" --range 0-511999 || exit 21
cat /tmp/trace
"""
STAGES = {10: 'starter', 11: 'policy', 12: 'no-ike', 13: 'proposal', 14: 'handshake', 15: 'ipsec',
          16: 'xl2tpd', 17: 'l2tp', 18: 'ppp', 19: 'site', 20: 'trace', 21: 'speed',
          22: 'link-lost', 23: 'login', 24: 'ipcp', 25: 'lcp', 124: 'timeout'}


@dataclass(frozen=True)
class Result:
    address: str
    country: str
    delay_ms: int
    kbps: int


def exit_info(trace: str):
    fields = {}
    for line in trace.splitlines():
        key, _, value = line.partition('=')
        if key in fields:
            raise ValueError('duplicate trace field')
        fields[key] = value
    ip = fresh_quality.valid_global_exit_ip(fields.get('ip'))
    code = valid_country(fields.get('loc'))
    if not profile.public_ipv4(ip) or not code or fields.get('warp') != 'off':
        raise ValueError('unknown exit')
    return ip, code


def measurement(address, output, direct, excluded):
    if len(output) > 5000:
        raise ValueError('oversize probe')
    site, trace, speed, body = output.decode('ascii').split('\n', 3)
    status, size, seconds, _ = site.split()
    if status != '204' or size != '0' or not 0 < float(seconds) <= 6:
        raise ValueError('unexpected site response')
    if not trace.startswith('200 '):
        raise ValueError('missing trace')
    ip, country = exit_info(body)
    if ip == direct or left_out.wanted_out([ip], excluded):
        raise ValueError('bad exit')
    status, size, _, rate = speed.split()
    if status not in ('200', '206') or not 32768 <= int(size) <= 512000 or not 0 < float(rate) <= 10**10:
        raise ValueError('bad speed sample')
    return Result(address, country, max(1, round(float(seconds) * 1000)), max(1, round(float(rate) * .008)))


def probe(address, direct, excluded):
    if not profile.public_ipv4(address):
        raise ValueError('not a public peer')
    name = 'builtin-' + uuid.uuid4().hex
    cmd = ['docker', 'run', '--name', name, '--rm', '-i', '--cap-add=NET_ADMIN', '--device=/dev/ppp',
           '--memory=192m', '--pids-limit=96', '--security-opt=no-new-privileges', '--log-driver=none',
           'pwb-builtin', 'timeout', '70', 'sh', '-eu', '-s', '--', address, TEST_URL, TRACE_URL,
           SPEED + '/__down?bytes=512000', 'https://cachefly.cachefly.net/50mb.test', TRACE_ALTERNATE]
    try:
        job = subprocess.run(cmd, input=TUNNEL.encode(), stdout=subprocess.PIPE, timeout=77)
    except subprocess.TimeoutExpired:
        return 'timeout'
    finally:
        subprocess.run(['docker', 'rm', '-f', name], timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if job.returncode:
        stage = STAGES.get(job.returncode)
        if stage is None or job.returncode in (10, 11, 16):
            raise RuntimeError(f'container error {job.returncode}')
        return stage
    try:
        return measurement(address, job.stdout, direct, excluded)
    except ValueError as exc:
        # Never pass an exception derived from a response through to the job log.
        return {'unexpected site response': 'invalid-site', 'missing trace': 'invalid-trace',
                'bad exit': 'bad-exit', 'unknown exit': 'unknown-exit', 'bad speed sample': 'invalid-speed'
                }.get(str(exc), 'invalid')


def check_round(addresses, check):
    failures = Counter()
    found = {}
    # Keep only active probes in flight. A broken image must not start another 96 containers.
    remaining = iter(addresses)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        active = {pool.submit(check, ip) for ip in islice(remaining, WORKERS)}
        while active:
            done, active = wait(active, return_when=FIRST_COMPLETED)
            for job in done:
                answer = job.result()
                if isinstance(answer, Result):
                    found[answer.address] = answer
                else:
                    failures[answer] += 1
            active.update(pool.submit(check, ip) for ip in islice(remaining, len(done)))
    print(f'checked={len(addresses)} passed={len(found)} failures={dict(failures)}', flush=True)
    return found


def twice(addresses, check):
    first = check_round(addresses, check)
    if not first:
        return []
    time.sleep(RECHECK_WAIT)
    second = check_round(first, check)
    rows = []
    for ip, row in second.items():
        prev = first[ip]
        if prev.country == row.country:
            rows.append(Result(ip, row.country, max(prev.delay_ms, row.delay_ms), min(prev.kbps, row.kbps)))
    rows.sort(key=lambda r: (speed_class(r.kbps), r.delay_ms, -r.kbps, r.address))
    return interleave(rows, lambda r: r.country)[:profile.MAX_SERVERS]


def write_snapshot(directory: Path, rows: list[Result]):
    if len(rows) < profile.MIN_SERVERS:
        return False
    servers = [(r.address, r.country) for r in rows]
    body = profile.build_profile(servers)
    profile.validate_profile(body)
    info = dict(source=SOURCE, checked_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                checks=2, pause_seconds=RECHECK_WAIT, sha256=hashlib.sha256(body).hexdigest(),
                servers=[asdict(r) for r in rows])
    _atomic_write_bytes(directory / PROFILE, body)
    _atomic_write_bytes(directory / 'builtin.json', (json.dumps(info, indent=2) + '\n').encode())
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', required=True, type=Path)
    args = parser.parse_args(argv)
    if sys.platform != 'linux' or os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('the live check requires a Linux GitHub Actions runner')
    excluded = left_out.load()
    addresses = candidates(fetch(SOURCE, MAX_SOURCE), excluded)
    print(f'eligible={len(addresses)}', flush=True)
    direct, _ = exit_info(fetch(TRACE_URL, 4096).decode('ascii'))
    rows = twice(addresses, lambda ip: probe(ip, direct, excluded))
    print(f'verified twice={len(rows)} countries={len({r.country for r in rows})}', flush=True)
    return 0 if write_snapshot(args.out_dir, rows) else 2


if __name__ == '__main__':
    raise SystemExit(main())
