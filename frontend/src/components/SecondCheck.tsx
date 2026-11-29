/**
 * The second check on the cleaned data (ADR-036; Ishan 2026-11-29): six checks that look at the finished data
 * again with their own simpler logic. Shown on the Data page (the latest load) and in an upload's check.
 * A failed check that blocks is red (the load can't go ahead); one that only warns is yellow.
 * Fed by: DataIssueSummary.checks, ImportReport.checks.
 */
import type { CheckResult } from "../api/types";

export function SecondCheck({ checks, what }: { checks: CheckResult[]; what: string }) {
  if (checks.length === 0) return null;
  const passed = checks.filter((c) => c.passed).length;
  return (
    <div className="space-y-2">
      <p className="text-sm">
        <span className="font-semibold">Second check on {what}:</span>{" "}
        {passed === checks.length
          ? `all ${checks.length} passed.`
          : `${passed} of ${checks.length} passed.`}{" "}
        <span className="text-fog">
          After cleaning, the data is checked again a different way, so a mistake in the cleaning
          can't slip through.
        </span>
      </p>
      <ul className="grid gap-1 text-sm sm:grid-cols-2">
        {checks.map((c) => (
          <li key={c.key} className="flex items-start gap-2">
            <span
              aria-hidden="true"
              className={`mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold text-hull ${
                c.passed ? "bg-green" : c.blocks ? "bg-red" : "bg-yellow text-ink"
              }`}
            >
              {c.passed ? "✓" : "!"}
            </span>
            <span>
              {c.title}
              <span className="sr-only">: {c.passed ? "passed" : "failed"}</span>
              {!c.passed && (
                <span className={c.blocks ? "block text-red" : "block text-fog"}>
                  {c.problems.toLocaleString("en-US")} problem{c.problems === 1 ? "" : "s"}
                  {c.blocks ? " (blocks the load)" : " (a warning)"}: {c.examples.join("; ")}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
