"""UserPassword(initemsExecute).

Usage:
  python scripts/reset_password.py <Username> <Password>

Example:
  python scripts/reset_password.py admin admin123
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    username, password = sys.argv[1].strip(), sys.argv[2]
    if len(username) < 2:
        print("Username 2 characters")
        return 1
    if len(password) < 6:
        print("Passwordat least 6 characters")
        return 1

    from core.database.db import get_db
    from core.security.users import hash_password

    db = get_db()
    row = db.get_user_by_username(username)
    if not row:
        print(f"Userdoes not exist: {username}")
        print("UserAdminpage; User, serviceconfiguration bootstrap_admin.")
        return 1
    db.update_user(row["id"], password_hash=hash_password(password))
    print(f"User'{username}'Password, Sign in.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
