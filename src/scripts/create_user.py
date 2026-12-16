"""Create a demo Advisor or Administrator account interactively."""

from __future__ import annotations

import argparse
import getpass
import re
import sqlite3

from src.auth.security import hash_password
from src.db.database import get_connection, initialize_database


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True, help="User's sign-in email")
    parser.add_argument("--name", required=True, help="User's display name")
    parser.add_argument("--role", required=True, choices=("Advisor", "Administrator"))
    args = parser.parse_args()

    email = args.email.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        parser.error("Enter a valid email address.")
    password = getpass.getpass("Password (at least 8 characters): ")
    if len(password) < 8:
        parser.error("Password must be at least 8 characters.")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords did not match.")

    initialize_database()
    try:
        connection = get_connection()
        try:
            connection.execute(
                "INSERT INTO users (email, full_name, password_hash, role) VALUES (?, ?, ?, ?)",
                (email, args.name.strip(), hash_password(password), args.role),
            )
            connection.commit()
        finally:
            connection.close()
    except sqlite3.IntegrityError as error:
        parser.error(f"Could not create user. The email may already exist. ({error})")
    print(f"Created {args.role} account for {email}.")


if __name__ == "__main__":
    main()
