#!/usr/bin/env python3
"""A file of SoftEther VPN Server, the program behind VPN Gate, on a disposable Linux machine.

    GITHUB_ACTIONS=true python3 packaging/native_checks/openvpn_softether.py --core DATA

SoftEther speaks OpenVPN in its own way: an older key exchange, no agreement about the cipher, and pairs of addresses instead
of a network. Its own command makes the client file, as on the page of VPN Gate. The program reads that file as it is, except for
the address of the server, and a page of this machine has to come through the tunnel, over UDP and over TCP. Needs the packages
softether-vpnserver and softether-vpncmd. Refuses to run outside GitHub Actions. No server of VPN Gate is asked.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile

import openvpn_real as real
from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import openvpn, profile

USER, WORD, HUB = 'person', 'Word-7.x', 'LAB'


def tell(*command, hub=False, check=True, folder=None):
    done = subprocess.run(['vpncmd', 'localhost:5555', '/SERVER', *([f'/ADMINHUB:{HUB}'] if hub else []), '/CMD', *command],
                          capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, cwd=folder)
    if check and done.returncode:
        raise SystemExit(f'{command[0]}: {done.stdout[-800:]}{done.stderr[-300:]}')
    return done.stdout


def client_file(folder):
    path = folder / 'made.zip'
    tell('OpenVpnMakeConfig', path.name, folder=folder)     # A name that begins with a slash would be an option.
    with zipfile.ZipFile(path) as archive:
        name, = [item for item in archive.namelist() if item.endswith('.ovpn') and 'l3' in item.lower()]
        return archive.read(name).decode('utf-8-sig')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--core', type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check sets up a VPN server. It runs only on a machine of GitHub.')
    if not shutil.which('vpncmd'):
        raise SystemExit('The package softether-vpncmd is missing')
    subprocess.run(['sudo', 'systemctl', 'start', 'softether-vpnserver'], check=False, timeout=60)
    real.waiting(lambda: 'Version' in tell('About', check=False) or None, 60)
    tell('HubCreate', HUB, '/PASSWORD:none')
    tell('UserCreate', USER, '/GROUP:none', '/REALNAME:none', '/NOTE:none', hub=True)
    tell('UserPasswordSet', USER, f'/PASSWORD:{WORD}', hub=True)
    # As the administrator it writes packets to the cable itself, and those never come back to this machine, where the page is.
    for option in ('DisableIpRawModeSecureNAT', 'DisableKernelModeSecureNAT'):
        tell('ExtOptionSet', option, '/VALUE:1', hub=True)
    tell('SecureNatEnable', hub=True)
    # Two generations of the program have different words for the same switch.
    tell('OpenVpnEnable', 'yes', '/PORTS:1194', check=False)
    tell('ProtoOptionsSet', 'OpenVPN', '/NAME:Enabled', '/VALUE:true', check=False)
    tell('PortsUDPSet', '1194', check=False)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(('192.0.2.1', 9))
        here = probe.getsockname()[0]
    web = real.Http((here, real.WEB), real.Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name).resolve()
        text = client_file(folder)
        print('\n'.join(line for line in text.splitlines() if re.match(r'(proto|cipher|auth|remote|dev|data-ciphers)\b', line)), flush=True)
        for proto, port in (('udp', 1194), ('tcp', 443)):
            mine = re.sub(r'(?m)^proto .*$', f'proto {proto}', re.sub(r'(?m)^remote .*$', f'remote 127.0.0.1 {port}', text))
            file = openvpn.read(mine)
            if not file.login:
                raise SystemExit('the file does not ask for a login')
            for word, works in (('other', False), (WORD, True)):
                node, = openvpn.build(file, 'SoftEther', username=f'{USER}@{HUB}', password=word)
                url = f'http://{here}:{real.WEB}/generate_204'
                real.Web.asked.clear()
                row, = controller.check(args.core.resolve(), [node], url=url, timeout=25)
                if row.ok is not works or bool(real.Web.asked) is not works:
                    raise SystemExit(f'FAIL  {proto}, {"right" if works else "wrong"} password: {row.code}, asked by {real.Web.asked}\n'
                                     + tell('SessionList', hub=True, check=False)[-1500:]
                                     + tell('SecureNatStatusGet', hub=True, check=False)[-900:]
                                     + tell('NatTable', hub=True, check=False)[-900:])
                print(f'ok    {proto}, {"the page came through" if works else f"wrong password refused ({row.code})"}', flush=True)
            mixed = real.free_port()
            run = folder / proto
            run.mkdir()
            (run / 'config.yaml').write_bytes(profile.encode(profile.build(
                [node], profile.Options(direct_private=False, test_url=url), mixed_port=mixed)))
            core = subprocess.Popen([str(real.resolve_pinned(args.core.resolve())[0]), '-d', str(run), '-f', str(run / 'config.yaml')],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            try:
                real.waiting(lambda port=mixed: real.get(port, here, '/who') or None, 60)
                if real.get(mixed, here, '/big') != real.BIG:
                    raise SystemExit('FAIL  a large answer has changed')
                if f'{USER}' not in tell('SessionList', hub=True):
                    raise SystemExit('FAIL  the server knows nothing of the session')
                print(f'ok    {proto}, a connection of the program with {len(real.BIG) >> 20} MB, and the server lists the session', flush=True)
            finally:
                core.kill()
                core.wait(10)


if __name__ == '__main__':
    sys.exit(main())
