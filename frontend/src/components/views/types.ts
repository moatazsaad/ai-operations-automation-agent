import type { useDashboardMetrics } from "@/hooks/use-metrics";

/** Everything the dashboard fetched, as the views receive it. */
export type DashboardMetrics = ReturnType<typeof useDashboardMetrics>;
