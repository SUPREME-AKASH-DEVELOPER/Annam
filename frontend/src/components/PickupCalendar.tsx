import { useMemo, useState } from "react";
import { downloadIcs } from "../lib/ics";
import { useI18n } from "../lib/i18n";
import type { Pickup } from "../lib/types";

const TONE: Record<string, string> = {
  scheduled: "border-slate/40 bg-slate-wash text-slate",
  in_transit: "border-saffron/50 bg-saffron-wash text-saffron-deep",
  completed: "border-leaf/40 bg-leaf-wash text-leaf",
  cancelled: "border-line/15 bg-ink/5 text-ink-muted line-through",
  no_show: "border-tomato/40 bg-tomato-wash text-tomato",
};

function mondayOf(date: Date): Date {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const offset = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - offset);
  return d;
}

function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

export default function PickupCalendar({ pickups, isNgo, statusLabel, selected, onSelect }: {
  pickups: Pickup[]; isNgo: boolean; statusLabel: (status: string) => string;
  /** The day whose agenda is open below the calendar. */
  selected: Date; onSelect: (day: Date) => void;
}) {
  const { t, tp, locale } = useI18n();
  const today = new Date();
  const [weekStart, setWeekStart] = useState<Date>(() => {
    const next = pickups
      .filter((p) => ["scheduled", "in_transit"].includes(p.status))
      .map((p) => new Date(p.scheduled_start))
      .sort((a, b) => a.getTime() - b.getTime())[0];
    return mondayOf(next && next > today ? next : today);
  });

  const days = useMemo(
    () => Array.from({ length: 7 }, (_, i) => {
      const d = new Date(weekStart);
      d.setDate(d.getDate() + i);
      return d;
    }),
    [weekStart],
  );

  const weekEnd = new Date(weekStart);
  weekEnd.setDate(weekEnd.getDate() + 7);
  const inWeek = pickups
    .filter((p) => {
      const start = new Date(p.scheduled_start);
      return start >= weekStart && start < weekEnd;
    })
    .sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start));

  function shift(weeks: number) {
    setWeekStart((current) => {
      const d = new Date(current);
      d.setDate(d.getDate() + weeks * 7);
      return d;
    });
  }

  const time = (iso: string) =>
    new Date(iso).toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit", hour12: true });
  const weekLabel = weekStart.toLocaleDateString(locale, { day: "numeric", month: "long" });

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/10 px-5 py-4">
        <div>
          <p className="font-display text-lg text-ink">{t("cal.title")}</p>
          <p className="text-xs text-ink-muted">
            {t("cal.weekOf", { date: weekLabel })} · {tp("cal.count", inWeek.length)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-xl border border-line/15 bg-paper-card p-0.5">
            <button type="button" onClick={() => shift(-1)} aria-label={t("cal.prevWeek")}
                    className="rounded-lg px-2.5 py-1.5 text-sm text-ink-muted hover:bg-ink/5 hover:text-ink">
              &larr;
            </button>
            <button type="button" onClick={() => { setWeekStart(mondayOf(new Date())); onSelect(new Date()); }}
                    className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-ink hover:bg-ink/5">
              {t("cal.today")}
            </button>
            <button type="button" onClick={() => shift(1)} aria-label={t("cal.nextWeek")}
                    className="rounded-lg px-2.5 py-1.5 text-sm text-ink-muted hover:bg-ink/5 hover:text-ink">
              &rarr;
            </button>
          </div>
          <button type="button" className="btn-ghost px-3 py-1.5 text-xs"
                  disabled={inWeek.length === 0}
                  onClick={() => downloadIcs(inWeek, isNgo, `annam-pickups-${weekStart.toISOString().slice(0, 10)}.ics`)}>
            {t("cal.export")}
          </button>
        </div>
      </div>

      <div
        key={weekStart.toISOString()}
        className="grid animate-fade-up grid-cols-1 divide-y divide-line/5 md:grid-cols-7 md:divide-x md:divide-y-0"
      >
        {days.map((day) => {
          const items = inWeek.filter((p) => sameDay(new Date(p.scheduled_start), day));
          const isToday = sameDay(day, today);
          const isSelected = sameDay(day, selected);
          const isPast = !isToday && day < today;
          return (
            <button
              type="button"
              key={day.toISOString()}
              onClick={() => onSelect(day)}
              aria-pressed={isSelected}
              className={`group relative min-h-[64px] p-2.5 text-left transition-colors md:min-h-[150px] ${
                isSelected ? "bg-leaf-wash/60" : isToday ? "bg-leaf-wash/30" : "hover:bg-ink/[0.03]"
              } ${isPast ? "opacity-60 hover:opacity-100" : ""}`}
            >
              {isSelected && <span className="absolute inset-x-0 top-0 h-[3px] bg-leaf" />}
              <div className="mb-2 flex items-baseline gap-1.5 md:flex-col md:gap-0">
                <span className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                  {day.toLocaleDateString(locale, { weekday: "short" })}
                </span>
                <span className={`relative font-display text-lg leading-none transition-transform group-hover:scale-110 ${isToday ? "flex h-7 w-7 items-center justify-center rounded-full bg-leaf text-paper-card md:mt-1" : "text-ink"}`}>
                  {isToday && <span className="absolute inset-0 animate-ping rounded-full bg-leaf/40" />}
                  <span className="relative">{day.getDate()}</span>
                </span>
              </div>
              <div className="space-y-1.5">
                {items.length === 0 ? (
                  <p className="text-[11px] text-ink-muted/60 md:hidden">{t("cal.empty")}</p>
                ) : items.map((pickup) => (
                  <div key={pickup.id}
                       className={`rounded-lg border px-2 py-1.5 text-[11px] leading-tight ${TONE[pickup.status] ?? TONE.scheduled}`}
                       title={`${pickup.listing_title ?? ""} · ${statusLabel(pickup.status)}`}>
                    <p className="font-mono text-[10px] opacity-80">{time(pickup.scheduled_start)}</p>
                    <p className="mt-0.5 line-clamp-2 font-semibold">{pickup.listing_title}</p>
                    <p className="mt-0.5 truncate opacity-75">{isNgo ? pickup.donor_name : pickup.recipient_name}</p>
                  </div>
                ))}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
