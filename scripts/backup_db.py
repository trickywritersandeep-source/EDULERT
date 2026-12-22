"""Safe online SQLite backup utility for EDULERT.

Usage:
    python scripts/backup_db.py
    EDULERT_DB_PATH=/data/edulert.db python scripts/backup_db.py /data/backups
"""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("EDULERT_DB_PATH", "edulert.db"))
DEFAULT_OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("backups")


def main() -> None:
    if not DEFAULT_DB.exists():
        print(f"Database not found at: {DEFAULT_DB}", file=sys.stderr)
        sys.exit(1)

    DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = DEFAULT_OUT / f"edulert_backup_{stamp}.db"

    src_conn = sqlite3.connect(str(DEFAULT_DB))
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    print(f"Backup created successfully: {dest} ({dest.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
