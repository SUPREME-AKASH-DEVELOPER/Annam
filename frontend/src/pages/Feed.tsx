/** The NGO workspace: live donations near you, booked in one click. */
import { useCallback, useEffect, useRef, useState } from "react";
import MapView from "../components/MapView";
import type { MapPoint } from "../components/MapView";
import { Card, ErrorNote, Kpi, Loading, SectionTitle } from "../components/ui";
import { api, loadSession, wsUrl } from "../lib/api";
import { compact, num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import { useAuth } from "../lib/auth";
import type { Listing, NgoDashboard } from "../lib/types";



export default function Feed() {
  const { session } = useAuth();
  const { t } = useI18n();
  const { dayLabel, timeRange, locale } = useLabels();

  const hoursLeft = (iso: string): string => {
    const diff = (new Date(iso).getTime() - Date.now()) / 3600000;
    if (diff <= 0) return t("feed.closingNow");
    if (diff < 1) return t("feed.minutesLeft", { minutes: Math.round(diff * 60) });
    if (diff < 24) return t("feed.hoursLeft", { hours: Math.round(diff) });
    return t("feed.daysLeft", { days: Math.round(diff / 24) });
  };
  const [feed, setFeed] = useState<Listing[] | null>(null);
  const [dashboard, setDashboard] = useState<NgoDashboard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [booking, setBooking] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [live, setLive] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);

  const load = useCallback(async () => {
    try {
      const [rows, stats] = await Promise.all([api.feed(), api.ngoDashboard()]);
      setFeed(rows);
      setDashboard(stats);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  // The live feed, over the API's own WebSocket. No third party service.
  useEffect(() => {
    const token = loadSession()?.access_token;
    const url = wsUrl(`/ws/feed${token ? `?token=${token}` : ""}`);
    let socket: WebSocket;
    try {
      socket = new WebSocket(url);
    } catch {
      return;
    }
    socketRef.current = socket;

    socket.onopen = () => setLive(true);
    socket.onclose = () => setLive(false);
    socket.onerror = () => setLive(false);
    socket.onmessage = (event) => {
      try {
        const message = JSON.parse(event.data);
        if (message.type === "listing.published" || message.type === "listing.reserved") {
          load();
          if (message.type === "listing.published") {
            setNote(t("feed.newNearby", { title: message.listing?.title ?? "" }));
            window.setTimeout(() => setNote(null), 6000);
          }
        }
      } catch {
        /* ignore anything that is not ours */
      }
    };

    const ping = window.setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send("ping");
    }, 25000);

    return () => {
      window.clearInterval(ping);
      socket.close();
    };
  }, [load]);

  // A serverless host cannot hold a WebSocket open, so on Vercel the socket
  // above never connects. Rather than leave an NGO looking at a feed that
  // quietly stops updating, fall back to polling whenever the socket is not
  // live. On a host that does keep sockets (local, Docker, Render) `live`
  // turns true within a second and this never runs.
  useEffect(() => {
    if (live) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") load();
    }, 20000);
    return () => window.clearInterval(timer);
  }, [live, load]);

  async function book(listing: Listing) {
    setBooking(listing.id);
    setError(null);
    try {
      await api.book(listing.id);
      setNote(t("feed.booked", { title: listing.title }));
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBooking(null);
    }
  }

  if (error && !feed) return <ErrorNote error={error} onRetry={load} />;
  if (!feed || !dashboard) return <Loading rows={4} label={t("common.loading")} />;

  const org = session?.organization;
  // Both halves have to be real numbers. A truthiness check dropped your own
  // pin whenever a coordinate was exactly 0.
  const youPlaced =
    typeof org?.latitude === "number" && typeof org?.longitude === "number";
  const points: MapPoint[] = [
    ...(youPlaced
      ? [{ id: "you", latitude: org.latitude as number,
           longitude: org.longitude as number,
           label: org.name ?? "You", sub: org.address ?? org.city ?? undefined,
           tone: "ink" as const }]
      : []),
    ...feed.map((listing) => ({
      id: `listing-${listing.id}`,
      latitude: listing.latitude,
      longitude: listing.longitude,
      label: listing.title,
      sub: `${listing.donor_name} | ${num(listing.distance_km ?? 0, 1)} km`,
      tone: (listing.requires_cold_chain ? "slate" : "leaf") as "slate" | "leaf",
    })),
  ];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[1.75rem] text-ink">{t("feed.title")}</h1>
          <p className="mt-0.5 text-sm text-ink-muted">
            {org?.name} <span className="mx-1 text-ink/20">|</span>
            {t("feed.radius", { km: num(org?.service_radius_km ?? 10) })}
          </p>
        </div>
        <span className={`chip ${live ? "bg-leaf text-paper-card" : "bg-ink/10 text-ink-muted"}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${live ? "animate-pulse bg-paper-card" : "bg-ink-muted"}`} />
          {live ? t("feed.live") : t("feed.offline")}
        </span>
      </header>

      {note && <p className="rounded-xl bg-leaf-wash px-4 py-2.5 text-sm text-leaf">{note}</p>}
      {error && <ErrorNote error={error} />}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label={t("feed.availableNow")} value={feed.length}
             unit={feed.length === 1 ? t("common.listing") : t("common.listings")}
             note={t("feed.inRange")} tone="leaf" />
        <Kpi label={t("feed.mealsServed")} value={compact(dashboard.kpis.meals_served)}
             note={t("feed.last30")} />
        <Kpi label={t("feed.foodReceived")} value={num(dashboard.kpis.food_received_kg)} unit={t("common.kg")}
             note={t("feed.last30")} />
        <Kpi
          label={t("feed.pickups")} value={dashboard.kpis.pickups_upcoming}
          unit={t("feed.upcoming")}
          note={t("feed.completed", { count: dashboard.kpis.pickups_completed })} tone="slate"
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="flex flex-col lg:col-span-3">
          <SectionTitle
            title={`${t("feed.availableNow")} (${feed.length})`}
            hint={t("feed.listHint")}
          />
          <div className="flex flex-1 flex-col gap-3">
          {feed.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-line/15 py-12 text-center">
              <p className="font-display text-lg text-ink">{t("feed.emptyTitle")}</p>
              <p className="mt-1 max-w-sm text-sm text-ink-muted">{t("feed.emptyHint")}</p>
            </div>
          ) : (
            feed.map((listing) => (
              <div key={listing.id} className="flex animate-fade-up flex-wrap items-center gap-4 rounded-xl border border-line/10 p-4 transition-all hover:-translate-y-0.5 hover:border-leaf/40 hover:shadow-card">
                <div className="flex h-14 w-14 shrink-0 flex-col items-center justify-center rounded-xl bg-paper-deep">
                  <span className="font-display text-lg leading-none text-ink">
                    {num(listing.quantity)}
                  </span>
                  <span className="font-mono text-[9px] uppercase text-ink-muted">
                    {listing.unit}
                  </span>
                </div>

                <div className="min-w-0 flex-1">
                  <p className="font-display text-base text-ink">{listing.title}</p>
                  <p className="text-xs text-ink-muted">
                    {listing.donor_name}
                    <span className="mx-1.5 text-ink/20">|</span>
                    {num(listing.distance_km ?? 0, 1)} km
                    <span className="mx-1.5 text-ink/20">|</span>
                    {(listing.meals ?? 0) < 1
                      ? t("feed.underOneMeal")
                      : t("feed.aboutMeals", { count: num(listing.meals ?? 0) })}
                  </p>
                  <p className="mt-1 font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    {dayLabel(listing.pickup_start)} {timeRange(listing.pickup_start, listing.pickup_end)}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <span className="chip bg-saffron-wash text-saffron-deep">
                      {hoursLeft(listing.pickup_end)}
                    </span>
                    {listing.requires_cold_chain && (
                      <span className="chip bg-slate-wash text-slate">{t("surplus.needsColdChain")}</span>
                    )}
                    {listing.is_cooked && (
                      <span className="chip bg-tomato-wash text-tomato">{t("feed.cooked")}</span>
                    )}
                  </div>
                </div>

                <button
                  className="btn-primary text-xs"
                  disabled={booking === listing.id}
                  onClick={() => book(listing)}
                >
                  {booking === listing.id ? t("feed.booking") : t("feed.bookPickup")}
                </button>
              </div>
            ))
          )}
          </div>
        </Card>

        <div className="flex flex-col gap-5 lg:col-span-2">
          <Card>
            <SectionTitle title={t("surplus.onMap")} hint={t("feed.darkPinIsYou")} />
            <MapView points={points} height={240} />
          </Card>

          <Card className="flex-1">
            <SectionTitle title={t("feed.todaysPickups")} />
            {dashboard.upcoming_pickups.length === 0 ? (
              <p className="py-6 text-center text-sm text-ink-muted">{t("feed.nothingBooked")}</p>
            ) : (
              <div className="space-y-3">
                {dashboard.upcoming_pickups.map((pickup) => (
                  <div key={pickup.id} className="flex items-start gap-3">
                    <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-leaf" />
                    <div className="min-w-0">
                      <p className="font-mono text-[11px] text-ink">
                        {new Date(pickup.scheduled_start).toLocaleTimeString(locale, {
                          hour: "numeric", minute: "2-digit", hour12: true,
                        })}
                      </p>
                      <p className="truncate text-sm text-ink">{pickup.title}</p>
                      <p className="text-xs text-ink-muted">{pickup.donor}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
