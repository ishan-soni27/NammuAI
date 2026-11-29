/**
 * The day being viewed. Null means the default day: the day after BlueTide's latest stock count (ADR-037),
 * from the server. "See today" in the header sets it to Boston's calendar date (also from the server), and
 * "View as of" (ADR-034, ADR-035) to any day from the oldest BlueTide files kept (a year back) to today.
 *
 * Kept for this browser tab only (sessionStorage), so a new visit always opens on the latest count.
 * api/client.ts sends it as X-As-Of on every request and DownloadLink adds ?as_of=, so the server
 * computes everything for that day; edits made while viewing are dated by it too.
 * Storage can be blocked (private mode), so every access is wrapped; then the view lasts until reload.
 *
 * A PAST day (before the latest BlueTide count; ADR-035) opens read only. "Edit" in the banner, after the
 * four-box warning (Ishan 2026-11-29), turns editing on for that day in this tab. It's kept in memory only,
 * so it goes off when the day changes, on "Back to latest count", or on a reload; the client then sends
 * X-Past-Edit: confirmed with each change, which the API requires on a past day.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useSyncExternalStore } from "react";

const STORAGE_KEY = "kestrel-bay.view-as-of";
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const listeners = new Set<() => void>();

function read(): string | null {
  try {
    const value = window.sessionStorage.getItem(STORAGE_KEY);
    return value && ISO_DATE.test(value) ? value : null;
  } catch {
    return null;
  }
}

let current: string | null = read();
let pastEditFor: string | null = null; // the past day editing was turned on for (memory only)

/** The day being viewed ("YYYY-MM-DD"), or null for the default day (the latest count's). */
export function getViewDate(): string | null {
  return current;
}

function store(value: string | null): void {
  current = value;
  pastEditFor = null; // a new day always opens read only
  try {
    if (value) window.sessionStorage.setItem(STORAGE_KEY, value);
    else window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage blocked: the view lasts until the page reloads.
  }
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The day being viewed, re-rendering when it changes. */
export function useViewDate(): string | null {
  return useSyncExternalStore(subscribe, getViewDate, getViewDate);
}

/** True once editing was turned on for the past day being viewed. */
export function getPastEditOn(): boolean {
  return pastEditFor !== null && pastEditFor === current;
}

export function usePastEditOn(): boolean {
  return useSyncExternalStore(subscribe, getPastEditOn, getPastEditOn);
}

/** Turn editing on (after the warning) or off for the past day being viewed. */
export function setPastEdit(on: boolean): void {
  pastEditFor = on ? current : null;
  for (const listener of listeners) listener();
}

/** Change the day being viewed (null = back to the latest count) and reload every number for it. */
export function useSetViewDate(): (value: string | null) => void {
  const client = useQueryClient();
  return useCallback(
    (value: string | null) => {
      const next = value && ISO_DATE.test(value) ? value : null;
      if (next === current) return;
      store(next);
      // Every number depends on the day; health doesn't (it always reports the default day, today and the count).
      void client.resetQueries({ predicate: (q) => q.queryKey[0] !== "health" });
    },
    [client],
  );
}
