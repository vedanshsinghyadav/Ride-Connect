"""Commands for whoever runs the server. Run from the backend folder: python -m app.manage --help"""

import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.auth import AuditLog, User, UserRole


def _find_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower(), User.deleted_at.is_(None)))
    if not user:
        raise SystemExit(f"No account uses {email}. Register in the app first.")
    return user


def _log(db: Session, action: str, user: User) -> None:
    db.add(AuditLog(action=action, entity_type="USER", entity_id=user.id, details='{"source":"command_line"}'))


def make_admin(db: Session, email: str) -> None:
    user = _find_user(db, email)
    if not user.is_email_verified:
        raise SystemExit(f"{user.email} must confirm their email address first.")
    if any(r.role == "ADMIN" for r in user.roles):
        print(f"{user.email} is already an admin.")
        return
    user.roles.append(UserRole(role="ADMIN"))
    _log(db, "ADMIN_GRANTED", user)
    db.commit()
    print(f"{user.email} is now an admin.")


def remove_admin(db: Session, email: str) -> None:
    user = _find_user(db, email)
    admin_roles = [r for r in user.roles if r.role == "ADMIN"]
    if not admin_roles:
        print(f"{user.email} is not an admin.")
        return
    for role in admin_roles:
        user.roles.remove(role)
    _log(db, "ADMIN_REMOVED", user)
    db.commit()
    print(f"{user.email} is no longer an admin.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.manage", description="Manage RideConnect admins.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action, text in (
        ("make-admin", make_admin, "let a registered student approve IDs and vehicles"),
        ("remove-admin", remove_admin, "take that away again"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("email")
        command.set_defaults(action=action)
    args = parser.parse_args()
    with SessionLocal() as db:
        args.action(db, args.email)


if __name__ == "__main__":
    main()
