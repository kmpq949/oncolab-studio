"""Cross-platform local launcher for OncoLab Studio (binds strictly to 127.0.0.1 by default)."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _find_available_port(host: str, preferred: int) -> int:
    for p in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch OncoLab Studio locally (127.0.0.1).")
    parser.add_argument("--host", default=os.environ.get("ONCOLAB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("ONCOLAB_PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the browser.")
    args = parser.parse_args()

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            f"[SECURITY WARNING] Non-localhost bind requested ({args.host}). "
            "Ensure an approved enterprise reverse proxy and ONCOLAB_AUTH_TOKEN are configured."
        )

    from backend import __release_name__

    port = _find_available_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    print("=" * 72)
    print(f"  {__release_name__}")
    print("  Designation: Research Use Only (Local-First Processing)")
    print(f"  Local URL  : {url}")
    print("=" * 72)

    if not args.no_browser:
        def _open() -> None:
            time.sleep(1.5)
            webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()

    import uvicorn

    uvicorn.run("backend.api.app:app", host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    main()
