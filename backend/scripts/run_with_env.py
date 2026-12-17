"""Load the local .env and run a command, e.g. (from backend/) python scripts/run_with_env.py .venv/bin/python manage.py check."""

import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent  # backend/
for line in (root / ".env").read_text().splitlines():
    if line.strip() and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())
if len(sys.argv) == 1:
    raise SystemExit("Pass the command to run.")
try:
    raise SystemExit(subprocess.call(sys.argv[1:], cwd=root))
except KeyboardInterrupt:
    raise SystemExit(130) from None
