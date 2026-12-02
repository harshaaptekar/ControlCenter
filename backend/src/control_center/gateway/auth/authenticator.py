import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from control_center.shared.db.repositories import ApiKeyRepository
from control_center.shared.db.session import Database
from control_center.shared.errors import AuthenticationError
from control_center.shared.security.api_keys import ApiKeyHasher


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Who is calling. Attached to the request; later used for limits, budgets and usage."""

    app_id: uuid.UUID
    app_slug: str
    key_id: uuid.UUID
    scopes: frozenset[str]


class ApiKeyAuthenticator:
    def __init__(self, db: Database, hasher: ApiKeyHasher) -> None:
        self._db = db
        self._hasher = hasher

    async def authenticate(self, plaintext: str | None) -> AuthContext:
        if not plaintext:
            raise AuthenticationError(
                "Missing API key. Send it as 'Authorization: Bearer <key>' or 'x-api-key: <key>'."
            )
        if not self._hasher.looks_valid(plaintext):
            raise AuthenticationError("Invalid API key.")

        async with self._db.session() as session:
            key = await ApiKeyRepository(session).find_active_by_hash(
                self._hasher.hash(plaintext), now=datetime.now(UTC)
            )
        # Same message for unknown, revoked and expired keys: don't tell attackers which.
        if key is None:
            raise AuthenticationError("Invalid API key.")
        return AuthContext(
            app_id=key.app_id,
            app_slug=key.app.slug,
            key_id=key.id,
            scopes=frozenset(key.scopes),
        )
