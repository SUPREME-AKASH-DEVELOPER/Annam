/** List surplus food, and see which kitchens Annam would send it to. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import MapView from "../components/MapView";
import type { MapPoint } from "../components/MapView";
import { Card, Empty, ErrorNote, Loading, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import { useAuth } from "../lib/auth";
import type { Batch, Listing, Match, TaxonomyCategory } from "../lib/types";

function isoLocal(date: Date): string {
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

export default function Surplus() {
  const { session } = useAuth();
  const { t, tp } = useI18n();
  const { dayLabel, timeRange, statusLabel } = useLabels();
  const [params] = useSearchParams();
  const batchId = params.get("batch");

  const [batches, setBatches] = useState<Batch[]>([]);
  const [categories, setCategories] = useState<TaxonomyCategory[]>([]);
  const [listings, setListings] = useState<Listing[] | null>(null);
  const [preview, setPreview] = useState<{ matches: any[]; not_matched: any[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<Listing | null>(null);

  const now = new Date();
  const [form, setForm] = useState({
    title: "", category: "", quantity: "", unit: "pcs",
    best_before: new Date(now.getTime() + 86400000).toISOString().slice(0, 10),
    pickup_start: isoLocal(new Date(now.getTime() + 3600000)),
    pickup_end: isoLocal(new Date(now.getTime() + 3 * 3600000)),
    pickup_address: "",
  });

  const load = useCallback(async () => {
    try {
      const [stock, taxonomy, mine] = await Promise.all([
        api.batches(), api.taxonomy(), api.listings(),
      ]);
      setBatches(stock);
      setCategories(taxonomy.categories);
      setListings(mine);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  // Arriving from the inventory table prefills the whole form.
  useEffect(() => {
    if (!batchId || !batches.length) return;
    const batch = batches.find((row) => String(row.id) === batchId);
    if (!batch) return;
    setForm((current) => ({
      ...current,
      title: `${num(batch.risk?.projected_surplus || batch.quantity)} ${batch.unit} ${batch.product_name.toLowerCase()}`,
      category: batch.category,
      quantity: String(Math.max(1, Math.round(batch.risk?.projected_surplus || batch.quantity))),
      unit: batch.unit,
      best_before: batch.best_before,
    }));
  }, [batchId, batches]);

  const body = useMemo(
    () => ({
      title: form.title.trim() || "Surplus food",
      category: form.category || null,
      batch_id: batchId ? Number(batchId) : null,
      quantity: Number(form.quantity) || 0,
      unit: form.unit,
      best_before: form.best_before,
      pickup_start: `${form.pickup_start}:00`,
      pickup_end: `${form.pickup_end}:00`,
      pickup_address: form.pickup_address.trim() || null,
    }),
    [form, batchId],
  );

  async function checkMatches() {
    if (!body.quantity) {
      setError(t("surplus.needQuantity"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setPreview(await api.previewMatches({ ...body, batch_id: null }));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function publish(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const listing = await api.publish(body);
      setDone(listing);
      setPreview(null);
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  if (!listings) return <Loading rows={4} label={t("common.loading")} />;

  const shortlist: Match[] = done?.matches ?? preview?.matches ?? [];

  // The dark pin is always you: your own shop, whether or not anything is
  // published yet. Falls back to the listing you just published, so the map
  // still has an anchor if the account has no saved coordinates.
  const org = session?.organization;
  const youLat = org?.latitude ?? done?.latitude ?? null;
  const youLon = org?.longitude ?? done?.longitude ?? null;

  // Recipients carry their own coordinates now, so the shortlist is drawn
  // where those kitchens actually are. Anything still open on your side is
  // drawn too, which keeps the map useful before a shortlist exists.
  const openListings = (listings ?? []).filter(
    (listing) => listing.status === "published" || listing.status === "reserved",
  );
  const shortlistIds = new Set(shortlist.map((match) => match.recipient_org_id));

  const mapPoints: MapPoint[] = [
    ...(youLat !== null && youLon !== null
      ? [{
          id: "you", latitude: youLat, longitude: youLon,
          label: org?.name ?? "You", sub: org?.address ?? org?.city ?? undefined,
          tone: "ink" as const,
        }]
      : []),
    ...shortlist
      .filter((match) =>
        typeof match.latitude === "number" && typeof match.longitude === "number")
      .map((match) => ({
        id: `ngo-${match.recipient_org_id}`,
        latitude: match.latitude as number,
        longitude: match.longitude as number,
        label: match.recipient_name,
        sub: `${num(match.distance_km ?? 0, 1)} ${t("common.km")}`,
        tone: "leaf" as const,
      })),
    ...openListings
      .filter((listing) =>
        typeof listing.latitude === "number" &&
        typeof listing.longitude === "number" &&
        !shortlistIds.size)
      .map((listing) => ({
        id: `listing-${listing.id}`,
        latitude: listing.latitude as number,
        longitude: listing.longitude as number,
        label: listing.title,
        sub: statusLabel(listing.status),
        tone: (listing.requires_cold_chain ? "slate" : "saffron") as "slate" | "saffron",
      })),
  ];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("surplus.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">
          {t("surplus.subtitle")}
        </p>
      </header>

      {error && <ErrorNote error={error} />}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <SectionTitle title={t("surplus.newListing")} hint={t("surplus.publishedAtOnce")} />
          <form onSubmit={publish} className="space-y-3.5">
            <div>
              <label className="label mb-1 block" htmlFor="surplus-surplus-whatlisting-1">{t("surplus.whatListing")}</label>
              <input id="surplus-surplus-whatlisting-1"
                className="input" value={form.title} required
                placeholder="20 bread loaves"
                onChange={(event) => setForm({ ...form, title: event.target.value })}
              />
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="label mb-1 block" htmlFor="surplus-common-quantity-2">{t("common.quantity")}</label>
                <input id="surplus-common-quantity-2"
                  className="input" type="number" min="0.1" step="any" required
                  value={form.quantity}
                  onChange={(event) => setForm({ ...form, quantity: event.target.value })}
                />
              </div>
              <div>
                <label className="label mb-1 block" htmlFor="surplus-common-unit-3">{t("common.unit")}</label>
                <input id="surplus-common-unit-3"
                  className="input" value={form.unit}
                  onChange={(event) => setForm({ ...form, unit: event.target.value })}
                />
              </div>
              <div>
                <label className="label mb-1 block" htmlFor="surplus-common-bestbefore-4">{t("common.bestBefore")}</label>
                <input id="surplus-common-bestbefore-4"
                  className="input" type="date" required value={form.best_before}
                  min={isoLocal(new Date()).slice(0, 10)}
                  onChange={(event) => setForm({ ...form, best_before: event.target.value })}
                />
                {form.best_before < isoLocal(new Date()).slice(0, 10) && (
                  <p className="mt-1.5 text-xs leading-relaxed text-tomato">
                    {t("surplus.pastDate")}{" "}
                    <Link
                      to={batchId ? `/recovery?batch=${batchId}` : "/recovery"}
                      className="underline underline-offset-2"
                    >
                      {t("nav.recovery")}
                    </Link>
                  </p>
                )}
              </div>
            </div>

            <div>
              <label className="label mb-1 block" htmlFor="surplus-surplus-foodtype-5">{t("surplus.foodType")}</label>
              <select id="surplus-surplus-foodtype-5"
                className="input" value={form.category}
                onChange={(event) => setForm({ ...form, category: event.target.value })}
              >
                <option value="">{t("common.detectForMe")}</option>
                {categories.map((category) => (
                  <option key={category.key} value={category.key}>
                    {category.label}
                    {category.requires_cold_chain ? ` (${t("surplus.needsColdChain")})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label mb-1 block" htmlFor="surplus-surplus-pickupfrom-6">{t("surplus.pickupFrom")}</label>
                <input id="surplus-surplus-pickupfrom-6"
                  className="input" type="datetime-local" required value={form.pickup_start}
                  onChange={(event) => setForm({ ...form, pickup_start: event.target.value })}
                />
              </div>
              <div>
                <label className="label mb-1 block" htmlFor="surplus-surplus-pickupuntil-7">{t("surplus.pickupUntil")}</label>
                <input id="surplus-surplus-pickupuntil-7"
                  className="input" type="datetime-local" required value={form.pickup_end}
                  onChange={(event) => setForm({ ...form, pickup_end: event.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="label mb-1 block" htmlFor="surplus-surplus-pickupaddress-8">{t("surplus.pickupAddress")}</label>
              <input id="surplus-surplus-pickupaddress-8"
                className="input" value={form.pickup_address}
                placeholder={t("surplus.addressHint")}
                onChange={(event) => setForm({ ...form, pickup_address: event.target.value })}
              />
            </div>

            <div className="rounded-xl bg-paper-deep px-3.5 py-3">
              <p className="label mb-1.5">{t("surplus.notifyBy")}</p>
              <div className="flex flex-wrap gap-3 text-xs text-ink">
                {["Email", "Web push", "Telegram"].map((channel) => (
                  <label key={channel} className="flex items-center gap-1.5">
                    <input type="checkbox" defaultChecked className="accent-leaf"
                      aria-label={channel} />
                    {channel}
                  </label>
                ))}
              </div>
              <p className="mt-1.5 text-[11px] text-ink-muted">
                {t("surplus.freeNote")}
              </p>
            </div>

            <div className="flex gap-2">
              <button type="button" className="btn-ghost flex-1 text-xs" onClick={checkMatches} disabled={busy}>
                {t("surplus.checkMatches")}
              </button>
              <button type="submit" className="btn-primary flex-1" disabled={busy}>
                {busy ? t("surplus.working") : t("surplus.publish")}
              </button>
            </div>
          </form>
        </Card>

        <div className="flex flex-col gap-5">
          <Card>
            <SectionTitle
              title={t("surplus.aiMatch")}
              hint={t("surplus.matchHint")}
            />
            {done && (
              <p className="mb-3 rounded-lg bg-leaf-wash px-3 py-2 text-sm text-leaf">
                {tp("surplus.published", done.matches.length)}
              </p>
            )}

            {shortlist.length === 0 ? (
              <p className="py-8 text-center text-sm text-ink-muted">
                {t("surplus.fillForm")}
              </p>
            ) : (
              <div className="space-y-2.5">
                {shortlist.map((match: any) => (
                  <div
                    key={match.recipient_org_id}
                    className="flex items-center gap-3 rounded-xl border border-line/10 px-3.5 py-3"
                  >
                    <span className="font-display text-2xl text-leaf">
                      {Math.round(match.score)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-ink">
                        {match.recipient_name}
                      </p>
                      <p className="text-[11px] leading-snug text-ink-muted">
                        {match.explanation}
                      </p>
                    </div>
                    {match.eta_minutes != null && (
                      <span className="chip bg-slate-wash text-slate">
                        {match.eta_minutes} min
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}

            {preview?.not_matched?.length ? (
              <details className="mt-3">
                <summary className="cursor-pointer text-xs text-ink-muted">
                  {t("surplus.notOffered", { count: preview.not_matched.length })}
                </summary>
                <ul className="mt-2 space-y-1">
                  {preview.not_matched.map((row: any) => (
                    <li key={row.recipient_org_id} className="text-[11px] text-ink-muted">
                      <strong className="text-ink">{row.name}</strong>: {row.reason}
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </Card>

          <Card className="flex flex-1 flex-col">
            <SectionTitle title={t("surplus.onMap")} hint={t("surplus.mapHint")} />
            <div className="min-h-[260px] flex-1">
              <MapView points={mapPoints} height="100%" />
            </div>
          </Card>
        </div>
      </div>

      <Card className="p-0">
        <div className="border-b border-line/10 px-5 py-4">
          <SectionTitle title={t("surplus.yourListings", { count: listings.length })} />
        </div>
        {listings.length === 0 ? (
          <Empty title={t("surplus.noListings")} hint={t("surplus.noListingsHint")} />
        ) : (
          <div className="divide-y divide-line/5">
            {listings.map((listing) => (
              <div key={listing.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-ink">{listing.title}</p>
                  <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    {dayLabel(listing.pickup_start)} {timeRange(listing.pickup_start, listing.pickup_end)}
                    <span className="mx-1.5 text-ink/20">|</span>
                    {num(listing.weight_kg, 1)} kg
                    <span className="mx-1.5 text-ink/20">|</span>
                    {t("feed.aboutMeals", { count: num(listing.meals ?? 0) })}
                  </p>
                </div>
                <span
                  className={`chip ${
                    listing.status === "collected"
                      ? "bg-leaf text-paper-card"
                      : listing.status === "reserved"
                        ? "bg-saffron-wash text-saffron-deep"
                        : listing.status === "published"
                          ? "bg-leaf-wash text-leaf"
                          : "bg-ink/10 text-ink-muted"
                  }`}
                >
                  {statusLabel(listing.status)}
                </span>
                {listing.status === "published" && (
                  <button
                    className="btn-ghost px-3 py-1.5 text-[11px]"
                    onClick={() => api.withdraw(listing.id).then(load)}
                  >
                    {t("surplus.withdraw")}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
