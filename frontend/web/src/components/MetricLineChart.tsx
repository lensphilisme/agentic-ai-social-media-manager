type Point = { x: string; y: number };

function clamp(n: number, min: number, max: number) {
  return Math.max(min, Math.min(max, n));
}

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
  const pts = props.points.slice(-60);
  const fmt = props.formatY || ((y: number) => y.toLocaleString());

  if (pts.length < 2) {
    return (
      <div className="flex h-full min-h-[280px] flex-col rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">{props.title}</div>
        <div className="mt-1 text-xs text-muted">Last 30 days</div>
        <div className="mt-4 flex flex-1 flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-stroke-2 bg-inset px-6 py-10 text-center">
          <p className="max-w-sm text-sm text-muted">
            {props.emptyText ||
              "No growth data yet. Once a Page is connected and posts are published, follower growth will chart here day by day."}
          </p>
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

  const xStep = w / (pts.length - 1);
  const toX = (i: number) => i * xStep;
  const toY = (v: number) => {
    if (hi === lo) return h / 2;
    const t = (v - lo) / (hi - lo);
    return h - t * h;
  };

  const d = pts
    .map((p, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(2)} ${toY(p.y).toFixed(2)}`)
    .join(" ");

  const last = pts[pts.length - 1]!;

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
          Range: {fmt(clamp(minY, minY, maxY))} to {fmt(clamp(maxY, minY, maxY))}
        </div>
      </div>

      <div className="mt-4 overflow-hidden rounded-xl border border-stroke bg-inset">
        <svg viewBox={`0 0 ${w} ${h}`} className="h-[220px] w-full" role="img" aria-label={`${props.title} line chart, ${pts.length} points from ${pts[0].x} (${fmt(pts[0].y)}) to ${last.x} (${fmt(last.y)}), range ${fmt(minY)} to ${fmt(maxY)}`}>
          <defs>
            <linearGradient id="metric-line" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.9" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line-2)" }} stopOpacity="0.7" />
            </linearGradient>
            <linearGradient id="metric-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.18" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0" />
            </linearGradient>
          </defs>

          <path d={`${d} L ${w} ${h} L 0 ${h} Z`} fill="url(#metric-fill)" />
          <path d={d} fill="none" stroke="url(#metric-line)" strokeWidth="3" />

          <circle
            cx={toX(pts.length - 1)}
            cy={toY(last.y)}
            r="5"
            style={{ fill: "var(--chart-line)" }} fillOpacity="0.95"
          />
        </svg>
      </div>
    </div>
  );
}

