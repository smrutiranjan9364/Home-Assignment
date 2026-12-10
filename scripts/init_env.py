"""Create local secrets once; never overwrite an existing .env."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
path = root / ".env"
if path.exists():
    print(".env already exists; kept unchanged.")
else:
    text = (root / ".env.example").read_text()
    for placeholder in [
        "replace-with-a-long-random-local-development-key",
        "replace-with-a-local-database-password",
        "replace-with-a-strong-demo-password",
    ]:
        text = text.replace(placeholder, secrets.token_urlsafe(32))
    # Local development only: turn debug on explicitly (the app defaults to off).
    text = text.replace("DJANGO_DEBUG=false", "DJANGO_DEBUG=true")
    path.write_text(text)
    path.chmod(0o600)
    print("Created .env with random local secrets. Demo accounts use DEMO_PASSWORD from that file.")
