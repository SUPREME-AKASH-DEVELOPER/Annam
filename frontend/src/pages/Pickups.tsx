/** Pickups for both sides, plus route planning for volunteers. */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import MapView from "../components/MapView";
import PickupCalendar from "../components/PickupCalendar";
import { downloadIcs } from "../lib/ics";
import { Card, Empty, ErrorNote, Kpi, Loading, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import type { Pickup } from "../lib/types";

const STATUS_STYLE: Record<string, string> = {
  scheduled: "bg-slate-wash text-slate",
  in_transit: "bg-saffron-wash text-saffron-deep",
  completed: "bg-leaf text-paper-card",
  cancelled: "bg-ink/10 text-ink-muted",
  no_show: "bg-tomato-wash text-tomato",
};

export default function Pickups() {
  const { isNgo } = useAuth();
  const { t, locale } = useI18n();
  const { dayLabel, timeRange, statusLabel } = useLabels();
  const [pickups, setPickups] = useState<Pickup[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [route, setRoute] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [day, setDay] = useState(() => new Date());
  const [now, setNow] = useState(() => new Date());
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const load = useCallback(async () => {
    try {
      setPickups(await api.pickups());
      setUpdatedAt(new Date());
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Live: the list refreshes every 30 seconds and the countdowns tick.
  useEffect(() => {
    const refresh = window.setInterval(load, 30000);
    const tick = window.setInterval(() => setNow(new Date()), 5000);
    return () => {
      window.clearInterval(refresh);
      window.clearInterval(tick);
    };
  }, [load]);

  useLanguageEffect(load);

  async function move(pickup: Pickup, status: string) {
    if (status === "cancelled" && !window.confirm(t("pickups.confirmCancel"))) return;
    setBusy(true);
    setError(null);
    try {
      await api.setPickupStatus(pickup.id, status, {});
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function planRoute() {
    if (selected.length < 1) return;
    setBusy(true);
    try {
      setRoute(await api.planRoute(selected));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  if (error && !pickups) return <ErrorNote error={error} onRetry={load} />;
  if (!pickups) return <Loading rows={4} label={t("common.loading")} />;

  const open = pickups.filter((p) => ["scheduled", "in_transit"].includes(p.status));
  const past = pickups.filter((p) => !["scheduled", "in_transit"].includes(p.status));

  const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  const next = open
    .filter((p) => new Date(p.scheduled_end) > now)
    .sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start))[0];
  const todayCount = open.filter((p) => sameDay(new Date(p.scheduled_start), now)).length;
  const weekAhead = new Date(now.getTime() + 7 * 86400000);
  const weekCount = open.filter((p) => {
    const start = new Date(p.scheduled_start);
    return start >= new Date(now.toDateString()) && start < weekAhead;
  }).length;
  const completed = pickups.filter((p) => p.status === "completed");
  const collectedKg = completed.reduce((sum, p) => sum + (p.collected_weight_kg ?? 0), 0);
  const agenda = pickups
    .filter((p) => sameDay(new Date(p.scheduled_start), day))
    .sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start));

  const countdown = (iso: string): string => {
    const minutes = Math.round((new Date(iso).getTime() - now.getTime()) / 60000);
    if (minutes <= 0) return t("pickups.happeningNow");
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);
    if (days >= 1) return t("pickups.inDays", { days, hours: hours % 24 });
    if (hours >= 1) return t("pickups.inHours", { hours, minutes: minutes % 60 });
    return t("pickups.inMinutes", { minutes });
  };
  const secondsAgo = updatedAt ? Math.max(0, Math.round((now.getTime() - updatedAt.getTime()) / 1000)) : 0;
  const cta = isNgo
    ? <Link to="/feed" className="btn-primary text-xs">{t("sidebar.openFeed")}</Link>
    : <Link to="/surplus" className="btn-primary text-xs">{t("sidebar.listSurplus")}</Link>;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[1.75rem] text-ink">{t("pickups.title")}</h1>
          <p className="mt-0.5 text-sm text-ink-muted">
            {isNgo ? t("pickups.ngoSubtitle") : t("pickups.bizSubtitle")}
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          title={t("pickups.refresh")}
          className="chip bg-leaf text-paper-card transition-transform hover:scale-105"
        >
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-paper-card" />
          {t("feed.live")} · {t("pickups.updated", { seconds: secondsAgo })}
        </button>
      </header>

      {error && <ErrorNote error={error} />}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          label={t("pickups.next")}
          value={next ? countdown(next.scheduled_start) : "–"}
          note={next ? `${next.listing_title ?? ""}, ${isNgo ? next.donor_name ?? "" : next.recipient_name ?? ""}` : t("pickups.noneAhead")}
          tone={next ? "leaf" : "ink"}
        />
        <Kpi label={t("pickups.today")} value={todayCount} note={t("pickups.todayNote")} tone="saffron" />
        <Kpi label={t("pickups.thisWeek")} value={weekCount} note={t("pickups.weekNote")} tone="slate" />
        <Kpi
          label={t("pickups.collectedTotal")} value={num(collectedKg, 1)} unit={t("common.kg")}
          note={t("feed.completed", { count: completed.length })} tone="leaf"
        />
      </div>

      <Card className="overflow-hidden p-0">
        <PickupCalendar
          pickups={pickups} isNgo={isNgo} statusLabel={statusLabel}
          selected={day} onSelect={setDay}
        />
        <div key={day.toDateString()} className="animate-fade-up border-t border-line/10 px-5 py-4">
          <p className="label">
            {sameDay(day, now) && `${t("pickups.today")} · `}
            {day.toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long" })}
          </p>
          {agenda.length === 0 ? (
            <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-ink-muted">{t("pickups.dayEmpty")}</p>
              {cta}
            </div>
          ) : (
            <ul className="mt-3 space-y-2">
              {agenda.map((pickup) => (
                <li key={pickup.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line/10 px-3.5 py-2.5 transition-colors hover:border-leaf/40">
                  <span className="font-mono text-xs text-ink">{timeRange(pickup.scheduled_start, pickup.scheduled_end)}</span>
                  <span className="min-w-0 flex-1 truncate text-sm text-ink">
                    {pickup.listing_title}
                    <span className="text-ink-muted"> · {isNgo ? pickup.donor_name : pickup.recipient_name}</span>
                  </span>
                  <span className={`chip ${STATUS_STYLE[pickup.status]}`}>{statusLabel(pickup.status)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      <Card className="p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/10 px-5 py-4">
          <SectionTitle title={t("pickups.open", { count: open.length })} />
          {isNgo && selected.length > 0 && (
            <button className="btn-primary text-xs" onClick={planRoute} disabled={busy}>
              {t("pickups.planRoute", { count: selected.length })}
            </button>
          )}
        </div>

        {open.length === 0 ? (
          <Empty title={t("pickups.nothingBooked")}
            hint={isNgo ? t("pickups.ngoEmptyHint") : t("pickups.bizEmptyHint")}
            action={cta} />
        ) : (
          <div className="divide-y divide-line/5">
            {open.map((pickup) => (
              <div key={pickup.id} className="flex flex-wrap items-center gap-3 px-5 py-4 transition-colors hover:bg-ink/[0.02]">
                {isNgo && (
                  <input
                    type="checkbox" className="accent-leaf"
                    checked={selected.includes(pickup.id)}
                    onChange={(event) =>
                      setSelected((current) =>
                        event.target.checked
                          ? [...current, pickup.id]
                          : current.filter((id) => id !== pickup.id),
                      )
                    }
                    aria-label={`Select pickup ${pickup.id}`}
                  />
                )}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-ink">{pickup.listing_title}</p>
                  <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    {isNgo ? pickup.donor_name : pickup.recipient_name}
                    {pickup.distance_km !== null && (
                      <>
                        <span className="mx-1.5 text-ink/20">|</span>
                        {num(pickup.distance_km, 1)} km
                      </>
                    )}
                    <span className="mx-1.5 text-ink/20">|</span>
                    {dayLabel(pickup.scheduled_start)} {timeRange(pickup.scheduled_start, pickup.scheduled_end)}
                  </p>
                </div>
                <span className="chip bg-saffron-wash text-saffron-deep">
                  {countdown(pickup.scheduled_start)}
                </span>
                <span className={`chip ${STATUS_STYLE[pickup.status]}`}>
                  {statusLabel(pickup.status)}
                </span>
                <div className="flex flex-wrap gap-2">
                  <button className="btn-ghost px-3 py-1.5 text-[11px]"
                          onClick={() => downloadIcs([pickup], isNgo, `annam-pickup-${pickup.id}.ics`)}>
                    {t("cal.add")}
                  </button>
                  {pickup.status === "scheduled" && (
                    <button className="btn-ghost px-3 py-1.5 text-[11px]" disabled={busy}
                            onClick={() => move(pickup, "in_transit")}>
                      {t("pickups.onTheWay")}
                    </button>
                  )}
                  <button className="btn-primary px-3 py-1.5 text-[11px]" disabled={busy}
                          onClick={() => move(pickup, "completed")}>
                    {t("pickups.collected")}
                  </button>
                  <button className="btn-ghost px-3 py-1.5 text-[11px]" disabled={busy}
                          onClick={() => move(pickup, "cancelled")}>
                    {t("common.cancel")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {route && (
        <Card>
          <SectionTitle
            title={t("pickups.plannedRound")}
            hint={t("pickups.routeHint", {
              km: num(route.total_distance_km, 1),
              minutes: route.estimated_minutes,
              percent: num(route.improvement_pct, 1),
            })}
          />
          <div className="grid gap-4 lg:grid-cols-2">
            <ol className="space-y-2">
              {route.stops.map((stop: any) => (
                <li key={stop.order} className="flex items-start gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-leaf font-mono text-[10px] text-paper">
                    {stop.order}
                  </span>
                  <div>
                    <p className="text-sm text-ink">{stop.label}</p>
                    <p className="font-mono text-[10px] text-ink-muted">
                      {t("pickups.legEta", {
                        km: num(stop.leg_km, 1), minutes: stop.eta_minutes,
                      })}
                      {stop.weight_kg > 0 && `, ${num(stop.weight_kg, 1)} ${t("common.kg")}`}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
            <MapView
              points={route.stops.map((stop: any) => ({
                id: stop.order, latitude: stop.latitude, longitude: stop.longitude,
                label: stop.label, tone: stop.kind === "depot" ? "ink" : "leaf",
              }))}
              height={240}
            />
          </div>
          {route.warnings?.length > 0 && (
            <ul className="mt-3 space-y-1">
              {route.warnings.map((warning: string) => (
                <li key={warning} className="text-xs text-tomato">{warning}</li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {past.length > 0 && (
        <Card className="p-0">
          <div className="border-b border-line/10 px-5 py-4">
            <SectionTitle title={t("pickups.history", { count: past.length })} />
          </div>
          <div className="divide-y divide-line/5">
            {past.slice(0, 20).map((pickup) => (
              <div key={pickup.id} className="flex items-center gap-3 px-5 py-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-ink">{pickup.listing_title}</p>
                  <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    {dayLabel(pickup.scheduled_start)}
                    {pickup.collected_weight_kg !== null &&
                      ` | ${t("pickups.collectedKg", { kg: num(pickup.collected_weight_kg, 1) })}`}
                  </p>
                </div>
                <span className={`chip ${STATUS_STYLE[pickup.status]}`}>
                  {statusLabel(pickup.status)}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
