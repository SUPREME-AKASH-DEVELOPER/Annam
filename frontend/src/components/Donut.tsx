/**
 * An animated donut.
 *
 * Drawn as SVG arcs rather than with a chart library, for three reasons:
 * each segment can sweep in on its own delay, the centre can hold a live
 * counting total, and hovering a segment can lift it without re-rendering a
 * whole chart.
 *
 * The sweep uses stroke-dasharray on a circle, so the browser animates it on
 * the compositor. Anyone who has asked for reduced motion gets the final
 * state immediately.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "../lib/i18n";

export interface DonutSlice {
  key: string;
  label: string;
  value: number;
  color: string;
}

interface Props {
  slices: DonutSlice[];
  size?: number;
  thickness?: number;
  centerLabel?: string;
  centerUnit?: string;
  /** Formats the counting number in the middle. */
  format?: (value: number) => string;
}

const GAP_DEGREES = 2;

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/** Counts from zero to the target with an ease out curve. */
function useCountUp(target: number, duration = 900): number {
  const [value, setValue] = useState(prefersReducedMotion() ? target : 0);
  const frame = useRef<number>();

  useEffect(() => {
    if (prefersReducedMotion()) {
      setValue(target);
      return;
    }
    const started = performance.now();
    const from = 0;
    const step = (now: number) => {
      const progress = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setValue(from + (target - from) * eased);
      if (progress < 1) frame.current = requestAnimationFrame(step);
    };
    frame.current = requestAnimationFrame(step);
    return () => {
      if (frame.current) cancelAnimationFrame(frame.current);
    };
  }, [target, duration]);

  return value;
}

export default function Donut({
  slices, size = 200, thickness = 26, centerLabel, centerUnit, format,
}: Props) {
  const { locale } = useI18n();
  const [active, setActive] = useState<string | null>(null);

  const usable = useMemo(
    () => slices.filter((slice) => slice.value > 0),
    [slices],
  );
  const total = useMemo(
    () => usable.reduce((sum, slice) => sum + slice.value, 0),
    [usable],
  );

  const shown = active ? usable.find((s) => s.key === active) : undefined;
  const counted = useCountUp(shown ? shown.value : total);

  const radius = (size - thickness) / 2;
  const circumference = 2 * Math.PI * radius;

  // A gap between segments only looks right when there is more than one.
  const gap = usable.length > 1 ? (GAP_DEGREES / 360) * circumference : 0;

  const formatted = format
    ? format(counted)
    : new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(counted);

  if (!usable.length) {
    return (
      <div
        className="flex items-center justify-center rounded-full border-2 border-dashed border-line/20 text-xs text-ink-muted"
        style={{ width: size, height: size }}
      >
        No data yet
      </div>
    );
  }

  let offset = 0;

  return (
    <div className="flex flex-col items-center gap-3 sm:flex-row sm:gap-5">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          role="img"
          aria-label={`${centerLabel ?? "Breakdown"}: ${usable
            .map((s) => `${s.label} ${Math.round((s.value / total) * 100)}%`)
            .join(", ")}`}
          style={{ transform: "rotate(-90deg)" }}
        >
          <circle
            cx={size / 2} cy={size / 2} r={radius}
            fill="none" stroke="rgb(var(--c-line) / 0.08)" strokeWidth={thickness}
          />
          {usable.map((slice, index) => {
            const fraction = slice.value / total;
            const length = Math.max(0, fraction * circumference - gap);
            const dash = `${length} ${circumference - length}`;
            const thisOffset = -offset;
            offset += fraction * circumference;
            const isActive = active === slice.key;
            const isDimmed = active !== null && !isActive;

            return (
              <circle
                key={slice.key}
                cx={size / 2} cy={size / 2} r={radius}
                fill="none"
                stroke={slice.color}
                strokeWidth={isActive ? thickness + 6 : thickness}
                strokeDasharray={dash}
                strokeDashoffset={thisOffset}
                strokeLinecap="butt"
                opacity={isDimmed ? 0.3 : 1}
                className="donut-slice cursor-pointer"
                style={{
                  // Each segment sweeps in just after the one before it.
                  animationDelay: `${index * 110}ms`,
                  // @ts-expect-error custom property consumed by the stylesheet
                  "--dash": dash,
                  transition:
                    "stroke-width 180ms ease, opacity 180ms ease",
                }}
                onMouseEnter={() => setActive(slice.key)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(slice.key)}
                onBlur={() => setActive(null)}
                tabIndex={0}
              />
            );
          })}
        </svg>

        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="font-display text-[1.6rem] leading-none text-ink">
            {formatted}
          </span>
          {centerUnit && (
            <span className="mt-0.5 text-xs text-ink-muted">{centerUnit}</span>
          )}
          <span className="label mt-1 max-w-[9ch] text-center leading-tight">
            {shown ? shown.label : centerLabel}
          </span>
        </div>
      </div>

      <ul className="w-full space-y-1.5">
        {usable.map((slice) => {
          const percent = (slice.value / total) * 100;
          return (
            <li key={slice.key}>
              <button
                type="button"
                className={`flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left transition-colors ${
                  active === slice.key ? "bg-ink/5" : "hover:bg-ink/5"
                }`}
                onMouseEnter={() => setActive(slice.key)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(slice.key)}
                onBlur={() => setActive(null)}
              >
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-sm"
                  style={{ background: slice.color }}
                />
                <span className="min-w-0 flex-1 truncate text-sm text-ink">
                  {slice.label}
                </span>
                <span className="font-mono text-xs text-ink-muted">
                  {percent.toFixed(percent < 10 ? 1 : 0)}%
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
