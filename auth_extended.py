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
        print("Сохранённый вход Garmin работает.")
        sys.exit(0)
    except Exception:
        print("Нужен повторный вход Garmin.")

print("Вход в Garmin Connect для шагов по времени, ЭКГ и других подробных данных.")
print("Логин и пароль отправляются Garmin; пароль не сохраняется этим скриптом.")
email = input("Email Garmin: ").strip()
password = getpass.getpass("Пароль Garmin (ввод скрыт): ")
try:
    client = Garmin(email, password,
                    prompt_mfa=lambda: getpass.getpass("Код Garmin (ввод скрыт): "))
    client.login(str(tokenstore))
except Exception as exc:
    print(f"Вход не завершён: {type(exc).__name__}. Попробуй снова.", file=sys.stderr)
    sys.exit(1)
finally:
    password = None
print("Вход Garmin подтверждён. Сессия сохранена локально.")
