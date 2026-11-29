"""Clear test and setup noise from the Activity logs (ADR-036). See backend/app/services/housekeeping.py.

Dry run by default (prints what it would remove). Run from backend/ with its virtualenv:
    python ../scripts/clean_activity.py --loads 1,3,4,5,6,7,8,9,10            # dry run
    python ../scripts/clean_activity.py --loads 1,3,4,5,6,7,8,9,10 --apply    # remove, in one transaction
DATABASE_URL comes from backend/.env (the session pooler, as for migrations).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db.session import get_engine  # noqa: E402
from app.services.housekeeping import clean_activity  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--loads", default="", help="setup load ids to remove, comma-separated")
    parser.add_argument("--apply", action="store_true", help="remove (otherwise a dry run)")
    args = parser.parse_args()
    loads = [int(x) for x in args.loads.split(",") if x.strip()]
    with get_engine().begin() as conn:
        out = clean_activity(conn, loads, apply=args.apply)
        if out.refused:
            print("Refused, nothing removed:\n  " + "\n  ".join(out.refused))
            return 1
        verb = "Removed" if args.apply else "Would remove"
        print(
            f"{verb}: {out.audit_rows} change records, {out.uploads} uploads ({out.upload_files} files), "
            f"loads {out.load_runs} ({out.load_inputs} stored files, {out.data_issues} notes, {out.raw_rows} raw rows), "
            f"{out.events} events, {out.requests} request records."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
