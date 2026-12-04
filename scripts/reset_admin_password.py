"""Interactive local CLI utility to reset an existing TATHVA Admin account password safely."""

import argparse
import getpass
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from tools.admin_tool import reset_admin_password

DEFAULT_TARGET_USERNAME = "owner_phase_d"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Reset password for an existing TATHVA Admin account in memory/admin_auth.json. "
            "Passwords are accepted ONLY via hidden interactive prompt (never CLI arguments or env vars)."
        )
    )
    parser.add_argument(
        "--username",
        default=DEFAULT_TARGET_USERNAME,
        help=f"Existing admin username to update (default: {DEFAULT_TARGET_USERNAME}).",
    )
    args = parser.parse_args(argv)

    uname = str(args.username or "").strip()
    if not uname:
        print("Error: Admin username cannot be empty.", file=sys.stderr)
        return 1

    print(f"Target existing TATHVA Admin account: {uname}")
    pwd1 = getpass.getpass("Enter new Admin password (min 8 characters): ")
    pwd2 = getpass.getpass("Confirm new Admin password: ")

    if pwd1 != pwd2:
        print("Error: Passwords do not match. No changes were made.", file=sys.stderr)
        return 1

    result = reset_admin_password(uname, pwd1)
    if not result.get("success"):
        print(f"Error: {result.get('error', 'Could not reset password.')}", file=sys.stderr)
        return 1

    print(result.get("message", "Administrator password updated successfully."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
