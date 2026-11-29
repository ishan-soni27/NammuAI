/**
 * useHealth(): GET /api/v1/health, the first call every page makes.
 *
 * It tells the header which day the app opens on (the day after BlueTide's latest count, ADR-037), Boston's
 * calendar date for "See today" (from the server, ADR-034; never the browser clock), how old BlueTide's count
 * is, and whether the database is reachable. Retries a few times because a sleeping server can take a while
 * to answer the first call.
 */
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "./client";
import type { HealthResponse } from "./types";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => apiGet<HealthResponse>("/health", signal),
    retry: 3,
    retryDelay: (attempt) => Math.min(2000 * 2 ** attempt, 10_000),
    staleTime: 60_000,
  });
}
