/** Recharts wrappers, so every chart in Annam reads as one system. */
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { num } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { usePalette } from "../lib/theme";
import type { ForecastResponse, WeeklyPoint } from "../lib/types";

function useAxis() {
  const palette = usePalette();
  return {
    stroke: palette.inkMuted,
    fontSize: 11,
    fontFamily: "IBM Plex Mono, monospace",
  };
}

function TooltipBox({ active, payload, label, unit = "" }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line/10 bg-paper-card px-3 py-2 shadow-lift">
      <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
        {label}
      </p>
      {payload.map((entry: any) => (
        <p key={entry.dataKey} className="text-xs text-ink">
          <span
            className="mr-1.5 inline-block h-2 w-2 rounded-full align-middle"
            style={{ background: entry.color }}
          />
          {entry.name}: <strong>{num(entry.value, 1)}</strong>
          {unit}
        </p>
      ))}
    </div>
  );
}

/** Forecast against stock: the chart on the business overview. */
export function ForecastChart({ data, stock }: { data: ForecastResponse; stock?: number }) {
  const CHART = usePalette();
  const axis = useAxis();
  const { t } = useI18n();
  const history = data.history.slice(-14).map((point) => ({
    label: new Date(point.date).toLocaleDateString("en-IN", { weekday: "short" }),
    actual: point.quantity,
  }));
  const future = data.forecast.points.map((point) => ({
    label: new Date(point.target_date).toLocaleDateString("en-IN", { weekday: "short" }),
    forecast: point.predicted,
    band: [point.lower, point.upper] as [number, number],
  }));
  const rows = [...history, ...future];

  return (
    <ResponsiveContainer width="100%" height={320}>
      <ComposedChart data={rows} margin={{ top: 8, right: 8, left: -22, bottom: 0 }}>
        <defs>
          <linearGradient id="bandFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={CHART.saffron} stopOpacity={0.22} />
            <stop offset="100%" stopColor={CHART.saffron} stopOpacity={0.03} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={CHART.grid} strokeDasharray="2 4" vertical={false} />
        <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} interval="preserveStartEnd" />
        <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
        <Tooltip content={<TooltipBox />} />
        <Area
          type="monotone" dataKey="band" stroke="none" fill="url(#bandFill)"
          name={t("chart.range")} isAnimationActive={false}
        />
        <Line
          type="monotone" dataKey="actual" stroke={CHART.ink} strokeWidth={2}
          dot={false} name={t("chart.sold")} isAnimationActive={false}
        />
        <Line
          type="monotone" dataKey="forecast" stroke={CHART.saffron} strokeWidth={2}
          strokeDasharray="5 4" dot={{ r: 2.5, fill: CHART.saffron }} name={t("chart.forecast")}
          isAnimationActive={false}
        />
        {stock !== undefined && (
          <Line
            type="monotone" dataKey={() => stock} stroke={CHART.leaf} strokeWidth={1.5}
            strokeDasharray="2 5" dot={false} name={t("chart.stock")} isAnimationActive={false}
          />
        )}
        <Legend
          verticalAlign="top" align="right" height={26}
          wrapperStyle={{ fontSize: 11, fontFamily: "Inter, sans-serif" }}
        />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/** Weekly rescued against wasted. The line that should go the right way. */
export function WeeklyChart({ data, height = 220 }: { data: WeeklyPoint[]; height?: number }) {
  const CHART = usePalette();
  const axis = useAxis();
  const { t } = useI18n();
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -22, bottom: 0 }} barGap={2}>
        <CartesianGrid stroke={CHART.grid} strokeDasharray="2 4" vertical={false} />
        <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={false} />
        <YAxis tick={axis} tickLine={false} axisLine={false} width={44} />
        <Tooltip content={<TooltipBox unit=" kg" />} cursor={{ fill: "rgba(28,43,34,0.04)" }} />
        <Bar dataKey="rescued_kg" name={t("chart.rescued")} fill={CHART.leaf} radius={[3, 3, 0, 0]}
             maxBarSize={26} isAnimationActive={false} />
        <Bar dataKey="wasted_kg" name={t("chart.wasted")} fill={CHART.tomato} radius={[3, 3, 0, 0]}
             maxBarSize={26} isAnimationActive={false} />
        <Legend verticalAlign="top" align="right" height={26} wrapperStyle={{ fontSize: 11 }} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Horizontal breakdown, used for categories and cascade tiers. */
export function BreakdownChart({ data, colors, height = 200 }: {
  data: { label: string; value: number }[];
  colors?: string[];
  height?: number;
}) {
  const CHART = usePalette();
  const axis = useAxis();
  const { t } = useI18n();
  const palette = colors ?? [
    CHART.leaf, CHART.saffron, CHART.slate, CHART.sage, CHART.tomato, CHART.leafLight,
  ];
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 16, left: 4, bottom: 0 }}>
        <CartesianGrid stroke={CHART.grid} strokeDasharray="2 4" horizontal={false} />
        <XAxis type="number" tick={axis} tickLine={false} axisLine={false} />
        <YAxis
          type="category" dataKey="label" tick={{ ...axis, fontSize: 10 }}
          tickLine={false} axisLine={false} width={88}
        />
        <Tooltip content={<TooltipBox unit=" kg" />} cursor={{ fill: "rgba(28,43,34,0.04)" }} />
        <Bar dataKey="value" name={t("chart.weight")} radius={[0, 4, 4, 0]} maxBarSize={20}
             isAnimationActive={false}>
          {data.map((_, index) => (
            <Cell key={index} fill={palette[index % palette.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
