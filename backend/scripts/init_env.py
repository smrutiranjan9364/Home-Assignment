"""Create backend/.env (random secrets) and frontend/.env once; never overwrites existing files."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent  # backend/
frontend = root.parent / "frontend"
path = root / ".env"
if path.exists():
    print("backend/.env already exists; kept unchanged.")
else:
    text = (root / ".env.example").read_text()
    for placeholder in [
        "replace-with-a-long-random-local-development-key",
        "replace-with-a-local-database-password",
        "replace-with-a-strong-demo-password",
        "replace-with-a-local-mqtt-password",
    ]:
        text = text.replace(placeholder, secrets.token_urlsafe(32))
    # Local development only: turn debug on explicitly (the app defaults to off).
    text = text.replace("DJANGO_DEBUG=false", "DJANGO_DEBUG=true")
    path.write_text(text)
    path.chmod(0o600)
    print("Created backend/.env with random local secrets. Demo accounts use DEMO_PASSWORD from that file.")

front_path = frontend / ".env"
if frontend.is_dir() and not front_path.exists():
    demo = next(
        (line.split("=", 1)[1] for line in path.read_text().splitlines() if line.startswith("DEMO_PASSWORD=")),
        "",
    )
    front_text = (frontend / ".env.example").read_text().replace("DEMO_PASSWORD=", f"DEMO_PASSWORD={demo}")
    front_path.write_text(front_text)
    front_path.chmod(0o600)
    print("Created frontend/.env.")
