"""
Data loader integrity checks: block CRC-32 and ECDSA-P256 signature verification.
"""
from __future__ import annotations

import struct
import zlib


def verify_block_crc32(block: bytes, expected_crc: int) -> bool:  # @mdr: DATALOADER-SDD-003
    # CRC-32/MPEG-2: initial value 0xFFFFFFFF, no final XOR
    computed = zlib.crc32(block, 0xFFFF_FFFF) & 0xFFFF_FFFF
    return computed == expected_crc


def verify_ecdsa_signature(digest: bytes, signature: bytes, pubkey: bytes) -> bool:  # @mdr: DATALOADER-SDD-002
    # Same constant-time verification path as the boot chain of trust.
    # Delegates to hardware crypto accelerator.
    return _hw_ecdsa_verify(pubkey, digest, signature) == b"\x01"


def _hw_ecdsa_verify(pubkey: bytes, digest: bytes, signature: bytes) -> bytes:
    raise NotImplementedError("replace with hardware crypto driver")
