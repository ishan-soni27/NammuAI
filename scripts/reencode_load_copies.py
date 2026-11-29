"""Re-encode the stored load copies (load_inputs, ADR-035) with the current encoder.

The first copies on live (made 2026-11-29, before fe99893) stored every row hash because the rows came back from
raw_rows in Postgres' key order: about 1.06 MB a load instead of 0.36 MB. This rewrites each copy only if the new
encoding is smaller AND decodes to exactly the same rows (values, line numbers, origins, row hashes). It changes
no numbers anywhere: load_inputs is a log table, read only to rebuild past days and for undo.

Dry run by default (prints what it would do). Run from backend/ with its virtualenv:
    python ../scripts/reencode_load_copies.py            # dry run
    python ../scripts/reencode_load_copies.py --apply    # write, in one transaction
DATABASE_URL comes from backend/.env (the session pooler, as for migrations).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import create_engine, text  # noqa: E402

from app.config.settings import get_settings  # noqa: E402
from app.loader.history import decode_file, encode_file  # noqa: E402


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    engine = create_engine(get_settings().database_url)
    before = after = rewritten = 0
    with engine.begin() as conn:
        rows = conn.execute(
            text("SELECT load_run_id, slot, file_name, sha256, content FROM load_inputs ORDER BY 1, 2")
        ).all()
        for run_id, slot, name, sha, content in rows:
            old = decode_file(bytes(content), slot, name, sha)
            new_content = encode_file(old)
            new = decode_file(new_content, slot, name, sha)
            same = [(r.source, r.data, r.row_hash) for r in new.records] == [
                (r.source, r.data, r.row_hash) for r in old.records
            ]
            if not same:
                print(f"load #{run_id} {slot}: re-encoding would change rows; left as is")
                before += len(content)
                after += len(content)
                continue
            smaller = len(new_content) < len(content)
            before += len(content)
            after += len(new_content) if smaller else len(content)
            if smaller:
                rewritten += 1
                print(f"load #{run_id} {slot}: {len(content):,} -> {len(new_content):,} bytes")
                if apply:
                    conn.execute(
                        text("UPDATE load_inputs SET content = :c WHERE load_run_id = :r AND slot = :s"),
                        {"c": new_content, "r": run_id, "s": slot},
                    )
        if not apply:
            conn.rollback()
    verb = "rewrote" if apply else "would rewrite"
    print(f"{verb} {rewritten} copies: {before / 1e6:.2f} MB -> {after / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
