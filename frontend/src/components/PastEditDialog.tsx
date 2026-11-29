/**
 * The warning before editing on a past day (Ishan 2026-11-29, ADR-035): "a very strict warning ... require it to
 * check off 3-4 boxes and say that it can cause errors". All four boxes must be ticked before "Turn on editing"
 * works. Editing then stays on for that day in this tab only, and goes off on another day, Back to latest count, Stop
 * editing or a reload. The API refuses past-day changes without it too (409 past_day_read_only).
 */
import { useState } from "react";
import { formatShortDate } from "../lib/dates";
import { Dialog } from "./Dialog";

interface Props {
  open: boolean;
  /** The past day being viewed ("YYYY-MM-DD"). */
  day: string;
  onClose: () => void;
  onConfirm: () => void;
}

export function PastEditDialog({ open, day, onClose, onConfirm }: Props) {
  const d = formatShortDate(day);
  const boxes = [
    `My changes apply to what the app knows now, so today's numbers can change too, not just ${d}'s.`,
    `Dates I enter are checked against ${d}, so a date that has already passed can be accepted here and then not be counted today.`,
    `${d} uses an older BlueTide upload: a PO or item I change may since have been received, changed or removed.`,
    "This can cause errors in the numbers, and every change I make is recorded under my name on the Activity page.",
  ];
  // The boxes start empty every time: the caller remounts this dialog each time it opens (key).
  const [ticked, setTicked] = useState<boolean[]>(boxes.map(() => false));
  const all = ticked.every(Boolean);

  return (
    <Dialog open={open} title="Edit while viewing a past day?" onClose={onClose}>
      <div className="space-y-4">
        <p className="rounded-md border-l-4 border-red bg-red-tint px-3 py-2 font-semibold text-red">
          <span aria-hidden="true">⚠ </span>Editing a past day can cause errors. Only do it if
          you're sure, and check today's numbers afterwards.
        </p>
        <fieldset className="space-y-3">
          <legend className="text-sm font-semibold">Tick all four to turn editing on:</legend>
          {boxes.map((text, i) => (
            <label key={i} className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={ticked[i]}
                onChange={(e) =>
                  setTicked((now) => now.map((v, j) => (j === i ? e.target.checked : v)))
                }
                className="mt-0.5 h-4 w-4 shrink-0"
              />
              <span>I understand: {text}</span>
            </label>
          ))}
        </fieldset>
        <p className="text-sm text-fog">
          Editing stays on for {d} in this tab only. It goes off when you pick another day, go back
          to the latest count, press Stop editing or reload the page.
        </p>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            disabled={!all}
            onClick={onConfirm}
            className="rounded-md bg-red px-4 py-2 font-semibold text-hull disabled:cursor-not-allowed disabled:opacity-50"
          >
            Turn on editing
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-rope px-4 py-2 font-semibold hover:bg-ice"
          >
            Cancel
          </button>
        </div>
      </div>
    </Dialog>
  );
}
