import hmac
import hashlib
import time
import struct
import base64


# @mdr: LLR-001
def generate_totp_secret() -> str:
    """Generate a new base32-encoded TOTP secret."""
    import secrets
    return base64.b32encode(secrets.token_bytes(20)).decode()


# @mdr: LLR-001
def verify_totp(token: str, secret: str, window: int = 1) -> bool:
    """
    Verify a TOTP token against a base32-encoded secret.
    Allows +/- *window* time steps to account for clock skew.
    """
    key = base64.b32decode(secret.upper())
    now = int(time.time()) // 30
    for step in range(-window, window + 1):
        expected = _hotp(key, now + step)
        if hmac.compare_digest(token.zfill(6), str(expected).zfill(6)):
            return True
    return False


def _hotp(key: bytes, counter: int) -> int:
    msg = struct.pack(">Q", counter)
    h = hmac.new(key, msg, hashlib.sha1).digest()
    offset = h[-1] & 0x0F
    code = struct.unpack(">I", h[offset : offset + 4])[0] & 0x7FFFFFFF
    return code % 1_000_000
