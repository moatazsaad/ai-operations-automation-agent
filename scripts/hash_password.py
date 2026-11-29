"""Generate a PBKDF2 password hash for AUTH_PASSWORD_HASH / DEMO_PASSWORD_HASH.

The password is read from a prompt (not an argument) so it doesn't land
in shell history. Copy the printed value into .env - the plaintext
password is never stored anywhere.

Usage:
    python -m scripts.hash_password
"""

import getpass

from app.security import hash_password


def main() -> None:
    password = getpass.getpass("Password: ")
    if not password:
        raise SystemExit("No password entered.")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords did not match.")

    print()
    print(hash_password(password))


if __name__ == "__main__":
    main()
