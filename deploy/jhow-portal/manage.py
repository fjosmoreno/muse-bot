"""Manage JHOW beta portal accounts. Run on the VPS as root."""
from __future__ import annotations

import argparse
import secrets
import sqlite3
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import portal  # noqa: E402


def password(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def add(email: str, tenant: str, port: int, home: str, pwd: str | None = None, role: str = "user") -> None:
    portal.init_db()
    secret = pwd or password()
    salt, digest = portal.hash_password(secret)
    with portal._db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO users(email,tenant,port,home,salt,password_hash,role,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (email.strip().lower(), tenant, port, home, salt, digest, role, portal.time.time()),
        )
    print(f"user={email} tenant={tenant} port={port} role={role}")
    if pwd is None:
        print(f"password={secret}")


def magic(email: str) -> None:
    portal.init_db()
    row = portal.user_for(email)
    if row is None:
        raise SystemExit("user not found")
    token = secrets.token_urlsafe(24)
    with portal._db() as conn:
        conn.execute(
            "INSERT INTO login_tokens(token,email,expires_at) VALUES (?,?,?)",
            (token, row["email"], portal.time.time() + 24 * 3600),
        )
    print(f"https://jhowbot.com.br/auth/token/{token}")


def reset(email: str) -> None:
    portal.init_db()
    row = portal.user_for(email)
    if row is None:
        raise SystemExit("user not found")
    secret = password()
    salt, digest = portal.hash_password(secret)
    with portal._db() as conn:
        conn.execute("UPDATE users SET salt=?,password_hash=? WHERE email=?", (salt, digest, email.lower()))
    print(f"password={secret}")


def listing() -> None:
    portal.init_db()
    with portal._db() as conn:
        for row in conn.execute("SELECT email,tenant,port,home FROM users ORDER BY email"):
            print(f"{row['email']}\t{row['tenant']}\t{row['port']}\t{row['home']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("email")
    a.add_argument("tenant")
    a.add_argument("port", type=int)
    a.add_argument("home")
    a.add_argument("--password")
    r = sub.add_parser("reset")
    r.add_argument("email")
    sub.add_parser("list")
    m = sub.add_parser("magic")
    m.add_argument("email")
    args = parser.parse_args()
    if args.cmd == "add":
        add(args.email, args.tenant, args.port, args.home, args.password)
    elif args.cmd == "reset":
        reset(args.email)
    elif args.cmd == "magic":
        magic(args.email)
    else:
        listing()
