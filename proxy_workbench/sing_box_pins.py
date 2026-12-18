"""Verified sing-box archives and unpacked binaries shared by CI and Desktop."""
from dataclasses import dataclass


SING_VERSION = '1.14.9'


@dataclass(frozen=True)
class SingPin:
    archive_size: int
    archive_sha256: str
    size: int
    sha256: str


SING = {
    'darwin-arm64': SingPin(
        29489461, 'eabde74438348b7e4566515eb76a7b575578fd38578189ecbd98586e50c462b5',
        84731266, '6024a94629970495a6ccbb610b30ea5a68a0f6bf491143ae4003a2f2ab384c97'),
    'linux-arm64': SingPin(
        29467651, '4b5430e10694163a03abe0781213a4e1d9120394c21b65edcd6337d1b3a0d505',
        76480741, '6c197cce43fd8c7aeeb409576d5a507a1a943b17ef586abac07ba321237e4dec'),
}
