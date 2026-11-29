/**
 * The top bar on every page: the app name, the day the numbers are for ("Monday, November 16, 2026"),
 * how old BlueTide's stock count is, the page links, the "view as of" switch and who is using the app.
 * The app opens on the day after BlueTide's latest count (ADR-037). "See today" switches to Boston's
 * calendar date from the API (ADR-034, never the browser clock), where stock since the count is
 * estimated. "View as of" (Ishan 2026-11-26) picks any day, for this browser tab only (lib/viewDate.ts):
 * back to the oldest BlueTide files kept, a year (ADR-035), and up to today. A day before the latest count
 * is a past day, from the count that was current then, and opens read only.
 * Below the bar, DateBanners says which day is shown when it isn't the latest count's.
 * Fed by: GET /api/v1/health → as_of, calendar_today, snapshot_date, data_date, history_from, count_dates,
 * calendar_days_since_count, stale_after_days, very_stale_after_days; lib/actor.ts.
 */
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Link } from "react-router";
import { useHealth } from "../api/health";
import { formatLongDate, formatShortDate } from "../lib/dates";
import { countFor, useEditLock } from "../lib/editLock";
import { countAge, daysBetween } from "../lib/format";
import { setPastEdit, usePastEditOn, useSetViewDate, useViewDate } from "../lib/viewDate";
import { PastEditDialog } from "./PastEditDialog";

const LINKS = [
  { to: "/", label: "Monday" },
  { to: "/on-the-way", label: "On the way" },
  { to: "/suppliers", label: "Suppliers" },
  { to: "/harbor", label: "Harbor" },
  { to: "/data", label: "Data" },
  { to: "/activity", label: "Activity" },
] as const;

interface AppHeaderProps {
  actor: string;
  onChangeActor: () => void;
}

/** A view date that is the default day, or one the server would refuse (before the oldest files kept, or
 * after today), goes back to the latest count. */
function useKeepViewInRange(defaultDay?: string, last?: string, earliest?: string | null) {
  const view = useViewDate();
  const setView = useSetViewDate();
  useEffect(() => {
    if (!view || !defaultDay || !last) return;
    if (view === defaultDay || view > last || (earliest && view < earliest)) setView(null);
  }, [view, defaultDay, last, earliest, setView]);
}

/** Boston's calendar date from the server (older APIs without the field: the default day). */
function calendarToday(data: { as_of: string; calendar_today?: string } | undefined) {
  return data ? (data.calendar_today ?? data.as_of) : undefined;
}

const stripButton = "rounded-md border border-ink px-2.5 py-0.5 font-semibold hover:bg-hull";

export function AppHeader({ actor, onChangeActor }: AppHeaderProps) {
  const { data } = useHealth();
  const view = useViewDate();
  const setView = useSetViewDate();
  const earliest = data?.history_from ?? data?.data_date ?? data?.as_of;
  const today = calendarToday(data);
  const last = today && data && today > data.as_of ? today : data?.as_of; // the last day you can view
  useKeepViewInRange(data?.as_of, last, earliest);
  const shown = view ?? data?.as_of;
  // The count behind the day shown: the newest before it (a past day has an older one).
  const count = shown ? countFor(shown, data?.count_dates, data?.snapshot_date) : null;
  // "See today" (ADR-037): only when today isn't the default day, and today isn't already shown.
  const seeToday = data && today && today !== data.as_of && shown !== today ? today : null;

  return (
    <header className="border-b border-rope bg-hull">
      <div className="mx-auto flex max-w-7xl flex-wrap items-baseline justify-between gap-x-6 gap-y-1 px-4 pt-3 sm:px-6">
        <Link to="/" className="text-lg font-bold text-ink">
          Kestrel Bay ordering
        </Link>
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <p className="text-fog">
            {shown ? formatLongDate(shown) : " "}
            {shown && count && (
              <span className="text-sm">
                {" "}
                · BlueTide count of {formatShortDate(count)} ({countAge(daysBetween(count, shown))})
              </span>
            )}
          </p>
          {seeToday && (
            <button
              type="button"
              onClick={() => setView(seeToday)}
              className="rounded-md border border-rope bg-hull px-2 py-0.5 text-sm text-fog hover:border-ink hover:text-ink"
            >
              See today ({formatShortDate(seeToday)})
            </button>
          )}
        </div>
      </div>
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 pb-2 pt-2 sm:px-6">
        <nav aria-label="Pages" className="-mx-2 flex flex-wrap">
          {LINKS.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.to === "/"}
              className={({ isActive }) =>
                `rounded-md px-2 py-1 ${isActive ? "font-semibold text-ink underline underline-offset-4" : "text-fog hover:text-ink"}`
              }
            >
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-fog">
          {data && earliest && last && earliest < last && (
            <label className="inline-flex items-center gap-1.5">
              View as of
              <input
                type="date"
                value={shown ?? ""}
                min={earliest}
                max={last}
                onChange={(e) => {
                  const value = e.target.value;
                  if (!value || value === data.as_of) setView(null);
                  else if (value >= earliest && value <= last) setView(value);
                }}
                className={`rounded border px-1.5 py-0.5 text-ink ${view ? "border-yellow bg-yellow-tint font-semibold" : "border-rope bg-hull"}`}
              />
            </label>
          )}
          <p>
            Using as: <span className="font-semibold text-ink">{actor}</span> ·{" "}
            <button
              type="button"
              onClick={onChangeActor}
              className="underline underline-offset-2 hover:text-ink"
            >
              change
            </button>
          </p>
        </div>
      </div>
    </header>
  );
}

/**
 * The strips under the header (ADR-034, ADR-035, ADR-037). The default view (the day after the latest count)
 * shows none.
 *   - a PAST day (before the latest count): yellow "Viewing a past day … Read only" with Edit (the
 *     four-box warning) and Back to latest count; once editing is on, red "Editing a past day" with Stop
 *     editing;
 *   - TODAY ("See today", Boston's date): "Showing today, …: N days after BlueTide's latest count", with
 *     Back to latest count. It carries the stale-data warning too: "Upload this week's files" once the count
 *     is older than stale_after_days, and red after very_stale_after_days (calendar days since the count);
 *   - another day after the count (picked in "View as of"): yellow "Viewing as of …", with Back to latest count.
 */
export function DateBanners() {
  const { data } = useHealth();
  const view = useViewDate();
  const setView = useSetViewDate();
  const editing = usePastEditOn();
  const { isPast } = useEditLock();
  const [warning, setWarning] = useState(false);
  if (!data || !view || view === data.as_of) return null;

  const back = (
    <button type="button" onClick={() => setView(null)} className={stripButton}>
      Back to latest count
    </button>
  );

  if (isPast) {
    const count = countFor(view, data.count_dates, data.snapshot_date);
    if (editing) {
      return (
        <Strip tone="red" label="Editing a past day">
          <span>
            <span aria-hidden="true">⚠ </span>
            <span className="font-semibold">
              Editing a past day ({formatShortDate(view)}).
            </span>{" "}
            Changes apply to what the app knows now and can change today's numbers too. Every change
            is recorded.
          </span>
          <span className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setPastEdit(false)}
              className="rounded-md border border-red bg-hull px-2.5 py-0.5 font-semibold"
            >
              Stop editing
            </button>
            {back}
          </span>
        </Strip>
      );
    }
    return (
      <Strip tone="yellow" label="Viewing a past day, read only">
        <span>
          <span className="font-semibold">Viewing a past day: {formatLongDate(view)}</span>, from
          BlueTide's count of {count ? formatShortDate(count) : "?"} (the latest is{" "}
          {data.snapshot_date ? formatShortDate(data.snapshot_date) : "?"}).{" "}
          <span className="font-semibold">Read only.</span>
        </span>
        <span className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setWarning(true)} className={stripButton}>
            Edit
          </button>
          {back}
        </span>
        <PastEditDialog
          key={warning ? "open" : "closed"}
          open={warning}
          day={view}
          onClose={() => setWarning(false)}
          onConfirm={() => {
            setPastEdit(true);
            setWarning(false);
          }}
        />
      </Strip>
    );
  }

  const daysAfter = data.snapshot_date ? daysBetween(data.snapshot_date, view) : null;
  const after =
    daysAfter === null
      ? ""
      : `: ${daysAfter} ${daysAfter === 1 ? "day" : "days"} after BlueTide's latest count`;

  if (view === calendarToday(data)) {
    // The stale-data warning lives here (ADR-037): the default view never shows one.
    const age = data.calendar_days_since_count ?? daysAfter ?? 0;
    const stale = data.stale_after_days ? age > data.stale_after_days : false;
    const veryStale = data.very_stale_after_days ? age > data.very_stale_after_days : false;
    return (
      <Strip tone={veryStale ? "red" : "yellow"} label="Showing today">
        <span>
          {veryStale && <span aria-hidden="true">⚠ </span>}
          <span className="font-semibold">
            Showing today, {formatShortDate(view)}
            {after}.
          </span>{" "}
          Stock since then is estimated.
          {veryStale ? " After two weeks the estimate can be well off." : ""}
        </span>
        <span className="flex flex-wrap gap-2">
          {stale && (
            <Link to="/data" className={stripButton}>
              Upload this week's files
            </Link>
          )}
          {back}
        </span>
      </Strip>
    );
  }

  return (
    <Strip tone="yellow" label="Viewing another day">
      <span>
        <span className="font-semibold">
          Viewing as of {formatLongDate(view)}
          {after}.
        </span>{" "}
        Stock since then is estimated. The numbers, and any change you make, use that day.
      </span>
      {back}
    </Strip>
  );
}

function Strip({
  tone,
  label,
  children,
}: {
  tone: "yellow" | "red";
  label: string;
  children: ReactNode;
}) {
  const colours =
    tone === "red" ? "border-red bg-red-tint text-red" : "border-yellow bg-yellow-tint text-ink";
  return (
    <div role="status" aria-label={label} className={`border-b-2 ${colours}`}>
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-2 text-sm sm:px-6">
        {children}
      </div>
    </div>
  );
}
