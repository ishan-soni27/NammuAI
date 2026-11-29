/**
 * Activity (BUILD_PROMPT §9.4; Ishan 2026-11-29, ADR-036): "Activity should only represent imports and exports and
 * other changes." Three lists, newest first, nothing editable:
 *   - Imports: BlueTide files uploaded on the website or loaded from the laptop, and what happened to them;
 *   - Downloads: who downloaded which list for Excel, and for which day;
 *   - Changes: what someone changed in the app (dates, notes, settings, the Harbor table), before and after.
 * No code activity: errors and technical events are still logged for debugging, just not shown here.
 * Fed by: GET /activity/imports, GET /audit-log.
 */
import type { ReactNode } from "react";
import { useAuditLog, useImportActivity } from "../api/queries";
import type { AuditEntry, ImportActivity } from "../api/types";
import { QueryState } from "../components/QueryState";
import { formatShortDate, formatTimestamp } from "../lib/dates";

const ACTION: Record<string, string> = {
  "handled.create": "Marked as handled",
  "handled.clear": "Cleared a handled note",
  "po_eta.set": "Set an arrival date",
  "po_eta.clear": "Cleared an arrival date",
  "vendor_settings.update": "Changed supplier terms",
  "item_settings.update": "Changed item settings",
  "harbor_storage.add": "Added to the Harbor table",
  "harbor_storage.delete": "Removed from the Harbor table",
};

const LISTS: Record<string, string> = {
  "order-list": "What to order",
  "stuck-list": "What you're stuck with",
  "purchase-orders": "On the way",
  "data-notes": "Data notes",
  "harbor-storage": "Harbor storage",
};

const FIELDS: Record<string, string> = {
  eta: "arrival date",
  qty: "quantity",
  note: "note",
  lead_time_days: "days to arrive",
  safety_days: "cushion days",
  order_cycle_days: "days between orders",
  lifecycle_override: "still selling?",
  safety_days_override: "cushion for this item",
  cases_per_pallet: "cases per pallet",
};

// Import and download records are shown in their own lists; undo shows on the import it undid.
const NOT_A_CHANGE = (a: string) =>
  a.startsWith("import.") || a.startsWith("export.") || a === "load.undo";

const show = (v: unknown) =>
  v === null || v === undefined ? "–" : typeof v === "string" ? v : JSON.stringify(v);

function BeforeAfter({ entry }: { entry: AuditEntry }) {
  const before = entry.before ?? {};
  const after = entry.after ?? {};
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(
    (k) => show(before[k]) !== show(after[k]) && k !== "updated_by" && k !== "source",
  );
  if (keys.length === 0) return <span className="text-fog">No field changed</span>;
  return (
    <ul className="space-y-0.5">
      {keys.map((k) => (
        <li key={k}>
          <span className="text-fog">{FIELDS[k] ?? k.replaceAll("_", " ")}:</span> {show(before[k])}{" "}
          <span aria-hidden="true">→</span>
          <span className="sr-only">became</span> {show(after[k])}
        </li>
      ))}
    </ul>
  );
}

function Section({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-rope bg-hull px-5 py-4">
      <h2 className="text-lg font-bold">{title}</h2>
      <p className="text-sm text-fog">{hint}</p>
      <div className="relative mt-3 -mx-1 overflow-x-auto">{children}</div>
    </section>
  );
}

const th = "px-1 py-1 text-left font-semibold text-fog";
const td = "px-1 py-1.5 align-top";

function result(i: ImportActivity): ReactNode {
  switch (i.result) {
    case "loaded":
      return "Loaded";
    case "undone":
      return (
        <>
          Loaded, then undone
          {i.undone_by && ` by ${i.undone_by}`}
          {i.undone_at && ` on ${formatTimestamp(i.undone_at)}`}
        </>
      );
    case "discarded":
      return <span className="text-fog">Discarded (nothing loaded)</span>;
    case "failed":
      return <span className="text-red">Failed (nothing changed)</span>;
    default:
      return <span className="text-fog">Not loaded yet</span>;
  }
}

function Imports() {
  const imports = useImportActivity();
  return (
    <Section title="Imports" hint="BlueTide files brought in, and what happened to them.">
      <QueryState query={imports} label="Loading imports">
        {(list) =>
          list.length === 0 ? (
            <p className="px-1 text-fog">No imports yet.</p>
          ) : (
            <table className="w-full min-w-[36rem] text-sm">
              <thead>
                <tr>
                  <th className={th}>When</th>
                  <th className={th}>Who</th>
                  <th className={th}>What</th>
                  <th className={th}>Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rope">
                {list.map((i, n) => (
                  <tr key={`${i.when}-${n}`}>
                    <td className={td}>{formatTimestamp(i.when)}</td>
                    <td className={td}>{i.who}</td>
                    <td className={td}>
                      {i.how === "laptop" ? "Loaded from the laptop" : "Uploaded on the website"}
                      {i.count_date && (
                        <div className="text-fog">
                          BlueTide count of {formatShortDate(i.count_date)}
                        </div>
                      )}
                      {i.how === "upload" && i.files.length > 0 && (
                        <div className="text-fog">{i.files.join(", ")}</div>
                      )}
                    </td>
                    <td className={td}>{result(i)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        }
      </QueryState>
    </Section>
  );
}

function Downloads({ list }: { list: AuditEntry[] }) {
  return (
    <Section title="Downloads" hint="Lists downloaded for Excel.">
      {list.length === 0 ? (
        <p className="px-1 text-fog">No downloads yet.</p>
      ) : (
        <table className="w-full min-w-[30rem] text-sm">
          <thead>
            <tr>
              <th className={th}>When</th>
              <th className={th}>Who</th>
              <th className={th}>List</th>
              <th className={th}>For</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rope">
            {list.map((e) => {
              const day = e.after?.["for"];
              return (
                <tr key={e.id}>
                  <td className={td}>{formatTimestamp(e.occurred_at)}</td>
                  <td className={td}>{e.actor}</td>
                  <td className={td}>{LISTS[e.entity_id] ?? e.entity_id}</td>
                  <td className={td}>{typeof day === "string" ? formatShortDate(day) : "–"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function Changes({ list }: { list: AuditEntry[] }) {
  return (
    <Section title="Changes" hint="What someone changed in the app, before and after.">
      {list.length === 0 ? (
        <p className="px-1 text-fog">No changes yet.</p>
      ) : (
        <table className="w-full min-w-[40rem] text-sm">
          <thead>
            <tr>
              <th className={th}>When</th>
              <th className={th}>Who</th>
              <th className={th}>What</th>
              <th className={th}>Before and after</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rope">
            {list.map((e) => (
              <tr key={e.id}>
                <td className={td}>
                  {formatTimestamp(e.occurred_at)}
                  {e.viewed_as_of && (
                    <div className="mt-0.5 inline-block rounded bg-red-tint px-1.5 text-xs font-semibold text-red">
                      while viewing {formatShortDate(e.viewed_as_of)}
                    </div>
                  )}
                </td>
                <td className={td}>{e.actor}</td>
                <td className={td}>
                  {ACTION[e.action] ?? e.action}
                  <div className="text-fog">
                    {show(e.after?.["item_code"] ?? e.before?.["item_code"] ?? e.entity_id)}
                  </div>
                </td>
                <td className={td}>
                  <BeforeAfter entry={e} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}

export function ActivityPage() {
  const audit = useAuditLog();
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Activity</h1>
        <p className="mt-1 text-fog">
          Every import, every download, and every change anyone made, newest first.
        </p>
      </div>
      <Imports />
      <QueryState query={audit} label="Loading activity">
        {(entries) => (
          <>
            <Downloads list={entries.filter((e) => e.action === "export.download")} />
            <Changes list={entries.filter((e) => !NOT_A_CHANGE(e.action))} />
          </>
        )}
      </QueryState>
    </div>
  );
}
