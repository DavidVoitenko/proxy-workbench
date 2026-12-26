"""Verified sing-box archives and unpacked binaries shared by CI and Desktop.

Release assets are from https://github.com/SagerNet/sing-box/releases/tag/v1.14.11.
Windows files can be identified offline. No Windows validation process is launched.
"""
from dataclasses import dataclass


SING_VERSION = '1.14.11'
VALIDATOR_TARGETS = frozenset({'darwin-arm64', 'darwin-amd64', 'linux-arm64', 'linux-amd64'})


@dataclass(frozen=True)
class SingPin:
    archive_size: int
    archive_sha256: str
    size: int
    sha256: str


SING = {
    'darwin-amd64': SingPin(
        30081146, 'b279108c39f7ad7c5c949e41abf451277df2ef6b09c5561739d2df63eb53607b',
        81683120, '471d3d1b8c4b3491331f2f57ffdefdcf23a140bb8b99ab1f149f08a586e5eb7e'),
    'darwin-arm64': SingPin(
        27788055, 'd0a70b99f597a6c8fdda1e74f3d378f534dea04c2ca43517f25717545b33f01a',
        76543970, '80e165694161a24acdd538dfe456a8036f19fbb4f19d3e62dbc6860a9dd05e6d'),
    'linux-amd64': SingPin(
        30321628, '4ee312005becc6cdb9315508f42238d2908eac62cde895d2000aa278ec7feeec',
        73494757, '3e061edbe5b44c1d6fcaa56858ed68bd3dec500151c2d183f7788dbc130b04a5'),
    'linux-arm64': SingPin(
        27859542, 'ec4d676f4f92b6f75065eb9b8e5ea9a3f4181d0624ba1517b5bebd4409bf4182',
        68485349, 'c7abde4741ec364851f78105efdc369a9abc3f5cd91fb726ee26ae165ae412ef'),
    'windows-amd64': SingPin(
        31399608, '8cccfc8e6c8f1fe5c52095f62140b86c0b507a94b94010db4281b7dec7c27405',
        73859584, '221a7ecb4e3caa723f77976ed4e085d625f54d776d1425492aeef4a90cb814d6'),
    'windows-arm64': SingPin(
        28065665, 'a5f7c429fd35d258310f47ecd5a2ba94e1758dd41ae7ef2608072389010c3312',
        67585024, '12dac4b1eab31b4220b278d6bee306fa2103ef5d25bb5059cf7f9e5af197d957'),
}
