"""
PathSense — prepare a clean environment for a repeated-traversal experiment.

The Path Memory database accumulates records from every test, demo and
verification run. Those must not contaminate a real field experiment: a hazard
written by an indoor verification pass sits at a WiFi-derived position with a
large covariance and can associate loosely with anything nearby.

This script NEVER deletes blindly. It moves the existing database aside with a
timestamped name and lets the backend create a fresh one on next start. The old
database is always recoverable, and --restore puts it back.

    python research/experiments/reset_experiment.py --status
    python research/experiments/reset_experiment.py --reset
    python research/experiments/reset_experiment.py --restore <backup-name>

The traversal log directory is handled the same way.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DB = REPO / "backend" / "data" / "path_memory.db"
BACKUP_DIR = REPO / "backend" / "data" / "backups"
DEFAULT_LOGS = Path(r"C:\DOW\PathSense_research\traversals")


def db_summary(path: Path) -> str:
    if not path.exists():
        return "  (no database file - the backend will create one on start)"
    try:
        c = sqlite3.connect(str(path))
        n = c.execute("SELECT COUNT(*) FROM hazards").fetchone()[0]
        obs = c.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        by_src = c.execute(
            "SELECT source, COUNT(*) FROM hazards GROUP BY source").fetchall()
        by_status = c.execute(
            "SELECT status, COUNT(*) FROM hazards GROUP BY status").fetchall()
        c.close()
        return (f"  hazards: {n}   observations: {obs}\n"
                f"  by source: {dict(by_src)}\n"
                f"  by status: {dict(by_status)}")
    except Exception as exc:                                  # noqa: BLE001
        return f"  (unreadable: {exc})"


def status(logs: Path) -> None:
    print(f"database: {DB}")
    print(db_summary(DB))
    print(f"\ntraversal logs: {logs}")
    if logs.exists():
        files = sorted(logs.glob("*.jsonl"))
        gt = logs / "ground_truth.json"
        print(f"  {len(files)} traversal log(s): {[f.stem for f in files] or 'none'}")
        print(f"  ground truth: {'present' if gt.exists() else 'ABSENT'}")
    else:
        print("  (directory does not exist yet - it is created on first write)")
    print(f"\nbackups: {BACKUP_DIR}")
    if BACKUP_DIR.exists():
        for b in sorted(BACKUP_DIR.glob("path_memory_*.db")):
            print(f"  {b.name}  ({b.stat().st_size} bytes)")
    else:
        print("  (none yet)")


def reset(logs: Path, keep_logs: bool) -> None:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    if DB.exists():
        dest = BACKUP_DIR / f"path_memory_{stamp}.db"
        try:
            shutil.move(str(DB), str(dest))
        except PermissionError:
            raise SystemExit(
                "\nCANNOT RESET: the database is open by another process.\n"
                "The backend holds it while running, so stop the backend first:\n\n"
                "    (close the uvicorn window, or)\n"
                "    taskkill /IM python.exe /F\n\n"
                "then re-run:\n\n"
                "    python research/experiments/reset_experiment.py --reset\n\n"
                "Nothing was changed.")
        print(f"database moved aside -> {dest}")
        # SQLite side files, if the backend was stopped uncleanly
        for suffix in ("-wal", "-shm"):
            side = Path(str(DB) + suffix)
            if side.exists():
                side.rename(BACKUP_DIR / f"path_memory_{stamp}.db{suffix}")
        print("a fresh, empty database will be created when the backend starts")
    else:
        print("no existing database - nothing to move")

    if not keep_logs and logs.exists():
        files = list(logs.glob("*.jsonl")) + list(logs.glob("ground_truth.json"))
        if files:
            dest = logs / f"_archived_{stamp}"
            dest.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.move(str(f), str(dest / f.name))
            print(f"archived {len(files)} log file(s) -> {dest}")
        else:
            print("traversal log directory already empty")
    elif keep_logs:
        print("traversal logs left in place (--keep-logs)")

    print("\nREADY. Start the backend and begin the survey walk.")


def restore(name: str) -> None:
    src = BACKUP_DIR / name
    if not src.exists():
        raise SystemExit(f"backup not found: {src}")
    if DB.exists():
        stamp = time.strftime("%Y%m%d_%H%M%S")
        shutil.move(str(DB), str(BACKUP_DIR / f"path_memory_replaced_{stamp}.db"))
    shutil.copy2(str(src), str(DB))
    print(f"restored {src.name} -> {DB}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--restore", default="")
    ap.add_argument("--keep-logs", action="store_true")
    ap.add_argument("--logs", default=str(DEFAULT_LOGS))
    args = ap.parse_args()

    logs = Path(args.logs)
    if args.restore:
        restore(args.restore)
    elif args.reset:
        reset(logs, args.keep_logs)
        print()
        status(logs)
    else:
        status(logs)


if __name__ == "__main__":
    main()
