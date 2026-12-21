/**
 * Wave 24 chart honesty helpers.
 *
 * A chart must never silently invent or drop data: non-finite values
 * (NaN/Infinity from a malformed payload) are excluded and counted,
 * and when only the latest points fit, the caller can disclose
 * "showing latest N of M" instead of presenting a truncated series
 * as the whole range.
 */
export type ChartPoint = { x: string; y: number };

export const CHART_MAX_POINTS = 60;

export type PreparedPoints = {
  /** Points actually drawn (latest CHART_MAX_POINTS finite points). */
  shown: ChartPoint[];
  /** Finite points received. */
  total: number;
  /** Points excluded because y was not a finite number. */
  droppedInvalid: number;
  /** True when older finite points were cut to fit. */
  truncated: boolean;
};

export function prepareChartPoints(points: ChartPoint[]): PreparedPoints {
  const finite = points.filter(
    (p) => p && typeof p.y === "number" && Number.isFinite(p.y),
  );
  const shown = finite.slice(-CHART_MAX_POINTS);
  return {
    shown,
    total: finite.length,
    droppedInvalid: points.length - finite.length,
    truncated: finite.length > shown.length,
  };
}

export function chartDisclosure(prepared: PreparedPoints): string | null {
  const parts: string[] = [];
  if (prepared.truncated) {
    parts.push(
      `Showing the latest ${prepared.shown.length} of ${prepared.total} points.`,
    );
  }
  if (prepared.droppedInvalid > 0) {
    parts.push(
      `${prepared.droppedInvalid} invalid value${prepared.droppedInvalid === 1 ? "" : "s"} excluded.`,
    );
  }
  return parts.length ? parts.join(" ") : null;
}
