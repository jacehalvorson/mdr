"""
Image integrity: SHA-256 hashing, ECDSA-P256 verification, MPU configuration.
"""
from __future__ import annotations

import hashlib
import hmac


def compute_sha256(data: bytes) -> bytes:  # @mdr: BOOT-SDD-002
    return hashlib.sha256(data).digest()


def verify_ecdsa_signature(digest: bytes, signature: bytes, pubkey: bytes) -> bool:  # @mdr: BOOT-SDD-002
    # Constant-time comparison — real implementation delegates to a hardware
    # crypto accelerator or a vetted library (e.g. mbedTLS, wolfSSL).
    expected = _hw_ecdsa_verify(pubkey, digest, signature)
    return hmac.compare_digest(expected, b"\x01")


def configure_mpu() -> None:  # @mdr: BOOT-SDD-005
    MPU_REGIONS = [
        # (base,        size_log2, attrs)
        (0x0000_0000, 17, "RX"),   # bootloader flash — read/execute only
        (0x1FFF_0000, 10, "R"),    # OTP shadow — read only
        (0x2000_0000, 18, "RW"),   # application SRAM — no execute
    ]
    for base, size_log2, attrs in MPU_REGIONS:
        _hw_mpu_set_region(base, size_log2, attrs)


def _hw_ecdsa_verify(pubkey: bytes, digest: bytes, signature: bytes) -> bytes:
    raise NotImplementedError("replace with hardware crypto driver")


def _hw_mpu_set_region(base: int, size_log2: int, attrs: str) -> None:
    raise NotImplementedError("replace with hardware MPU driver")
