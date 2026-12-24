"""Pure helpers, with no database dependencies."""
import base64
import hashlib
import hmac
import re
import secrets
from urllib.parse import urlsplit

ALIAS_PATTERN = re.compile(r"[A-Za-z0-9_-]{3,32}\Z")
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def generate_code(length=7):
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def valid_alias(value):
    return bool(ALIAS_PATTERN.fullmatch(value))


def valid_url(value):
    if len(value) > 2048 or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        return False
    try:
        parsed = urlsplit(value)
        _ = parsed.port  # Reject malformed ports.
        return bool(parsed.scheme in {"http", "https"} and parsed.hostname
                    and not parsed.username and not parsed.password and "\\" not in value)
    except ValueError:
        return False


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return base64.b64encode(salt + digest).decode()


def verify_password(password, stored):
    try:
        raw = base64.b64decode(stored, validate=True)
        if len(raw) != 48:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), raw[:16], 600_000)
        return hmac.compare_digest(digest, raw[16:])
    except (ValueError, TypeError):
        return False


def browser_name(agent):
    for marker, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"),
                         ("Chrome/", "Chrome"), ("Safari/", "Safari")):
        if marker in agent:
            return name
    return "Other"
