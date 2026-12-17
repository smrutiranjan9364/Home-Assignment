import { useData } from "../../hooks/index";
import { ErrorMessage } from "../../components/ErrorMessage";

export const ZONE_COLORS = [
  "#4f7fe8",
  "#dfa960",
  "#7cb4ad",
  "#9b87d6",
  "#d9798b",
];
export const hourLabel = (iso) =>
  `${String(new Date(iso).getHours()).padStart(2, "0")}:00`;
export function HourlyChart({ revision }) {
  const { data, error } = useData("zones/hourly/", revision);
  if (error) return <ErrorMessage error={error} />;
  if (!data) return null;
  const hours = data.hours,
    totals = hours.map((_, i) =>
      data.series.reduce((n, s) => n + s.data[i], 0),
    ),
    sum = totals.reduce((a, b) => a + b, 0),
    peak = Math.max(...totals, 0),
    top = Math.max(4, Math.ceil(peak / 4) * 4),
    ticks = [0, 1, 2, 3, 4].map((i) => (top / 4) * i);
  const L = 34,
    W = 720,
    H = 200,
    step = (W - L) / hours.length,
    bw = Math.min(18, step * 0.62),
    y = (n) => 10 + H - (n / top) * H;
  return (
    <section className="panel hourly-chart">
      <div className="panel-heading">
        <div>
          <h2>Movements per hour</h2>
          <p>Arrivals into each zone over the last 24 hours</p>
        </div>
        <div className="chart-legend">
          {data.series.map((s, si) => (
            <span key={s.zone}>
              <i style={{ background: ZONE_COLORS[si % ZONE_COLORS.length] }} />
              {s.name}
            </span>
          ))}
        </div>
      </div>
      <div className="chart-scroll">
        <div className="chart-body">
          <svg
            viewBox={`0 0 ${W} ${H + 34}`}
            role="img"
            aria-label="Stacked bar chart of movements per hour per zone"
          >
            {ticks.map((t) => (
              <g key={t}>
                <line x1={L} x2={W} y1={y(t)} y2={y(t)} className="grid" />
                <text x={L - 8} y={y(t) + 4} textAnchor="end" className="axis">
                  {t}
                </text>
              </g>
            ))}
            {hours.map((h, i) => {
              let base = 0;
              const x = L + i * step + (step - bw) / 2;
              return (
                <g key={h}>
                  <rect
                    x={L + i * step}
                    y="0"
                    width={step}
                    height={H}
                    className="hit"
                  >
                    <title>
                      {`${hourLabel(h)} · ${totals[i]} movement${totals[i] === 1 ? "" : "s"}\n` +
                        data.series
                          .map((s) => `${s.name}: ${s.data[i]}`)
                          .join("\n")}
                    </title>
                  </rect>
                  {data.series.map((s, si) => {
                    const n = s.data[i],
                      rect = n ? (
                        <rect
                          key={s.zone}
                          x={x}
                          y={y(base + n)}
                          width={bw}
                          height={y(base) - y(base + n)}
                          rx="2"
                          fill={ZONE_COLORS[si % ZONE_COLORS.length]}
                          pointerEvents="none"
                        />
                      ) : null;
                    base += n;
                    return rect;
                  })}
                  {i % 3 === 0 && (
                    <text
                      x={x + bw / 2}
                      y={H + 28}
                      textAnchor="middle"
                      className="axis"
                    >
                      {hourLabel(h)}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
          {!sum && (
            <div className="chart-empty">
              No movements in the last 24 hours. Arrivals appear here as readers
              see assets change zones.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
