/** Small shared pieces: states, cards, chips, numbers. */
import type { ReactNode } from "react";
import { BAND_STYLE, num } from "../lib/format";
import { LogoMark } from "./Logo";

export function Card({ children, className = "", as: Tag = "div" }: {
  children: ReactNode; className?: string; as?: "div" | "section" | "article";
}) {
  return <Tag className={`card p-5 ${className}`}>{children}</Tag>;
}

export function SectionTitle({ title, hint, action }: {
  title: string; hint?: string; action?: ReactNode;
}) {
  return (
    <div className="mb-4 flex items-start justify-between gap-4">
      <div>
        <h2 className="font-display text-lg text-ink">{title}</h2>
        {hint && <p className="mt-0.5 text-xs text-ink-muted">{hint}</p>}
      </div>
      {action}
    </div>
  );
}

export function Kpi({ label, value, unit, note, tone = "ink" }: {
  label: string; value: ReactNode; unit?: string; note?: string;
  tone?: "ink" | "leaf" | "tomato" | "saffron" | "slate";
}) {
  const toneClass = {
    ink: "text-ink", leaf: "text-leaf", tomato: "text-tomato",
    saffron: "text-saffron-deep", slate: "text-slate",
  }[tone];
  return (
    <Card className="card-hover flex flex-col">
      <span className="label">{label}</span>
      <div className="mt-3 flex items-baseline gap-1.5">
        <span className={`stat ${toneClass}`}>{value}</span>
        {unit && <span className="text-sm font-medium text-ink-muted">{unit}</span>}
      </div>
      {/* The note line is always there, so a row of tiles lines up even
          when only some of them have one. */}
      <p className="mt-1.5 min-h-[1.4em] text-xs text-ink-muted">{note ?? "\u00a0"}</p>
    </Card>
  );
}

export function RiskChip({ band, score, label }: {
  band: string; score?: number; label?: string;
}) {
  const style = BAND_STYLE[band] ?? BAND_STYLE.low;
  return (
    <span className={`chip ${style.chip}`}>
      {score !== undefined && <strong className="font-mono">{Math.round(score)}</strong>}
      {label ?? band}
    </span>
  );
}

export function RiskBar({ score, band }: { score: number; band: string }) {
  const style = BAND_STYLE[band] ?? BAND_STYLE.low;
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-full max-w-[120px] overflow-hidden rounded-full bg-ink/10">
        <div
          className={`h-full rounded-full ${style.bar} transition-all duration-500`}
          style={{ width: `${Math.max(2, Math.min(100, score))}%` }}
        />
      </div>
      <span className={`w-7 shrink-0 text-right font-mono text-xs ${style.text}`}>
        {Math.round(score)}
      </span>
    </div>
  );
}

export function Loading({ rows = 3, label }: { rows?: number; label?: string }) {
  return (
    <div className="space-y-3" role="status" aria-live="polite">
      {label && <p className="text-xs text-ink-muted">{label}</p>}
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="skeleton h-16 w-full" />
      ))}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <Card className="border-tomato/30 bg-tomato-wash">
      <p className="text-sm font-medium text-tomato">{error}</p>
      {onRetry && (
        <button className="btn-ghost mt-3 text-xs" onClick={onRetry}>
          Try again
        </button>
      )}
    </Card>
  );
}

export function Empty({ title, hint, action }: {
  title: string; hint?: string; action?: ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center justify-center py-12 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-leaf-wash text-leaf">
        <LogoMark size={22} />
      </div>
      <p className="font-display text-base text-ink">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-sm text-ink-muted">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

export function Stat({ value, label, tone }: { value: number; label: string; tone?: string }) {
  return (
    <div>
      <p className={`font-display text-xl ${tone ?? "text-ink"}`}>{num(value)}</p>
      <p className="label mt-0.5">{label}</p>
    </div>
  );
}

export function Toggle({ checked, onChange, label }: {
  checked: boolean; onChange: (value: boolean) => void; label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex items-center gap-2 text-sm text-ink"
    >
      <span
        className={`relative h-5 w-9 rounded-full transition-colors ${
          checked ? "bg-leaf" : "bg-ink/20"
        }`}
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-paper-card shadow transition-all ${
            checked ? "left-[18px]" : "left-0.5"
          }`}
        />
      </span>
      {label}
    </button>
  );
}
