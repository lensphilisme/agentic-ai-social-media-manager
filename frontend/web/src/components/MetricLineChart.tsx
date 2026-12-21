import { useId } from "react";
import {
  chartDisclosure,
  prepareChartPoints,
  type ChartPoint,
} from "@/lib/chart-points";

type Point = ChartPoint;

/**
 * Wave 24 chart a11y + honesty:
 * - unique gradient ids per instance (three charts on the analytics
 *   page previously shared id="metric-line", so later charts painted
 *   with the first chart's gradient);
 * - non-finite points excluded and disclosed, truncated series
 *   disclosed ("latest 60 of N"), never silently cut;
 * - a single measured point is shown as a value, not hidden behind
 *   "not enough data";
 * - the exact values are available in a data table (keyboard and
 *   screen-reader users get the same numbers sighted users read off
 *   the line), and the svg carries a text summary;
 * - the height prop is honoured (was hard-coded 220px).
 */
export function MetricLineChart(props: {
  title: string;
  subtitle?: string;
  points: Point[];
  height?: number;
  formatY?: (y: number) => string;
  emptyText?: string;
  emptyHref?: string;
  emptyLabel?: string;
}) {
  const h = props.height ?? 220;
  const w = 720;
  const prepared = prepareChartPoints(props.points);
  const pts = prepared.shown;
  const disclosure = chartDisclosure(prepared);
  const fmt = props.formatY || ((y: number) => y.toLocaleString());
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const lineId = `metric-line-${uid}`;
  const fillId = `metric-fill-${uid}`;

  if (pts.length === 0) {
    return (
      <div className="flex h-full min-h-[280px] flex-col rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">{props.title}</div>
        <div className="mt-1 text-xs text-muted">Last 30 days</div>
        <div className="mt-4 flex flex-1 flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-stroke-2 bg-inset px-6 py-10 text-center">
          <p className="max-w-sm text-sm text-muted">
            {props.emptyText ||
              "No growth data yet. Once a Page is connected and posts are published, follower growth will chart here day by day."}
          </p>
          {disclosure ? <p className="text-xs text-muted-2">{disclosure}</p> : null}
          {props.emptyHref && props.emptyLabel ? (
            <a href={props.emptyHref} className="action action-primary">{props.emptyLabel}</a>
          ) : null}
        </div>
      </div>
    );
  }

  const ys = pts.map((p) => p.y);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const pad = Math.max(1, Math.round((maxY - minY) * 0.08));
  const lo = minY - pad;
  const hi = maxY + pad;
  const last = pts[pts.length - 1]!;
  const first = pts[0]!;

  const xStep = pts.length > 1 ? w / (pts.length - 1) : 0;
  const toX = (i: number) => (pts.length > 1 ? i * xStep : w / 2);
  const toY = (v: number) => {
    if (hi === lo) return h / 2;
    const t = (v - lo) / (hi - lo);
    return h - t * h;
  };
  const d = pts
    .map((p, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(2)} ${toY(p.y).toFixed(2)}`)
    .join(" ");

  const summary =
    pts.length === 1
      ? `${props.title}: one measured point, ${first.x} (${fmt(first.y)}). A trend needs at least two days of data.`
      : `${props.title} line chart, ${pts.length} points from ${first.x} (${fmt(first.y)}) to ${last.x} (${fmt(last.y)}), range ${fmt(minY)} to ${fmt(maxY)}${minY === maxY ? ", unchanged across the period" : ""}`;

  return (
    <div className="rounded-2xl border border-stroke bg-surface p-5">
      <div className="flex items-baseline justify-between gap-4">
        <div>
          <div className="text-sm text-muted">{props.title}</div>
          <div className="mt-1 text-xs text-muted">
            {props.subtitle || `Latest: ${fmt(last.y)}`}
          </div>
        </div>
        <div className="text-xs text-muted-2">
          Range: {fmt(minY)} to {fmt(maxY)}
        </div>
      </div>
      {disclosure ? (
        <p className="mt-1 text-xs text-muted-2">{disclosure}</p>
      ) : null}

      <div className="mt-4 overflow-hidden rounded-xl border border-stroke bg-inset">
        <svg
          viewBox={`0 0 ${w} ${h}`}
          style={{ height: h }}
          className="w-full"
          role="img"
          aria-label={summary}
        >
          <defs>
            <linearGradient id={lineId} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.9" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line-2)" }} stopOpacity="0.7" />
            </linearGradient>
            <linearGradient id={fillId} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.18" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0" />
            </linearGradient>
          </defs>
          {pts.length > 1 ? (
            <>
              <path d={`${d} L ${w} ${h} L 0 ${h} Z`} fill={`url(#${fillId})`} />
              <path d={d} fill="none" stroke={`url(#${lineId})`} strokeWidth="3" />
            </>
          ) : null}
          <circle
            cx={toX(pts.length - 1)}
            cy={toY(last.y)}
            r="5"
            style={{ fill: "var(--chart-line)" }}
            fillOpacity="0.95"
          >
            <title>{`${last.x}: ${fmt(last.y)}`}</title>
          </circle>
        </svg>
      </div>
      {pts.length === 1 ? (
        <p className="mt-2 text-xs text-muted">
          One measured point so far ({first.x}: {fmt(first.y)}). The trend
          line appears once a second day is measured.
        </p>
      ) : null}
      <details className="mt-3">
        <summary className="flex min-h-11 cursor-pointer items-center text-xs text-muted">
          Chart data table
        </summary>
        <div className="mt-2 max-h-56 overflow-auto rounded-xl border border-stroke">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">{summary}</caption>
            <thead>
              <tr>
                <th scope="col" className="px-3 py-2 text-muted">Date</th>
                <th scope="col" className="px-3 py-2 text-muted">{props.title}</th>
              </tr>
            </thead>
            <tbody>
              {pts.map((p, i) => (
                <tr key={`${p.x}-${i}`} className="border-t border-stroke">
                  <th scope="row" className="px-3 py-1.5 font-normal">{p.x}</th>
                  <td className="px-3 py-1.5">{fmt(p.y)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
