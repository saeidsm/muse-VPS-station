#!/usr/bin/env python3
"""Build the self-contained install-muse-host.sh from src/install-template.sh + src/hub.py.

The installer embeds hub.py as base64, so a single file is enough to install or update
a server. Run this after editing src/hub.py or src/install-template.sh:
    python3 tools/build_installer.py
"""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "@@HUB_B64@@"


def main() -> None:
    template = (ROOT / "src" / "install-template.sh").read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise SystemExit(f"src/install-template.sh must contain exactly one {PLACEHOLDER}")
    hub_bytes = (ROOT / "src" / "hub.py").read_bytes()
    encoded = base64.encodebytes(hub_bytes).decode("ascii").strip()
    out = template.replace(PLACEHOLDER, encoded)
    target = ROOT / "install-muse-host.sh"
    target.write_text(out, encoding="utf-8")
    os.chmod(target, 0o755)
    for name in ("src/hub.py", "install-muse-host.sh"):
        digest = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        print(f"{digest}  {name}")


if __name__ == "__main__":
    main()
