"""Password hashing (scrypt, standard library) and signed tokens (JWT)."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

TOKEN_DAYS = 1


def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password, stored):
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, TypeError):
        return False


def make_token(user_id, secret):
    exp = datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": exp, "typ": "access"}, secret, algorithm="HS256")


def read_token(token, secret):
    """Return the user id inside a valid sign-in token, or None (reset tokens are not sign-in tokens)."""
    try:
        data = jwt.decode(token, secret, algorithms=["HS256"])
        return int(data["sub"]) if data.get("typ") == "access" else None
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _fingerprint(password_hash):
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def make_reset_token(user_id, password_hash, secret, minutes=30):
    """Valid for `minutes`, and only until the password changes (the fingerprint then no longer matches)."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode({"sub": str(user_id), "exp": exp, "typ": "reset", "fp": _fingerprint(password_hash)}, secret, algorithm="HS256")


def read_reset_token(token, secret):
    """Return (user_id, fingerprint) or None."""
    try:
        data = jwt.decode(token, secret, algorithms=["HS256"])
        return (int(data["sub"]), data["fp"]) if data.get("typ") == "reset" else None
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def reset_fingerprint_ok(password_hash, fp):
    return hmac.compare_digest(_fingerprint(password_hash), fp)
