"""Interactive Garmin login. Password and MFA are never passed in arguments."""
import getpass
import os
from pathlib import Path
import sys

os.umask(0o077)
from garminconnect import Garmin

tokenstore = Path(os.environ.get(
    "GARMIN_EXTENDED_TOKENSTORE", "~/.config/garmin-mcp-extended/session"
)).expanduser()
tokenstore.mkdir(parents=True, exist_ok=True, mode=0o700)

if (tokenstore / "garmin_tokens.json").is_file():
    try:
        Garmin().login(str(tokenstore))
        print("Saved Garmin login works.")
        sys.exit(0)
    except Exception:
        print("Garmin login needs to be renewed.")

print("Sign in to Garmin Connect for extended metrics.")
print("Credentials are sent to Garmin; this script does not save your password.")
email = input("Garmin email: ").strip()
password = getpass.getpass("Garmin password (hidden): ")
try:
    client = Garmin(email, password,
                    prompt_mfa=lambda: getpass.getpass("Garmin MFA code (hidden): "))
    client.login(str(tokenstore))
except Exception as exc:
    print(f"Login failed ({type(exc).__name__}). Try again.", file=sys.stderr)
    sys.exit(1)
finally:
    password = None
print("Garmin login confirmed. Session stored locally.")
