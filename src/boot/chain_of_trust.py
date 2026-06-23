"""
Boot chain of trust: OTP key loading, stage verification, and fault handling.
"""
from __future__ import annotations

import struct
from typing import NoReturn

from .image_verify import compute_sha256, verify_ecdsa_signature, configure_mpu

OTP_BASE = 0x1FFF_0000
OTP_KEY_OFFSET = 0x0000
KEY_LEN = 64  # ECDSA-P256 uncompressed public key

FAULT_LOG_BASE = 0x0803_F000
FAULT_CODE_SIGNATURE_FAIL = 0x01
FAULT_CODE_TIMEOUT = 0x02

SAFE_STATE_GPIO_ADDR = 0x4001_1010
SAFE_STATE_PIN_MASK = 1 << 5


def load_otp_public_key() -> bytes:  # @mdr: BOOT-SDD-001
    otp = memoryview(b"\x00" * 0x400)  # mapped OTP shadow
    return bytes(otp[OTP_KEY_OFFSET : OTP_KEY_OFFSET + KEY_LEN])


def verify_stage1_image(image: bytes, signature: bytes) -> bool:  # @mdr: BOOT-SDD-001
    pubkey = load_otp_public_key()
    digest = compute_sha256(image)
    return verify_ecdsa_signature(digest, signature, pubkey)


def set_fault_flag(fault_code: int) -> None:  # @mdr: BOOT-SDD-003
    entry = struct.pack("<HH", fault_code, 0xDEAD)
    # write to NVM fault log partition — hardware abstraction omitted
    _ = entry


def enter_safe_state(fault_code: int) -> NoReturn:  # @mdr: BOOT-SDD-003
    set_fault_flag(fault_code)
    # assert SAFE_STATE_OUT GPIO
    while True:
        pass  # watchdog-serviced spin; no further stages


def boot_sequence() -> None:  # @mdr: BOOT-SDD-004
    stage1_image = b""   # loaded from flash by ROM
    stage1_sig = b""     # appended signature field

    if not verify_stage1_image(stage1_image, stage1_sig):
        enter_safe_state(FAULT_CODE_SIGNATURE_FAIL)

    configure_mpu()
    # transfer to Stage 2 / application entry point
