/** The app frame: brand, role aware navigation, alert bell, sign out. */
import { Suspense, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import type { TranslationKey } from "../lib/locales/en";
import { LanguageSwitcher, ThemeSwitcher } from "./Switchers";
import { Wordmark } from "./Logo";
import { Avatar } from "./Avatar";
import { buzz, setSoundEnabled, soundEnabled, unlockAudioOnFirstGesture } from "../lib/buzzer";
import { Loading } from "./ui";
import { num } from "../lib/format";
import type { Alert } from "../lib/types";

const BUSINESS_NAV: { to: string; key: TranslationKey }[] = [
  { to: "/overview", key: "nav.overview" },
  { to: "/inventory", key: "nav.inventory" },
  { to: "/surplus", key: "nav.surplus" },
  { to: "/recovery", key: "nav.recovery" },
  { to: "/pickups", key: "nav.pickups" },
  { to: "/impact", key: "nav.impact" },
  { to: "/scan", key: "nav.scan" },
  { to: "/settings", key: "nav.settings" },
];

const ADMIN_NAV: { to: string; key: TranslationKey }[] = [
  { to: "/console", key: "nav.console" },
  { to: "/settings", key: "nav.settings" },
];

const KIND_LABEL: Record<string, Record<string, string>> = {
  en: { business: "Food business", ngo: "NGO or kitchen", recovery: "Recovery partner" },
  hi: { business: "खाद्य व्यवसाय", ngo: "एनजीओ या रसोई", recovery: "रिकवरी साझेदार" },
};

const NGO_NAV: { to: string; key: TranslationKey }[] = [
  { to: "/feed", key: "nav.feed" },
  { to: "/pickups", key: "nav.myPickups" },
  { to: "/recovery", key: "nav.recovery" },
  { to: "/impact", key: "nav.impact" },
  { to: "/settings", key: "nav.settings" },
];

interface GlanceRow {
  key: string;
  label: string;
  value: string;
  tone: "leaf" | "saffron" | "tomato";
}

export default function Shell() {
  const { session, signOut, isBusiness, isAdmin } = useAuth();
  const { t, language, locale } = useI18n();
  const navigate = useNavigate();
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [now, setNow] = useState(() => new Date());
  const [sound, setSound] = useState(soundEnabled);
  const [fresh, setFresh] = useState(false);
  const lastUnread = useRef<number | null>(null);
  const soundRef = useRef(sound);
  soundRef.current = sound;

  // A live clock, ticking once a second.
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => unlockAudioOnFirstGesture(), []);

  const nav = isAdmin ? ADMIN_NAV : isBusiness ? BUSINESS_NAV : NGO_NAV;
  const org = session?.organization;
  const [glance, setGlance] = useState<GlanceRow[] | null>(null);

  useEffect(() => {
    let active = true;
    if (isAdmin) return;
    const load = () =>
      api
        .alerts()
        .then((data) => {
          if (!active) return;
          setAlerts(data.items.slice(0, 12));
          setUnread(data.unread);
          // Only a rise after the first load is news: buzz and flash once.
          if (lastUnread.current !== null && data.unread > lastUnread.current) {
            if (soundRef.current) buzz();
            setFresh(true);
            window.setTimeout(() => setFresh(false), 6000);
          }
          lastUnread.current = data.unread;
        })
        .catch(() => undefined);
    load();
    const timer = window.setInterval(load, 20000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isAdmin]);

  // The sidebar had a lot of empty space, so it carries the two or three
  // numbers that decide what a user does next, refreshed on the same timer
  // as the alert bell.
  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        if (isAdmin) {
          const data = await api.adminOverview(30);
          if (!active) return;
          setGlance([
            { key: "orgs", label: t("admin.organizations"),
              value: num(data.kpis.organizations), tone: "leaf" },
            { key: "live", label: t("admin.liveListings"),
              value: num(data.kpis.listings_live), tone: "saffron" },
            { key: "meals", label: t("admin.meals"),
              value: num(data.kpis.meals), tone: "leaf" },
          ]);
        } else if (isBusiness) {
          const data = await api.businessDashboard(30);
          if (!active) return;
          setGlance([
            { key: "atRisk", label: t("overview.atHighRisk"),
              value: num(data.kpis.at_high_risk),
              tone: data.kpis.at_high_risk > 0 ? "tomato" : "leaf" },
            { key: "expiring", label: t("sidebar.expiringToday"),
              value: num(data.kpis.expiring_today),
              tone: data.kpis.expiring_today > 0 ? "saffron" : "leaf" },
            { key: "meals", label: t("sidebar.mealsThisMonth"),
              value: num(data.kpis.meals), tone: "leaf" },
          ]);
        } else {
          const data = await api.ngoDashboard(30);
          if (!active) return;
          setGlance([
            { key: "available", label: t("feed.availableNow"),
              value: num(data.kpis.listings_available_now), tone: "leaf" },
            { key: "upcoming", label: t("sidebar.upcomingPickups"),
              value: num(data.kpis.pickups_upcoming), tone: "saffron" },
            { key: "meals", label: t("sidebar.mealsThisMonth"),
              value: num(data.kpis.meals_served), tone: "leaf" },
          ]);
        }
      } catch {
        if (active) setGlance(null);
      }
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [isBusiness, isAdmin, t]);

  const initials = (org?.name ?? session?.user.full_name ?? "A")
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();

  return (
    <div className="flex min-h-full flex-col bg-paper lg:h-screen lg:flex-row lg:overflow-hidden">
      {/* Sidebar on desktop, top bar on phones */}
      <aside className="z-20 flex shrink-0 flex-col bg-shell text-shell-text lg:h-screen lg:w-72 lg:overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-5 lg:px-6 lg:py-6">
          <Wordmark name={t("app.name")} tagline={t("app.tagline")} />
          <button
            className="rounded-lg p-2 text-shell-text/70 hover:bg-shell-text/10 lg:hidden"
            onClick={() => setMenuOpen((value) => !value)}
            aria-label={t("common.menu")}
            aria-expanded={menuOpen}
          >
            <span className="block h-0.5 w-5 bg-current" />
            <span className="mt-1.5 block h-0.5 w-5 bg-current" />
            <span className="mt-1.5 block h-0.5 w-5 bg-current" />
          </button>
        </div>

        <div className={`${menuOpen ? "flex" : "hidden"} items-center gap-2 px-5 pb-4 sm:hidden`}>
          <LanguageSwitcher tone="shell" />
          <ThemeSwitcher tone="shell" />
        </div>

        <nav className={`${menuOpen ? "block" : "hidden"} px-3 pb-4 lg:block`}>
          {nav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                `group relative mb-1.5 flex items-center gap-3 rounded-xl px-4 py-3 text-[20px] font-medium transition-colors ${
                  isActive
                    ? "bg-shell-text/12 text-shell-text"
                    : "text-shell-text/60 hover:bg-shell-text/8 hover:text-shell-text/95"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={`absolute left-0 h-7 w-[3px] rounded-r-full bg-saffron transition-opacity ${
                      isActive ? "opacity-100" : "opacity-0"
                    }`}
                  />
                  {t(item.key)}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Today at a glance. Live, and the reason to look at the sidebar. */}
        <div className={`${menuOpen ? "block" : "hidden"} px-5 pb-4 lg:my-auto lg:block lg:pb-2`}>
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-shell-text/60">
            {t("sidebar.today")}
          </p>
          <div className="mt-3 space-y-2.5">
            {(glance ?? []).map((row) => (
              <div key={row.key} className="flex items-baseline justify-between gap-2">
                <span className="truncate text-[16px] text-shell-text/75">
                  {row.label}
                </span>
                <span
                  className={`font-display text-2xl leading-none ${
                    row.tone === "tomato" ? "text-tomato"
                      : row.tone === "saffron" ? "text-saffron" : "text-shell-text"
                  }`}
                >
                  {row.value}
                </span>
              </div>
            ))}
            {glance === null && (
              <div className="space-y-2.5">
                {[0, 1, 2].map((index) => (
                  <div key={index} className="h-4 animate-pulse rounded bg-shell-text/10" />
                ))}
              </div>
            )}
          </div>

          <NavLink
            to={isAdmin ? "/console" : isBusiness ? "/surplus" : "/feed"}
            onClick={() => setMenuOpen(false)}
            className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-saffron px-3 py-3.5 text-[16px] font-semibold text-shell transition-transform hover:scale-[1.02] active:scale-[0.99]"
          >
            {isAdmin ? t("admin.title")
              : isBusiness ? t("sidebar.listSurplus") : t("sidebar.openFeed")}
          </NavLink>
        </div>

        <div className="hidden border-t border-shell-text/10 px-5 py-4 lg:block">
          <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-shell-text/60">
            {t("common.signedInAs")}
          </p>
          <div className="mt-3 flex items-center gap-3">
            <Avatar avatar={session?.user.avatar} initials={initials} size={38} />
            <div className="min-w-0">
              <p className="truncate text-[17px] font-medium text-shell-text/95">
                {org?.name ?? session?.user.full_name}
              </p>
              <p className="text-[14px] text-shell-text/65">
                {isAdmin
                  ? t("admin.noOrg")
                  : KIND_LABEL[language]?.[org?.kind ?? ""] ?? org?.kind}
              </p>
            </div>
          </div>
          <button
            onClick={() => {
              signOut();
              navigate("/login");
            }}
            className="mt-4 text-[15px] text-shell-text/60 underline underline-offset-2 hover:text-shell-text"
          >
            {t("common.signOut")}
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col lg:h-screen lg:overflow-y-auto">
        <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line/10 bg-paper/90 px-5 py-3 backdrop-blur">
          <p className="flex min-w-0 items-center truncate font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            {now.toLocaleDateString(locale, {
              weekday: "long", day: "numeric", month: "long",
            })}
            <span className="mx-2 text-ink/20">|</span>
            <time
              dateTime={now.toISOString()}
              aria-label={t("common.currentTime")}
              className="rounded-md bg-ink/5 px-2 py-0.5 font-semibold tabular-nums tracking-[0.08em] text-ink"
            >
              {now.toLocaleTimeString(locale, {
                hour: "2-digit", minute: "2-digit", second: "2-digit",
              })}
            </time>
            <span className="mx-2 text-ink/20">|</span>
            {org?.name ?? t("admin.noOrg")}
          </p>

          <div className="flex items-center gap-2">
            <div className="hidden sm:flex sm:items-center sm:gap-2">
              <LanguageSwitcher />
              <ThemeSwitcher />
            </div>
            <div className={`relative ${isAdmin ? "hidden" : ""}`}>
              <button
                className={`relative rounded-lg border px-2.5 py-1.5 text-xs transition-colors hover:bg-ink/5 ${
                  fresh ? "border-tomato/60 animate-pulse" : "border-line/15"
                }`}
                onClick={() => {
                  setOpen((value) => !value);
                  setFresh(false);
                }}
                aria-label={`${t("common.alerts")}, ${unread}`}
              >
                {t("common.alerts")}
                {unread > 0 && (
                  <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-tomato opacity-60" />
                    <span className="relative flex h-4 min-w-4 items-center justify-center rounded-full bg-tomato px-1 font-mono text-[9px] text-paper-card">
                      {unread > 99 ? "99+" : unread}
                    </span>
                  </span>
                )}
              </button>

              {open && (
                <div className="absolute right-0 top-full z-30 mt-2 max-h-[420px] w-[min(92vw,380px)] overflow-auto rounded-xl border border-line/10 bg-paper-card shadow-lift">
                  <div className="flex items-center justify-between border-b border-line/10 px-4 py-2.5">
                    <p className="label">{t("common.alerts")}</p>
                    <button
                      className="ml-auto mr-3 text-[11px] text-ink-muted underline underline-offset-2 hover:text-ink"
                      aria-pressed={sound}
                      onClick={() => {
                        const next = !sound;
                        setSound(next);
                        setSoundEnabled(next);
                        if (next) buzz();
                      }}
                    >
                      {sound ? t("common.soundOn") : t("common.soundOff")}
                    </button>
                    <button
                      className="text-[11px] text-leaf underline underline-offset-2"
                      onClick={() =>
                        api.markAllRead().then(() => {
                          setUnread(0);
                          setAlerts((rows) => rows.map((row) => ({ ...row, read: true })));
                        })
                      }
                    >
                      {t("common.markAllRead")}
                    </button>
                  </div>
                  {alerts.length === 0 && (
                    <p className="px-4 py-6 text-center text-sm text-ink-muted">
                      {t("common.noAlerts")}
                    </p>
                  )}
                  {alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className={`border-b border-line/5 px-4 py-3 last:border-0 ${
                        alert.read ? "opacity-60" : ""
                      }`}
                    >
                      <div className="flex items-start gap-2">
                        <span
                          className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${
                            alert.severity === "critical"
                              ? "bg-tomato"
                              : alert.severity === "warning"
                                ? "bg-saffron"
                                : "bg-sage"
                          }`}
                        />
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-ink">{alert.title}</p>
                          <p className="mt-0.5 text-xs leading-relaxed text-ink-muted">
                            {alert.body}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <NavLink to="/settings" aria-label={t("nav.settings")} className="rounded-full ring-offset-2 ring-offset-paper transition hover:ring-2 hover:ring-leaf/40">
              <Avatar avatar={session?.user.avatar} initials={initials} size={36} />
            </NavLink>
            <button
              onClick={() => {
                signOut();
                navigate("/login");
              }}
              className="rounded-lg border border-line/15 px-2.5 py-1.5 text-xs hover:bg-ink/5 lg:hidden"
              aria-label={t("common.signOut")}
            >
              {t("common.signOut")}
            </button>
          </div>
        </header>

        <main className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-8 lg:py-7">
          <Suspense fallback={<Loading rows={4} />}>
              <Outlet />
            </Suspense>
        </main>

        <footer className="px-5 py-4 text-center font-mono text-[10px] uppercase tracking-[0.14em] text-ink-muted">
          {t("app.footer")}
        </footer>
      </div>
    </div>
  );
}
