"""Local access check for the owner's private workspace."""
import hashlib
import hmac


def password_matches(value: str) -> bool:
    if not value.isascii() or not value.isdigit() or len(value) != 8:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", value.encode("ascii"), bytes.fromhex("932197828f8d2220e67fba61b2cdfda7"), 600_000
    )
    return hmac.compare_digest(candidate, bytes.fromhex(
        "e0b5be2cd59faf6970b0b0e1191a825d3e3ab3f3fd2eb6ee2c170c6127ac4d8a"
    ))
