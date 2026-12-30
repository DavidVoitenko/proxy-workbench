#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Start the finished programs for ARM processors with the linker and the libraries of an old Android.

    old_arm.py FOLDER_WITH_PACKAGES FOLDER_OF_AN_IMAGE_FOR_ARM

Old phones and television boxes have ARM processors, and no machine of GitHub runs such an emulator. QEMU translates the program
only, everything around it is the real system.img: the linker, the start of the C library and the place where a thread keeps its
own data. The core answers one empty question, as the app asks it in "Look.engine". Nothing goes into a network.
Only for a disposable Linux machine with sudo, qemu-user and qemu-user-binfmt.
"""
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import tempfile
import zipfile

#: The processor in the name of a package, its folder with programs and the linker that Android starts them with.
KINDS = (('arm64', 'arm64-v8a', 'bin/linker64'), ('armv7', 'armeabi-v7a', 'bin/linker'))
QUESTION = json.dumps({'Kind': 'names', 'Names': []}).encode('ascii')


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def root(*command, **more):
    return subprocess.run(['sudo', *map(str, command)], check=True, capture_output=True, text=True, **more).stdout


def mounted(image, place):
    """The folder "system" of the image. Newer images have a table of partitions around it."""
    loop = root('losetup', '--find', '--show', '--partscan', '--read-only', image).strip()
    root('udevadm', 'settle')
    for device in [loop, *sorted(map(str, Path('/dev').glob(Path(loop).name + 'p*')))]:
        if subprocess.run(['sudo', 'mount', '-o', 'ro,noload', device, place], capture_output=True).returncode:
            continue
        for folder in (place / 'system', place):
            if any((folder / linker).exists() for _, _, linker in KINDS):
                return folder
        root('umount', place)
    raise SystemExit(f'No Android in {image}')


def answer(command, name):
    """What the core says to an empty question over the same kind of channel as in the app."""
    with socket.socket(socket.AF_UNIX) as door:
        door.bind('\0' + name)
        door.listen(1)
        door.settimeout(60)
        child = subprocess.Popen([*command, name], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            try:
                peer = door.accept()[0]
            except TimeoutError:
                child.kill()
                raise SystemExit('The core did not come: ' + child.stderr.read().decode('utf-8', 'replace')[-2000:]) from None
            with peer, peer.makefile('rb') as stream:
                peer.settimeout(60)
                peer.sendall(b'\x05' + struct.pack('>I', len(QUESTION)) + QUESTION)
                tag, size = struct.unpack('>cI', stream.read(5))
                require(tag == b'R' and size < 1 << 20, f'Unexpected answer {tag!r}')
                return json.loads(stream.read(size))
        finally:
            child.kill()
            child.wait()


def main(packages, image):
    require(sys.platform == 'linux' and os.environ.get('GITHUB_ACTIONS') == 'true', 'Only for a machine of GitHub')
    version = re.search(r'(?m)^AndroidVersion.ApiLevel=(\d+)$', (image / 'source.properties').read_text())[1]
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        base.chmod(0o755)
        home = base / 'root'
        for name in ('system', 'dev', 'proc', 'data', 'image'):
            (base if name == 'image' else home).joinpath(name).mkdir(parents=True, exist_ok=True)
        system = mounted(image / 'system.img', base / 'image')
        try:
            for source, name in ((system, 'system'), ('/dev', 'dev'), ('/proc', 'proc')):
                root('mount', '--bind', source, home / name)
            for short, abi, linker in KINDS:
                if not (system / linker).exists():
                    continue            # the images of today have only one kind, and mounted() has found it
                apk = packages / f'workbench-vpn-{short}-test.apk'
                require(apk.is_file(), f'No package {apk.name}, only {sorted(p.name for p in packages.iterdir())}')
                with zipfile.ZipFile(apk) as archive:
                    names = [name for name in archive.namelist() if name.startswith(f'lib/{abi}/')]
                    for name in names:
                        target = home / 'data' / f'{abi}-{Path(name).name}'
                        target.write_bytes(archive.read(name))
                        target.chmod(0o755)
                # The number is that of an app, so nothing here has more rights than on a phone.
                start = ['sudo', 'chroot', '--userspec=10050:10050', str(home)]
                found = answer([*start, f'/data/{abi}-libowned.so'], f'workbench-old-{abi}')
                require(found == {}, f'Unexpected names {found}')
                print(f'API {version} {abi} | the core starts and answers', flush=True)
                if f'lib/{abi}/libtor.so' in names:
                    said = subprocess.run([*start, f'/data/{abi}-libtor.so', '--version'], capture_output=True, text=True, timeout=60)
                    require(said.returncode == 0 and said.stdout.startswith('Tor version'), f'Tor does not start: {said.stdout}{said.stderr}')
                    print(f'API {version} {abi} | {said.stdout.splitlines()[0]}', flush=True)
        finally:
            for name in ('proc', 'dev', 'system'):
                subprocess.run(['sudo', 'umount', '-l', str(home / name)], capture_output=True)
            subprocess.run(['sudo', 'umount', '-l', str(base / 'image')], capture_output=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3, __doc__)
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
