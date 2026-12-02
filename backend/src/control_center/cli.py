"""Admin commands: `control-center --help`.

Inside Docker: `docker compose exec gateway control-center <command>`.
"""

import argparse
import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from control_center.control_api.services.keys import AppService, KeyService
from control_center.shared.config import get_settings
from control_center.shared.db.migrate import upgrade
from control_center.shared.db.models import ALL_SCOPES
from control_center.shared.db.session import Database
from control_center.shared.errors import AppError
from control_center.shared.security.api_keys import ApiKeyHasher


class Cli:
    def __init__(self) -> None:
        settings = get_settings()
        self._db = Database(settings.database_url)
        self._hasher = ApiKeyHasher(settings.api_key_pepper.get_secret_value())

    async def create_app(self, args: argparse.Namespace) -> None:
        async with self._db.session() as session, session.begin():
            app = await AppService(session).create(name=args.name or args.slug, slug=args.slug)
        print(f"Created app '{app.slug}' ({app.id})")

    async def create_key(self, args: argparse.Namespace) -> None:
        expires_at = (
            datetime.now(UTC) + timedelta(days=args.expires_days) if args.expires_days else None
        )
        async with self._db.session() as session, session.begin():
            created = await KeyService(session, self._hasher).create(
                app_slug=args.app, name=args.name, scopes=args.scopes, expires_at=expires_at
            )
        print(f"Created key '{created.key.name}' ({created.key.id}) for app '{args.app}'")
        print("\nCopy it now — it will not be shown again:\n")
        print(f"  {created.plaintext}\n")

    async def list_keys(self, args: argparse.Namespace) -> None:
        async with self._db.session() as session:
            keys = await KeyService(session, self._hasher).list(args.app)
        for key in keys:
            status = "revoked" if key.revoked_at else "active"
            print(
                f"{key.id}  {key.key_prefix}…  {key.name:<20} {','.join(key.scopes):<18} {status}"
            )

    async def revoke_key(self, args: argparse.Namespace) -> None:
        async with self._db.session() as session, session.begin():
            key = await KeyService(session, self._hasher).revoke(uuid.UUID(args.key_id))
        print(f"Revoked key '{key.name}' ({key.key_prefix}…)")

    async def run(
        self, handler: Callable[[argparse.Namespace], Awaitable[None]], args: argparse.Namespace
    ) -> None:
        try:
            await handler(args)
        finally:
            await self._db.dispose()


def build_parser(cli: Cli) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="control-center", description="Control Center admin")
    commands = parser.add_subparsers(required=True)

    commands.add_parser("migrate", help="apply database migrations").set_defaults(sync=upgrade)

    p = commands.add_parser("create-app", help="create a client app")
    p.add_argument("slug", help="short id, e.g. docmate")
    p.add_argument("--name", help="display name (defaults to slug)")
    p.set_defaults(handler=cli.create_app)

    p = commands.add_parser("create-key", help="create an API key for an app")
    p.add_argument("app", help="app slug")
    p.add_argument("--name", default="default")
    p.add_argument("--scopes", nargs="+", choices=ALL_SCOPES, help="default: all scopes")
    p.add_argument("--expires-days", type=int)
    p.set_defaults(handler=cli.create_key)

    p = commands.add_parser("list-keys", help="list an app's keys")
    p.add_argument("app")
    p.set_defaults(handler=cli.list_keys)

    p = commands.add_parser("revoke-key", help="revoke a key by id")
    p.add_argument("key_id")
    p.set_defaults(handler=cli.revoke_key)
    return parser


def main() -> None:
    cli = Cli()
    args = build_parser(cli).parse_args()
    if sync := getattr(args, "sync", None):
        sync()
        print("Done.")
        return
    try:
        asyncio.run(cli.run(args.handler, args))
    except AppError as exc:
        raise SystemExit(f"Error: {exc.message}") from exc
