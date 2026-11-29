/**
 * Past days open read only (Ishan 2026-11-29, ADR-035). `useEditLock()` tells a component whether its edit
 * controls should be off: they are while viewing a day before the latest BlueTide count, until "Edit" in the
 * banner is confirmed with the four-box warning. The API refuses such changes too (409 past_day_read_only),
 * so a control that's missed still can't change anything by accident.
 * Uploads and undo are never available on a past day (`isPast`): they always act on the latest data.
 */
import { useHealth } from "../api/health";
import { usePastEditOn, useViewDate } from "./viewDate";

export const READ_ONLY_HINT =
  "Read only: you're viewing a past day. Use Edit in the yellow strip to change things, or go back to the latest count.";

export function useEditLock(): { isPast: boolean; locked: boolean; hint: string | undefined } {
  const view = useViewDate();
  const editing = usePastEditOn();
  const { data } = useHealth();
  const isPast = Boolean(view && data?.data_date && view < data.data_date);
  const locked = isPast && !editing;
  return { isPast, locked, hint: locked ? READ_ONLY_HINT : undefined };
}

/** The BlueTide count behind a day: the newest one before it (health lists the counts that can be viewed). */
export function countFor(
  day: string,
  counts: string[] | undefined,
  latest: string | null | undefined,
) {
  const before = (counts ?? []).filter((c) => c < day);
  return before.length ? before[before.length - 1] : (latest ?? null);
}
