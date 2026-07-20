import argparse
import asyncio
from getpass import getpass

from sqlalchemy import select

from app.core.database import session_scope
from app.core.security import hash_password
from app.models import User


async def create_admin(username: str) -> None:
    password = getpass("管理员密码（至少10字符）: ")
    confirmation = getpass("再次输入密码: ")
    if password != confirmation:
        raise SystemExit("两次密码不一致")
    if len(password) < 10:
        raise SystemExit("密码至少需要 10 个字符")
    async with session_scope() as db:
        existing = await db.scalar(select(User).where(User.username == username))
        if existing:
            existing.role = "admin"
            existing.is_active = True
            existing.password_hash = hash_password(password)
        else:
            db.add(
                User(
                    username=username,
                    password_hash=hash_password(password),
                    role="admin",
                )
            )
    print(f"管理员 {username} 已创建/更新")


def main() -> None:
    parser = argparse.ArgumentParser(description="kb-qa-system 管理命令")
    subparsers = parser.add_subparsers(dest="command", required=True)
    admin_parser = subparsers.add_parser("create-admin")
    admin_parser.add_argument("--username", required=True)
    args = parser.parse_args()
    if args.command == "create-admin":
        asyncio.run(create_admin(args.username))


if __name__ == "__main__":
    main()
