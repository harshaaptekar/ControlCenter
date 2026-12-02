"""API key generation and hashing.

A key looks like `cc_<43 random chars>` (256 bits of randomness). We store only:
- `key_prefix`: the first characters, so people can recognise a key in the dashboard;
- `key_hash`: HMAC-SHA256(pepper, key).

Why a fast hash (not bcrypt/argon2)? Passwords are short and guessable, so they need a slow
hash. These keys are long random strings: guessing one is impossible, and a fast hash keeps
the check under a millisecond on every request. The pepper (a server secret not stored in the
database) means a leaked database alone is useless.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass

KEY_PREFIX = "cc_"
_RANDOM_BYTES = 32
_DISPLAY_LENGTH = 10  # "cc_" + 7 characters


@dataclass(frozen=True, slots=True)
class GeneratedKey:
    plaintext: str  # shown to the user once, never stored
    display_prefix: str
    hash: str


class ApiKeyHasher:
    def __init__(self, pepper: str) -> None:
        self._pepper = pepper.encode()

    def generate(self) -> GeneratedKey:
        plaintext = KEY_PREFIX + secrets.token_urlsafe(_RANDOM_BYTES)
        return GeneratedKey(
            plaintext=plaintext,
            display_prefix=plaintext[:_DISPLAY_LENGTH],
            hash=self.hash(plaintext),
        )

    def hash(self, plaintext: str) -> str:
        return hmac.new(self._pepper, plaintext.encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def looks_valid(plaintext: str) -> bool:
        """Cheap shape check, so obvious garbage never reaches the database."""
        return plaintext.startswith(KEY_PREFIX) and 20 <= len(plaintext) <= 100
