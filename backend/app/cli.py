"""Administrative command line. There is no self-registration in DCRIS.

Usage (from backend/, or inside the backend container):

    python -m app.cli create-user --email ana@example.test --name "Ana Investigator"
    python -m app.cli create-user --email lead@example.test --name "Case Lead" --role admin

The password is prompted for (not echoed). For scripted setup, pipe it in with
``--password-stdin``; never pass a password as a command-line argument.
"""

import argparse
import getpass
import sys

from app.core.database import get_session_factory
from app.core.errors import DomainError
from app.models import UserRole
from app.services.users import create_user, validate_password


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password: ")
    validate_password(password)
    if getpass.getpass("Repeat password: ") != password:
        raise DomainError("Passwords do not match.")
    return password


def _create_user(args: argparse.Namespace) -> int:
    password = _read_password(args.password_stdin)
    with get_session_factory()() as db:
        user = create_user(
            db,
            email=args.email,
            display_name=args.name,
            password=password,
            role=UserRole(args.role),
        )
        print(f"Created {user.role.value} {user.email} ({user.id})")
    return 0


def _verify_audit(_args: argparse.Namespace) -> int:
    from app.services.audit import verify_chain

    with get_session_factory()() as db:
        result = verify_chain(db)
    if result.valid:
        print(f"Audit chain valid: {result.entries} entries.")
        return 0
    print(
        f"Audit chain INVALID at entry {result.first_invalid_index}: {result.problem} "
        f"({result.entries} entries checked).",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="DCRIS administration")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="Create a user account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True, help="Display name")
    create.add_argument(
        "--role", choices=[role.value for role in UserRole], default=UserRole.INVESTIGATOR.value
    )
    create.add_argument(
        "--password-stdin", action="store_true", help="Read the password from standard input"
    )
    create.set_defaults(handler=_create_user)

    verify = commands.add_parser("verify-audit", help="Verify the audit log hash chain")
    verify.set_defaults(handler=_verify_audit)

    args = parser.parse_args(argv)
    try:
        result: int = args.handler(args)
    except DomainError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    return result


if __name__ == "__main__":
    raise SystemExit(main())
