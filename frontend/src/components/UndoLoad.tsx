/**
 * "Undo the last load" (ADR-035; Ishan 2026-11-29: "Will I be able to delete and remove it from the system?").
 * Puts back the files of the load before it (stock, open POs and sales history), as a new load; the undone load
 * stays in the log, marked "undone". What Dana told the app (lead times, PO dates, notes, pallets) isn't touched.
 * A confirm step with a box to tick, because it replaces BlueTide's data for every page.
 * Fed by: GET /loads/undo. Writes: POST /loads/undo with the latest load's id (a stale page is refused).
 */
import { useState } from "react";
import { useUndoLastLoad, useUndoPreview } from "../api/queries";
import type { LoadBrief } from "../api/types";
import { formatShortDate, formatTimestamp } from "../lib/dates";
import { quietButton } from "../lib/ui";
import { Dialog } from "./Dialog";

function describe(load: LoadBrief): string {
  const count = load.snapshot_date
    ? `BlueTide's count of ${formatShortDate(load.snapshot_date)}`
    : "";
  const when = load.loaded_at
    ? `, loaded ${formatTimestamp(load.loaded_at)} by ${load.loaded_by}`
    : "";
  return `load #${load.load_run_id} (${count}${when})`;
}

export function UndoLoad({ disabled }: { disabled: boolean }) {
  const preview = useUndoPreview();
  const undo = useUndoLastLoad();
  const [asking, setAsking] = useState(false);
  const [sure, setSure] = useState(false);
  const p = preview.data;
  if (!p) return null;
  if (!p.possible || !p.undo || !p.restore) {
    return <p className="text-sm text-fog">Undo the last load: {p.reason}</p>;
  }
  const { undo: last, restore } = p;

  return (
    <div className="space-y-2">
      <p className="text-sm">
        Loaded the wrong files? Undo puts back {describe(restore)}. The last one, {describe(last)},
        stays in the log, marked undone.
      </p>
      <button
        type="button"
        disabled={disabled || undo.isPending}
        onClick={() => {
          setSure(false);
          setAsking(true);
        }}
        className={`${quietButton} disabled:cursor-not-allowed disabled:opacity-50`}
      >
        Undo load #{last.load_run_id}
      </button>
      <Dialog
        open={asking}
        title={`Undo load #${last.load_run_id}?`}
        onClose={() => setAsking(false)}
      >
        <div className="space-y-4">
          <p>
            Every page will use {describe(restore)} again: its stock, open POs and sales history.
            Any sales lines that came in with load #{last.load_run_id} are dropped.
          </p>
          <p className="text-sm text-fog">
            Your lead times, PO dates, handled notes and cases per pallet aren't touched. Load #
            {last.load_run_id} stays on the Activity page, marked undone.
          </p>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={sure}
              onChange={(e) => setSure(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0"
            />
            <span>
              I understand this replaces BlueTide's data on every page with load #
              {restore.load_run_id}'s.
            </span>
          </label>
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={!sure || undo.isPending}
              onClick={() =>
                undo.mutate(
                  { load_run_id: last.load_run_id },
                  { onSettled: () => setAsking(false) },
                )
              }
              className="rounded-md bg-red px-4 py-2 font-semibold text-hull disabled:cursor-not-allowed disabled:opacity-50"
            >
              {undo.isPending
                ? "Undoing… (this can take a minute)"
                : `Undo load #${last.load_run_id}`}
            </button>
            <button
              type="button"
              onClick={() => setAsking(false)}
              className="rounded-md border border-rope px-4 py-2 font-semibold hover:bg-ice"
            >
              Cancel
            </button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
