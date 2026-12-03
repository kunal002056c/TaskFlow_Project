"""Entry point.  Run:  python main.py   (see README.md)"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

try:
    from tracker import cli
    from tracker.manager import TaskManager
    from tracker.models import ValidationError, validate_date
    from tracker.storage import StorageError
except ModuleNotFoundError as error:
    sys.exit(f"Missing library '{error.name}'. Run: python -m pip install -r requirements.txt")


def main() -> int:
    parser = argparse.ArgumentParser(description="TaskFlow productivity tracker")
    parser.add_argument("--data", type=Path, default=BASE / "data" / "tasks.json",
                        help="JSON file that holds the tasks")
    parser.add_argument("--charts", type=Path, default=BASE / "charts",
                        help="folder for chart images")
    parser.add_argument("--today", help="treat this date (YYYY-MM-DD) as today")
    parser.add_argument("--sample", action="store_true",
                        help="replace the data file with the sample records")
    args = parser.parse_args()

    try:
        today = validate_date(args.today, "--today") if args.today else None
        if args.sample:
            sample = BASE / "data" / "sample_tasks.json"
            if args.data.resolve() == sample.resolve():
                parser.error("--sample cannot overwrite the sample file itself")
            if args.data.exists():
                number = 1  # never overwrite an earlier backup
                while (backup := args.data.with_name(f"{args.data.name}.{number}.bak")).exists():
                    number += 1
                shutil.copyfile(args.data, backup)
                print(f"Existing data backed up to {backup}")
            args.data.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(sample, args.data)
            print("Sample records loaded.")
        manager = TaskManager(args.data, today)
    except (ValidationError, StorageError, OSError) as error:
        print(f"Error: {error}")
        return 1

    cli.run(manager, args.charts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
