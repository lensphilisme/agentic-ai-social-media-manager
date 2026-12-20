type Point = { x: string; y: number };

function clamp(n: number, min: number, max: number) {
  return Math.max(min, Math.min(max, n));
}

export function LineChart(props: { points: Point[]; height?: number }) {
  const h = props.height ?? 220;
  const w = 720;
  const pts = props.points.slice(-60);
  if (pts.length < 2) {
    return (
      <div className="rounded-2xl border border-stroke bg-surface p-5 text-sm text-muted">
        Not enough data yet. Run the analytics collector to populate follower
        growth.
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
          <div className="text-sm text-muted">Follower Growth</div>
          <div className="mt-1 text-xs text-muted">
            Latest: {last.y.toLocaleString()}
          </div>
        </div>
        <div className="text-xs text-muted-2">
          Range: {clamp(minY, minY, maxY).toLocaleString()} to{" "}
          {clamp(maxY, minY, maxY).toLocaleString()}
        </div>
      </div>

      <div className="mt-4 overflow-hidden rounded-xl border border-stroke bg-inset">
        <svg viewBox={`0 0 ${w} ${h}`} className="h-[220px] w-full" role="img" aria-label={`Follower growth line chart, ${pts.length} points from ${pts[0].x} (${pts[0].y.toLocaleString()}) to ${last.x} (${last.y.toLocaleString()}), range ${minY.toLocaleString()} to ${maxY.toLocaleString()}`}>
          <defs>
            <linearGradient id="line" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.9" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line-2)" }} stopOpacity="0.7" />
            </linearGradient>
            <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0.18" />
              <stop offset="100%" style={{ stopColor: "var(--chart-line)" }} stopOpacity="0" />
            </linearGradient>
          </defs>

          <path d={`${d} L ${w} ${h} L 0 ${h} Z`} fill="url(#fill)" />
          <path d={d} fill="none" stroke="url(#line)" strokeWidth="3" />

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

