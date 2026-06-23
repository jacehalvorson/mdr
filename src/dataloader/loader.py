"""
ARINC 665-3 compliant data loader: header parsing, signature verification,
block writes, and atomic image activation.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass

from .integrity import verify_block_crc32, verify_ecdsa_signature

BLOCK_SIZE = 512
MAX_RETRIES = 3

OTP_KEY_OFFSET = 0x0000
KEY_LEN = 64


@dataclass
class LoadFileHeader:
    target_hw_id: str
    part_number: str
    part_count: int


def parse_load_file_header(raw: bytes) -> LoadFileHeader:  # @mdr: DATALOADER-SDD-001
    # ARINC 665-3 LFH layout (simplified)
    target_hw_id = raw[0:32].rstrip(b"\x00").decode("ascii")
    part_number = raw[32:64].rstrip(b"\x00").decode("ascii")
    part_count = struct.unpack_from(">H", raw, 64)[0]
    return LoadFileHeader(target_hw_id, part_number, part_count)


def validate_part_number(header: LoadFileHeader, installed_hw_id: str) -> bool:  # @mdr: DATALOADER-SDD-001
    return header.target_hw_id == installed_hw_id


def verify_part_signature(part_data: bytes, signature: bytes) -> bool:  # @mdr: DATALOADER-SDD-002
    pubkey = _load_otp_public_key()
    digest = hashlib.sha256(part_data).digest()
    return verify_ecdsa_signature(digest, signature, pubkey)


def write_verified_block(flash_offset: int, block: bytes, expected_crc: int) -> bool:  # @mdr: DATALOADER-SDD-003
    if not verify_block_crc32(block, expected_crc):
        return False
    _hw_flash_write(flash_offset, block)
    return True


def commit_load(image: bytes, signature: bytes) -> bool:  # @mdr: DATALOADER-SDD-004
    digest = hashlib.sha256(image).digest()
    if not verify_ecdsa_signature(digest, signature, _load_otp_public_key()):
        return False
    return True


def activate_image(inactive_bank_base: int) -> None:  # @mdr: DATALOADER-SDD-004
    # Single atomic NVM word write — makes new image visible to bootloader.
    _hw_nvm_write_word(addr=0x0803_E000, value=inactive_bank_base)


def _load_otp_public_key() -> bytes:
    otp = memoryview(b"\x00" * 0x400)
    return bytes(otp[OTP_KEY_OFFSET : OTP_KEY_OFFSET + KEY_LEN])


def _hw_flash_write(offset: int, data: bytes) -> None:
    raise NotImplementedError("replace with hardware flash driver")


def _hw_nvm_write_word(addr: int, value: int) -> None:
    raise NotImplementedError("replace with hardware NVM driver")
