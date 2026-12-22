"""Safe online SQLite backup utility with retention cleanup for EDULERT.

Usage:
    python scripts/backup_db.py
    python scripts/backup_db.py /data/backups --keep 14
    # Automated daily cron example (02:00 UTC):
    #   0 2 * * * EDULERT_DB_PATH=/data/edulert.db python /app/scripts/backup_db.py /data/backups --keep 14
"""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("EDULERT_DB_PATH", "edulert.db"))


def main() -> None:
    args = sys.argv[1:]
    keep = 14
    out_dir = Path("backups")
    idx = 0
    while idx < len(args):
        if args[idx] == "--keep" and idx + 1 < len(args):
            keep = max(1, int(args[idx + 1]))
            idx += 2
        else:
            out_dir = Path(args[idx])
            idx += 1

    if not DEFAULT_DB.exists():
        print(f"Database not found at: {DEFAULT_DB}", file=sys.stderr)
        sys.exit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = out_dir / f"edulert_backup_{stamp}.db"

    src_conn = sqlite3.connect(str(DEFAULT_DB))
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    # Prune oldest backups beyond retention limit
    backups = sorted(out_dir.glob("edulert_backup_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old in backups[keep:]:
        try:
            old.unlink()
            removed += 1
        except Exception:
            pass

    print(f"Backup created: {dest} ({dest.stat().st_size:,} bytes) | retained={min(len(backups), keep)} | pruned={removed}")


if __name__ == "__main__":
    main()
