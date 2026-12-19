"""Windows artifact names and PE checks shared with the frozen recovery CLI."""
import re
import struct

PRODUCT = 'proxy-workbench'
GUI_EXE = 'proxy-workbench-gui.exe'
CLI_EXE = 'proxy-workbench-cli.exe'
PORTABLE_README = 'portable-README.txt'
PE_MACHINE_AMD64 = 0x8664
PE_SUBSYSTEMS = {2: 'windows-gui', 3: 'windows-console'}
VERSION_RE = re.compile(r'(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})')
SHA256_RE = re.compile(r'[0-9a-f]{64}')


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
    if magic not in (0x10B, 0x20B) or (machine == PE_MACHINE_AMD64 and magic != 0x20B):
        return None
    return machine, PE_SUBSYSTEMS.get(struct.unpack_from('<H', rest, 0x18 + 68)[0])
