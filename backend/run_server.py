"""Resilient local server entrypoint for BG3 Viet Hoa Studio (console & windowless pythonw/vbs safe)."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))


def _ensure_valid_stdio() -> None:
    """Prevent uvicorn logging crashes under pythonw.exe / hidden WScript where stdout/stderr can be None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")


def main() -> int:
    _ensure_valid_stdio()
    host = os.environ.get("BG3_HOST", "127.0.0.1").strip() or "127.0.0.1"
    try:
        port = int(os.environ.get("BG3_PORT", "8765").strip() or "8765")
    except ValueError:
        port = 8765

    try:
        import uvicorn
        import backend.main  # noqa: F401

        uvicorn.run(
            "backend.main:app",
            host=host,
            port=port,
            log_level="warning",
        )
        return 0
    except Exception:
        log_dir = APP_ROOT / "data"
        log_dir.mkdir(parents=True, exist_ok=True)
        err_text = traceback.format_exc()
        try:
            (log_dir / "startup_error.log").write_text(err_text, encoding="utf-8")
        except Exception:
            pass
        try:
            sys.stderr.write(err_text + "\n")
            sys.stderr.flush()
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
