"""Verified sing-box archives and unpacked binaries shared by CI and Desktop.

Release assets are from https://github.com/SagerNet/sing-box/releases/tag/v1.14.9.
Windows files can be identified offline. No Windows validation process is launched.
"""
from dataclasses import dataclass


SING_VERSION = '1.14.9'
VALIDATOR_TARGETS = frozenset({'darwin-arm64', 'darwin-amd64', 'linux-arm64', 'linux-amd64'})


@dataclass(frozen=True)
class SingPin:
    archive_size: int
    archive_sha256: str
    size: int
    sha256: str


SING = {
    'darwin-amd64': SingPin(
        31851050, 'fd04b6a862e146e63d0669d2f94d390e128023a6a0290f25a16f243457d1a4c6',
        90311120, '52bbe8e93d079bb4209559a187b7500d9637b2ffd0be523e51dce99b351bfefb'),
    'darwin-arm64': SingPin(
        29489461, 'eabde74438348b7e4566515eb76a7b575578fd38578189ecbd98586e50c462b5',
        84731266, '6024a94629970495a6ccbb610b30ea5a68a0f6bf491143ae4003a2f2ab384c97'),
    'linux-amd64': SingPin(
        32066841, '24cadd90f6907ea0c5786a7dd61a3bfc1aa6b6fd0c4455fcf8737b57f6018f33',
        82034917, '82b7f19e7e5b381d317d4396c1e5d7849ac123ba2719ca4feb9cf1a627befc0f'),
    'linux-arm64': SingPin(
        29467651, '4b5430e10694163a03abe0781213a4e1d9120394c21b65edcd6337d1b3a0d505',
        76480741, '6c197cce43fd8c7aeeb409576d5a507a1a943b17ef586abac07ba321237e4dec'),
    'windows-amd64': SingPin(
        33253213, '51fe912f6b357aca1863a747e9e521603c922fdc1557eecbef5f1271186c76f1',
        82610688, '3b05bed4dcbfcaf2cea3de786486d8bcc0354582b104a31db67c3a7c27ff9b2c'),
    'windows-arm64': SingPin(
        29745918, '6b7e7f617d02b80d62ea6c8feac940cfa476fd6c3006d75365caa38014a07d2d',
        75709952, '5aa049e418fe6b0230a228cd656fba79fc47437746984aff86ef59c5633765fa'),
}
