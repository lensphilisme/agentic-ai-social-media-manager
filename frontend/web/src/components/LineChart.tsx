import { MetricLineChart } from "@/components/MetricLineChart";
import type { ChartPoint } from "@/lib/chart-points";

/**
 * Follower-growth chart. Wave 24: delegates to MetricLineChart so it
 * gets the same unique gradient ids, finite-point filtering,
 * truncation disclosure, single-point display and data table instead
 * of a second, divergent implementation.
 */
export function LineChart(props: { points: ChartPoint[]; height?: number }) {
  return (
    <MetricLineChart
      title="Follower Growth"
      points={props.points}
      height={props.height}
      emptyText="Not enough data yet. Run the analytics collector to populate follower growth."
    />
  );
}
