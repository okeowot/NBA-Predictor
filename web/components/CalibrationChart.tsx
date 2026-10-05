import type { CalibrationBin } from "@/lib/types";
import { pct } from "@/lib/format";

/** Predicted win probability (x) vs how often it happened (y). On the diagonal means well calibrated. */
export function CalibrationChart({ bins }: { bins: CalibrationBin[] }) {
  const W = 320;
  const H = 300;
  const m = { l: 40, r: 12, t: 12, b: 36 };
  const x = (v: number) => m.l + v * (W - m.l - m.r);
  const y = (v: number) => H - m.b - v * (H - m.t - m.b);
  const maxN = Math.max(...bins.map((b) => b.n), 1);
  const ticks = [0, 0.25, 0.5, 0.75, 1];

  return (
    <figure>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Calibration chart. ${bins.map((b) => `Predicted ${pct(b.predicted)}, actual ${pct(b.actual)}`).join("; ")}.`}
        className="w-full max-w-md"
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} stroke="var(--line)" />
            <line x1={x(t)} x2={x(t)} y1={y(0)} y2={y(1)} stroke="var(--line)" />
            <text x={m.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11.5" fill="var(--muted)">
              {pct(t)}
            </text>
            <text x={x(t)} y={H - m.b + 14} textAnchor="middle" fontSize="11.5" fill="var(--muted)">
              {pct(t)}
            </text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="var(--muted)" strokeDasharray="4 4" />
        {bins.map((b) => (
          <circle
            key={b.bin}
            cx={x(b.predicted)}
            cy={y(b.actual)}
            r={4 + 8 * Math.sqrt(b.n / maxN)}
            fill="var(--accent)"
            fillOpacity="0.75"
            stroke="var(--surface)"
            strokeWidth="1.5"
          >
            <title>{`Predicted ${pct(b.predicted, 1)}, actual ${pct(b.actual, 1)} (${b.n} games)`}</title>
          </circle>
        ))}
        <text x={(x(0) + x(1)) / 2} y={H - 4} textAnchor="middle" fontSize="12" fill="var(--muted)">
          Predicted home win probability
        </text>
        <text transform={`translate(11 ${(y(0) + y(1)) / 2}) rotate(-90)`} textAnchor="middle" fontSize="12" fill="var(--muted)">
          Actual
        </text>
      </svg>
      <figcaption className="mt-2 text-sm text-muted">
        Each dot is a group of games; bigger dots have more games. The dashed line is perfect calibration.
      </figcaption>
    </figure>
  );
}
