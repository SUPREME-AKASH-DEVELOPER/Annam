import { useEffect, useState } from "react";
import { useI18n } from "../../lib/i18n";
import { CountUp, RotatingWord, reducedMotion } from "./effects";

function useTicker(length: number, ms: number) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reducedMotion()) return;
    const id = window.setInterval(() => setI((v) => (v + 1) % length), ms);
    return () => window.clearInterval(id);
  }, [length, ms]);
  return i;
}

export function StockVisual() {
  const rows = [
    ["Veg puffs", "44 pcs", "90", "bg-tomato text-paper-card"],
    ["Bread loaves", "92 pcs", "66", "bg-saffron text-shell"],
    ["Amul Taaza 1 L", "78 L", "48", "bg-saffron text-shell"],
    ["Bananas", "16 dz", "23", "bg-leaf text-paper-card"],
  ];
  const tick = useTicker(rows.length + 2, 1100);
  return (
    <div className="space-y-2">
      {rows.map(([name, qty, score, tone], i) => (
        <div key={name}
             className={`flex items-center justify-between rounded-lg border border-line/10 bg-paper-card px-3 py-2 text-[12px] transition-all duration-500 ${tick > i || reducedMotion() ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0"}`}>
          <span className="font-medium text-ink">{name}</span>
          <span className="flex items-center gap-3 font-mono text-[10.5px] text-ink-muted">
            {qty}
            <span className={`rounded px-1.5 py-0.5 ${tone}`}>{score}</span>
          </span>
        </div>
      ))}
    </div>
  );
}

export function GaugeVisual({ value = 90 }: { value?: number }) {
  const r = 52, c = Math.PI * r;
  return (
    <div className="relative mx-auto w-full max-w-[220px]">
      <svg viewBox="0 0 130 74" className="w-full">
        <path d="M13 66a52 52 0 0 1 104 0" fill="none" strokeWidth="11" strokeLinecap="round" className="stroke-ink/10" />
        <path d="M13 66a52 52 0 0 1 104 0" fill="none" strokeWidth="11" strokeLinecap="round"
              className="gauge-arc stroke-tomato" style={{ strokeDasharray: c, ["--to" as string]: c * (1 - value / 100) }} />
      </svg>
      <div className="absolute inset-x-0 bottom-0 text-center">
        <p className="font-display text-[2rem] leading-none text-ink"><CountUp to={value} /></p>
      </div>
    </div>
  );
}

export function MatchVisual() {
  const { t } = useI18n();
  const kitchens = [
    { x: 78, y: 26, score: 94, best: true },
    { x: 24, y: 30, score: 71 },
    { x: 70, y: 78, score: 63 },
    { x: 18, y: 76, score: 0 },
  ];
  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-xl bg-paper-deep/70">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full">
        {[20, 40, 60, 80].map((v) => (
          <g key={v} className="stroke-line/10" strokeWidth="0.3">
            <line x1={v} y1="0" x2={v} y2="100" /><line x1="0" y1={v} x2="100" y2={v} />
          </g>
        ))}
        <circle cx="48" cy="52" r="30" fill="none" className="stroke-leaf/40" strokeDasharray="1.5 1.5" strokeWidth="0.5" />
        {kitchens.filter((k) => k.score).map((k) => (
          <line key={k.x} x1="48" y1="52" x2={k.x} y2={k.y} strokeWidth={k.best ? 0.9 : 0.4}
                className={k.best ? "match-line stroke-saffron" : "stroke-ink/20"} strokeDasharray={k.best ? "3 2" : "1 1.5"} />
        ))}
      </svg>
      <span className="absolute left-[48%] top-[52%] flex h-4 w-4 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-shell ring-4 ring-shell/15" />
      {kitchens.map((k) => (
        <span key={k.x} style={{ left: `${k.x}%`, top: `${k.y}%` }}
              className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full px-1.5 py-0.5 font-mono text-[10px] ${
                k.best ? "bg-saffron text-shell shadow-card" : k.score ? "bg-paper-card text-ink-muted" : "bg-ink/5 text-ink-muted/70 line-through"}`}>
          {k.score || "—"}
        </span>
      ))}
      <span className="absolute bottom-2 left-2 rounded-md bg-paper-card/90 px-2 py-1 text-[10.5px] text-ink shadow-card">
        {t("home.demo.ngo")} · 2.1 km
      </span>
    </div>
  );
}

export function ImpactVisual() {
  const { t } = useI18n();
  const bars = [32, 48, 41, 66, 58, 79, 92];
  return (
    <div>
      <div className="flex h-24 items-end gap-1.5">
        {bars.map((h, i) => (
          <span key={i} className="grow-bar flex-1 rounded-t bg-leaf/80" style={{ height: `${h}%`, animationDelay: `${i * 90}ms` }} />
        ))}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
        <p className="rounded-lg bg-paper-card px-2.5 py-2"><span className="block font-display text-lg text-ink"><CountUp to={855} /></span>{t("tier.human")}</p>
        <p className="rounded-lg bg-paper-card px-2.5 py-2"><span className="block font-display text-lg text-ink"><CountUp to={939} /> kg</span>CO2e</p>
      </div>
    </div>
  );
}

export function AlertsVisual() {
  const { t } = useI18n();
  const items = [
    { k: "home.bento.alert1" as const, tone: "bg-tomato" },
    { k: "home.bento.alert2" as const, tone: "bg-saffron" },
    { k: "home.bento.alert3" as const, tone: "bg-leaf" },
  ];
  const tick = useTicker(3, 1800);
  return (
    <div className="relative h-[124px]">
      {items.map((item, i) => {
        const pos = (i - tick + 3) % 3;
        return (
          <div key={item.k}
               className="absolute inset-x-0 flex items-center gap-2.5 rounded-xl border border-line/10 bg-paper-card px-3 py-2.5 text-[12px] text-ink shadow-card transition-all duration-700"
               style={{ top: pos * 38, transform: `scale(${1 - pos * 0.04})`, opacity: 1 - pos * 0.28, zIndex: 3 - pos }}>
            <span className={`h-2 w-2 shrink-0 rounded-full ${item.tone}`} />
            <span className="truncate">{t(item.k)}</span>
          </div>
        );
      })}
    </div>
  );
}

export function ForecastVisual() {
  return (
    <svg viewBox="0 0 240 90" className="w-full">
      <path d="M0 64 C25 58 40 46 62 50 S100 36 124 42 L124 42 C148 38 170 30 190 34 S225 44 240 38 L240 62 C225 66 205 60 190 58 S150 60 124 62Z"
            className="fill-saffron/15" />
      <path d="M0 64 C25 58 40 46 62 50 S100 36 124 42" fill="none" strokeWidth="2.4" strokeLinecap="round"
            className="loop-draw stroke-leaf" style={{ ["--len" as string]: 140 }} />
      <path d="M124 42 C148 38 170 30 190 34 S225 44 240 38" fill="none" strokeWidth="2.4" strokeLinecap="round" strokeDasharray="4 4"
            className="stroke-saffron" />
      <line x1="124" y1="8" x2="124" y2="86" className="stroke-ink/15" strokeDasharray="2 3" />
      <circle cx="124" cy="42" r="4" className="fill-shell" />
    </svg>
  );
}

export function CalendarVisual() {
  const { locale } = useI18n();
  const base = new Date(2026, 11, 7);
  const days = Array.from({ length: 7 }, (_, i) => new Date(base.getFullYear(), base.getMonth(), base.getDate() + i));
  const blocks: Record<number, string[]> = { 1: ["bg-slate"], 3: ["bg-leaf", "bg-slate"], 5: ["bg-saffron"], 6: ["bg-slate"] };
  return (
    <div className="grid grid-cols-7 gap-1.5">
      {days.map((d, i) => (
        <div key={i} className={`rounded-lg p-1.5 ${i === 5 ? "bg-leaf-wash" : "bg-paper-card"}`}>
          <p className="font-mono text-[9px] uppercase text-ink-muted">{d.toLocaleDateString(locale, { weekday: "narrow" })}</p>
          <p className="font-display text-sm text-ink">{d.getDate()}</p>
          <div className="mt-1 space-y-1">
            {(blocks[i] ?? []).map((tone, j) => (
              <span key={j} className={`pop-block block h-2.5 rounded ${tone}`} style={{ animationDelay: `${(i + j) * 140}ms` }} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function RouteVisual() {
  const stops = [[18, 70], [42, 34], [70, 52], [86, 20]];
  return (
    <svg viewBox="0 0 100 90" className="w-full">
      <path d="M18 70 C26 50 34 40 42 34 S60 60 70 52 S80 24 86 20" fill="none" strokeWidth="1.6" strokeLinecap="round"
            className="loop-draw stroke-saffron" style={{ ["--len" as string]: 130 }} />
      {stops.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="5" className={i === 0 ? "fill-shell" : "fill-leaf"} />
          <text x={x} y={y + 2} textAnchor="middle" className="fill-paper-card font-mono" fontSize="5">{i + 1}</text>
        </g>
      ))}
    </svg>
  );
}

export function LanguageVisual() {
  return (
    <p className="font-display text-[1.7rem] leading-tight text-ink">
      <RotatingWord words={["Rescue the food.", "खाना बचाइए।"]} interval={2400} />
    </p>
  );
}

export function ColdVisual() {
  const { t } = useI18n();
  return (
    <div className="space-y-2 text-[12px]">
      <p className="flex items-center gap-2 rounded-lg bg-slate-wash px-3 py-2 font-medium text-slate">
        <span className="h-2 w-2 rounded-full bg-slate" />{t("home.bento.cold")}
      </p>
      <p className="flex items-center justify-between rounded-lg bg-paper-card px-3 py-2 text-ink">
        {t("home.bento.coldOk")}<span className="font-mono text-leaf">✓</span>
      </p>
      <p className="flex items-center justify-between rounded-lg bg-paper-card px-3 py-2 text-ink-muted line-through decoration-tomato/60">
        {t("home.bento.coldNo")}<span className="font-mono text-tomato no-underline">×</span>
      </p>
    </div>
  );
}
