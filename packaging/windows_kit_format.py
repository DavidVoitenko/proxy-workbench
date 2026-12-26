"""Windows artifact names and PE checks shared with the frozen recovery CLI."""
import re
import struct

PRODUCT = 'proxy-workbench'
GUI_EXE = 'proxy-workbench-gui.exe'
CLI_EXE = 'proxy-workbench-cli.exe'
PORTABLE_README = 'portable-README.txt'
#: The network component beside the programs, as `pack_core.py` writes it: the archive of its authors, licence, source.
CORE_FILE = re.compile(r'mihomo-(?:windows-amd64-v(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}\.zip|'
                       r'LICENSE\.txt|SOURCE\.txt)')
PE_MACHINE_AMD64 = 0x8664
PE_MACHINE_ARM64 = 0xAA64
PE_SUBSYSTEMS = {2: 'windows-gui', 3: 'windows-console'}
VERSION_RE = re.compile(r'(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})')
SHA256_RE = re.compile(r'[0-9a-f]{64}')


def core_files(names):
    """The three files of the network component among `names`, or none of them: releases before 4.0.0 had none."""
    found = tuple(sorted(name for name in names if CORE_FILE.fullmatch(name)))
    if len(found) not in (0, 3):
        raise ValueError('the network component must be its archive with its licence and source note')
    return found


def pe_info(head):
    """(machine, subsystem) from the first bytes of a PE image, or None."""
    if len(head) < 0x40 or head[:2] != b'MZ':
        return None
    offset = struct.unpack_from('<I', head, 0x3C)[0]
    rest = head[offset:offset + 0x100]
    if offset < 0x40 or len(rest) < 0x60 or rest[:4] != b'PE\0\0':
        return None
    machine = struct.unpack_from('<H', rest, 4)[0]
    magic = struct.unpack_from('<H', rest, 0x18)[0]
    if magic not in (0x10B, 0x20B) or (machine in (PE_MACHINE_AMD64, PE_MACHINE_ARM64) and magic != 0x20B):
        return None
    return machine, PE_SUBSYSTEMS.get(struct.unpack_from('<H', rest, 0x18 + 68)[0])
