/** The platform console: the administrator's view across every tenant. */
import { useCallback, useEffect, useState } from "react";
import { Card, Empty, ErrorNote, Kpi, Loading, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { compact, inr, kg, num, shortDate } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import type { AdminEvent, AdminOrganization, AdminOverview, AdminUser } from "../lib/types";

type Tab = "overview" | "organizations" | "people" | "activity";

/** Five rows a page, the same rhythm the inventory table uses. */
const PAGE_SIZE = 5;

const KIND_KEY: Record<string, "admin.businesses" | "admin.ngos" | "admin.partners"> = {
  business: "admin.businesses",
  ngo: "admin.ngos",
  recovery: "admin.partners",
};

function Pager({ page, pages, onGo }: { page: number; pages: number; onGo: (n: number) => void }) {
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-end gap-2 border-t border-line/10 px-5 py-3">
      <button
        type="button" onClick={() => onGo(page - 1)} disabled={page === 1}
        className="rounded-lg border border-line/15 px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-35"
      >
        &larr;
      </button>
      <p className="font-mono text-[11px] text-ink-muted">{page} / {pages}</p>
      <button
        type="button" onClick={() => onGo(page + 1)} disabled={page === pages}
        className="rounded-lg border border-line/15 px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-35"
      >
        &rarr;
      </button>
    </div>
  );
}

/** A plain bar strip. The console needs a shape, not a chart library. */
function TrendBars({ data }: { data: { date: string; weight_kg: number }[] }) {
  const peak = Math.max(1, ...data.map((row) => row.weight_kg));
  return (
    <div className="flex h-28 items-end gap-[3px]">
      {data.map((row) => (
        <div
          key={row.date}
          title={`${row.date}: ${kg(row.weight_kg)}`}
          className="flex-1 rounded-t bg-leaf/70 transition-colors hover:bg-leaf"
          style={{ height: `${Math.max(2, (row.weight_kg / peak) * 100)}%` }}
        />
      ))}
    </div>
  );
}

export default function Admin() {
  const { t, locale } = useI18n();
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [organizations, setOrganizations] = useState<AdminOrganization[] | null>(null);
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [events, setEvents] = useState<AdminEvent[] | null>(null);
  const [matches, setMatches] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(1);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [head, orgs, people, activity] = await Promise.all([
        api.adminOverview(30),
        api.adminOrganizations(),
        api.adminUsers(),
        api.adminActivity(40),
      ]);
      setOverview(head);
      setOrganizations(orgs.items);
      setUsers(people.items);
      setEvents(activity.items);
      setMatches(activity.matches_made);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  async function setFlags(id: number, body: { is_verified?: boolean; is_active?: boolean }) {
    setBusyId(id);
    try {
      const updated = await api.adminSetOrganization(id, body);
      setOrganizations((rows) =>
        (rows ?? []).map((row) =>
          row.id === id
            ? { ...row, is_verified: updated.is_verified, is_active: updated.is_active }
            : row,
        ),
      );
      const head = await api.adminOverview(30);
      setOverview(head);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusyId(null);
    }
  }

  if (error && !overview) return <ErrorNote error={error} onRetry={load} />;
  if (!overview || !organizations || !users || !events) {
    return <Loading rows={6} label={t("common.loading")} />;
  }

  const k = overview.kpis;

  const filteredOrgs = organizations.filter(
    (org) =>
      (!kind || org.kind === kind) &&
      org.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const filteredUsers = users.filter((user) => {
    const needle = search.trim().toLowerCase();
    return (
      user.full_name.toLowerCase().includes(needle) ||
      user.email.toLowerCase().includes(needle)
    );
  });

  const rowsFor = <T,>(items: T[]) => {
    const pages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
    const current = Math.min(page, pages);
    return {
      pages,
      current,
      slice: items.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE),
    };
  };

  const orgPage = rowsFor(filteredOrgs);
  const userPage = rowsFor(filteredUsers);
  const eventPage = rowsFor(events);

  const TABS: { id: Tab; label: string }[] = [
    { id: "overview", label: t("admin.tabOverview") },
    { id: "organizations", label: t("admin.tabOrganizations") },
    { id: "people", label: t("admin.tabPeople") },
    { id: "activity", label: t("admin.tabActivity") },
  ];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("admin.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">{t("admin.subtitle")}</p>
      </header>

      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            onClick={() => {
              setTab(item.id);
              setPage(1);
              setSearch("");
            }}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === item.id
                ? "bg-ink text-paper"
                : "border border-line/15 text-ink hover:bg-ink/5"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error && (
        <p className="rounded-xl bg-tomato-wash px-3.5 py-2.5 text-sm text-tomato">{error}</p>
      )}

      {tab === "overview" && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Kpi label={t("admin.organizations")} value={num(k.organizations)}
              note={`${num(k.businesses)} ${t("admin.businesses")} | ${num(k.ngos)} ${t("admin.ngos")}`} />
            <Kpi label={t("admin.users")} value={num(k.users)}
              note={`${num(k.recovery_partners)} ${t("admin.partners")}`} />
            <Kpi label={t("admin.pendingVerification")} value={num(k.pending_verification)}
              tone={k.pending_verification > 0 ? "saffron" : "leaf"} />
            <Kpi label={t("admin.atRisk")} value={num(k.batches_at_risk)}
              tone={k.batches_at_risk > 0 ? "tomato" : "leaf"} />
            <Kpi label={t("admin.liveListings")} value={num(k.listings_live)} tone="leaf" />
            <Kpi label={t("admin.completedPickups")} value={num(k.pickups_completed)}
              note={`${num(k.pickups_upcoming)} ${t("admin.upcoming")}`} tone="leaf" />
            <Kpi label={t("admin.fulfilment")} value={`${Math.round(k.fulfilment_rate * 100)}%`}
              note={`${num(k.pickups_missed)} ${t("admin.missed")}`}
              tone={k.fulfilment_rate >= 0.8 ? "leaf" : "saffron"} />
            <Kpi label={t("admin.value")} value={inr(k.value_inr)} tone="leaf" />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <Kpi label={t("admin.rescued")} value={compact(k.weight_kg)} unit="kg" tone="leaf" />
            <Kpi label={t("admin.meals")} value={compact(k.meals)} tone="leaf" />
            <Kpi label={t("admin.co2")} value={compact(k.co2e_avoided_kg)} unit="kg" tone="leaf" />
          </div>

          <Card>
            <SectionTitle title={t("admin.trend")} hint={t("admin.trendHint")} />
            <div className="mt-4">
              <TrendBars data={overview.trend} />
            </div>
          </Card>
        </>
      )}

      {tab === "organizations" && (
        <Card className="p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/10 px-5 py-4">
            <SectionTitle title={`${t("admin.organizations")} (${filteredOrgs.length})`} />
            <div className="flex flex-wrap gap-2">
              <select
                className="input max-w-[170px]" aria-label={t("admin.allKinds")}
                value={kind}
                onChange={(event) => {
                  setKind(event.target.value);
                  setPage(1);
                }}
              >
                <option value="">{t("admin.allKinds")}</option>
                {["business", "ngo", "recovery"].map((option) => (
                  <option key={option} value={option}>{t(KIND_KEY[option])}</option>
                ))}
              </select>
              <input
                className="input max-w-[220px]" placeholder={t("admin.searchOrgs")}
                aria-label={t("admin.searchOrgs")} value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(1);
                }}
              />
            </div>
          </div>

          {filteredOrgs.length === 0 ? (
            <Empty title={t("admin.emptyOrgs")} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-sm">
                  <thead>
                    <tr className="border-b border-line/10 text-left">
                      {[t("admin.organizations"), t("common.category"), t("admin.contribution"),
                        t("admin.verified"), ""].map((head, index) => (
                        <th key={index} className="label px-5 py-2.5 font-medium">{head}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {orgPage.slice.map((org) => (
                      <tr key={org.id} className="border-b border-line/5">
                        <td className="px-5 py-3">
                          <p className="font-medium text-ink">{org.name}</p>
                          <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                            {org.city ?? ""}{org.subtype ? ` | ${org.subtype}` : ""}
                          </p>
                        </td>
                        <td className="px-5 py-3 text-xs text-ink-muted">
                          {t(KIND_KEY[org.kind] ?? "admin.businesses")}
                        </td>
                        <td className="px-5 py-3 font-mono text-[11px] text-ink-muted">
                          {num(org.listings)} {t("admin.listings")} | {num(org.pickups_donated)} {t("admin.donated")} | {num(org.pickups_collected)} {t("admin.collected")}
                        </td>
                        <td className="px-5 py-3">
                          <span
                            className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${
                              !org.is_active
                                ? "bg-tomato-wash text-tomato"
                                : org.is_verified
                                  ? "bg-leaf-wash text-leaf"
                                  : "bg-saffron-wash text-saffron-deep"
                            }`}
                          >
                            {!org.is_active ? t("admin.suspended")
                              : org.is_verified ? t("admin.verified") : t("admin.unverified")}
                          </span>
                        </td>
                        <td className="px-5 py-3 text-right">
                          <div className="flex justify-end gap-2">
                            <button
                              type="button" disabled={busyId === org.id}
                              onClick={() => setFlags(org.id, { is_verified: !org.is_verified })}
                              className="rounded-lg border border-line/15 px-2.5 py-1 text-[11px] font-semibold hover:bg-ink/5 disabled:opacity-40"
                            >
                              {org.is_verified ? t("admin.unverify") : t("admin.verify")}
                            </button>
                            <button
                              type="button" disabled={busyId === org.id}
                              onClick={() => setFlags(org.id, { is_active: !org.is_active })}
                              className="rounded-lg border border-line/15 px-2.5 py-1 text-[11px] font-semibold text-tomato hover:bg-tomato-wash disabled:opacity-40"
                            >
                              {org.is_active ? t("admin.suspend") : t("admin.restore")}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={orgPage.current} pages={orgPage.pages} onGo={setPage} />
            </>
          )}
        </Card>
      )}

      {tab === "people" && (
        <Card className="p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/10 px-5 py-4">
            <SectionTitle title={`${t("admin.users")} (${filteredUsers.length})`} />
            <input
              className="input max-w-[220px]" placeholder={t("admin.searchPeople")}
              aria-label={t("admin.searchPeople")} value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
            />
          </div>
          {filteredUsers.length === 0 ? (
            <Empty title={t("admin.emptyPeople")} />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-line/10 text-left">
                      {[t("settings.fullName"), t("admin.role"), t("admin.organizations"),
                        t("admin.lastLogin")].map((head, index) => (
                        <th key={index} className="label px-5 py-2.5 font-medium">{head}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {userPage.slice.map((user) => (
                      <tr key={user.id} className="border-b border-line/5">
                        <td className="px-5 py-3">
                          <p className="font-medium text-ink">{user.full_name}</p>
                          <p className="font-mono text-[10px] text-ink-muted">{user.email}</p>
                        </td>
                        <td className="px-5 py-3 font-mono text-[11px] uppercase text-ink-muted">
                          {user.role.replace("_", " ")}
                        </td>
                        <td className="px-5 py-3 text-xs text-ink">
                          {user.organization_name ?? t("admin.noOrg")}
                        </td>
                        <td className="px-5 py-3 font-mono text-[11px] text-ink-muted">
                          {user.last_login_at
                            ? shortDate(user.last_login_at, locale)
                            : t("admin.never")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager page={userPage.current} pages={userPage.pages} onGo={setPage} />
            </>
          )}
        </Card>
      )}

      {tab === "activity" && (
        <Card className="p-0">
          <div className="border-b border-line/10 px-5 py-4">
            <SectionTitle
              title={t("admin.tabActivity")}
              hint={t("admin.matchesMade", { count: num(matches) })}
            />
          </div>
          {events.length === 0 ? (
            <Empty title={t("admin.emptyActivity")} />
          ) : (
            <>
              <ul>
                {eventPage.slice.map((event, index) => (
                  <li
                    key={`${event.kind}-${event.at}-${index}`}
                    className="flex items-start gap-3 border-b border-line/5 px-5 py-3 last:border-0"
                  >
                    <span
                      className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                        event.kind === "pickup" ? "bg-leaf" : "bg-saffron"
                      }`}
                    />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-ink">{event.title}</p>
                      <p className="mt-0.5 text-xs text-ink-muted">
                        {event.donor}
                        {event.recipient ? ` -> ${event.recipient}` : ` | ${t("admin.listed")}`}
                        <span className="mx-2 text-ink/20">|</span>
                        <span className="font-mono text-[10px] uppercase">{event.status}</span>
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                      {shortDate(event.at, locale)}
                    </span>
                  </li>
                ))}
              </ul>
              <Pager page={eventPage.current} pages={eventPage.pages} onGo={setPage} />
            </>
          )}
        </Card>
      )}
    </div>
  );
}
