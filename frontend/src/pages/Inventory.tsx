/** Stock on hand, with risk, markdown advice and three ways to add more. */
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import PosConnect from "../components/PosConnect";
import { Card, Empty, ErrorNote, Loading, RiskChip, SectionTitle } from "../components/ui";
import { api, BASE } from "../lib/api";
import { BAND_STYLE, inr, num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import type { Batch, TaxonomyCategory } from "../lib/types";

type Mode = "manual" | "csv" | "pos";

/** Five rows a page keeps the whole table on screen without scrolling. */
const PAGE_SIZE = 5;

export default function Inventory() {
  const { t } = useI18n();
  const { dayLabel, expiryPhrase, actionLabel, bandLabel } = useLabels();
  const [batches, setBatches] = useState<Batch[] | null>(null);
  const [categories, setCategories] = useState<TaxonomyCategory[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("manual");
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [band, setBand] = useState("");
  const [onDate, setOnDate] = useState("");
  const [discount, setDiscount] = useState<Record<number, any>>({});
  const [report, setReport] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [rows, taxonomy] = await Promise.all([api.batches(), api.taxonomy()]);
      setBatches(rows);
      setCategories(taxonomy.categories);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  async function addManually(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api.addBatch({
        product: {
          name: String(form.get("name")),
          category: String(form.get("category")) || null,
          unit: String(form.get("unit")),
          unit_price: Number(form.get("price")) || 0,
          unit_cost: Number(form.get("cost")) || 0,
        },
        quantity: Number(form.get("quantity")),
        best_before: String(form.get("best_before")),
      });
      event.currentTarget.reset();
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function uploadCsv(file: File) {
    setBusy(true);
    setReport(null);
    try {
      setReport(await api.importCsv(file));
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function loadDiscount(batchId: number) {
    if (discount[batchId]) return;
    try {
      const result = await api.discount(batchId);
      setDiscount((current) => ({ ...current, [batchId]: result.discount }));
    } catch {
      /* a missing markdown is not worth an error banner */
    }
  }

  if (error && !batches) return <ErrorNote error={error} onRetry={load} />;
  if (!batches) return <Loading rows={5} label={t("common.loading")} />;

  const visible = batches.filter((batch) => {
    const matchesName = batch.product_name
      .toLowerCase()
      .includes(search.trim().toLowerCase());
    const matchesBand = !band || (batch.risk?.band ?? "low") === band;
    const matchesDate = !onDate || batch.best_before.slice(0, 10) === onDate;
    return matchesName && matchesBand && matchesDate;
  });
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const start = (current - 1) * PAGE_SIZE;
  const rows = visible.slice(start, start + PAGE_SIZE);

  function reset() {
    setPage(1);
    setOpen(null);
  }

  function goTo(next: number) {
    setPage(Math.min(Math.max(next, 1), pages));
    setOpen(null);
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("inventory.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">
          {t("inventory.subtitle")}{" "}
          <Link to="/scan" className="text-leaf underline underline-offset-2">
            {t("nav.scan")}
          </Link>
        </p>
      </header>

      <Card>
        <div className="mb-4 flex flex-wrap gap-2">
          {(["manual", "csv", "pos"] as Mode[]).map((option) => (
            <button
              key={option}
              onClick={() => setMode(option)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                mode === option ? "bg-ink text-paper" : "border border-line/15 text-ink hover:bg-ink/5"
              }`}
            >
              {option === "manual" ? t("inventory.manual")
                : option === "csv" ? t("inventory.csv") : t("inventory.pos")}
            </button>
          ))}
        </div>

        {mode === "manual" ? (
          <form onSubmit={addManually} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="lg:col-span-3">
              <label className="label mb-1 block" htmlFor="inventory-common-item-1">{t("common.item")}</label>
              <input id="inventory-common-item-1" name="name" className="input" placeholder="Bread loaves" required />
            </div>
            <div className="lg:col-span-3">
              <label className="label mb-1 block" htmlFor="inventory-common-category-2">{t("common.category")}</label>
              <select id="inventory-common-category-2" name="category" className="input" defaultValue="">
                <option value="">{t("common.detectForMe")}</option>
                {categories.map((category) => (
                  <option key={category.key} value={category.key}>
                    {category.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="lg:col-span-2">
              <label className="label mb-1 block" htmlFor="inventory-common-quantity-3">{t("common.quantity")}</label>
              <input id="inventory-common-quantity-3" name="quantity" type="number" min="0.01" step="any" className="input" required />
            </div>
            <div className="lg:col-span-2">
              <label className="label mb-1 block" htmlFor="inventory-common-unit-4">{t("common.unit")}</label>
              <input id="inventory-common-unit-4" name="unit" className="input" defaultValue="pcs" />
            </div>
            <div className="lg:col-span-2">
              <label className="label mb-1 block" htmlFor="inventory-common-bestbefore-5">{t("common.bestBefore")}</label>
              <input id="inventory-common-bestbefore-5" name="best_before" type="date" className="input" required />
            </div>
            <div className="lg:col-span-3">
              <label className="label mb-1 block" htmlFor="inventory-common-price-6">{t("common.price")}</label>
              <input id="inventory-common-price-6" name="price" type="number" min="0" step="any" className="input" placeholder="60" />
            </div>
            <div className="lg:col-span-3">
              <label className="label mb-1 block" htmlFor="inventory-common-cost-7">{t("common.cost")}</label>
              <input id="inventory-common-cost-7" name="cost" type="number" min="0" step="any" className="input" placeholder="28" />
            </div>
            <div className="flex items-end lg:col-span-3">
              <button className="btn-primary w-full" disabled={busy}>
                {busy ? t("inventory.adding") : t("inventory.add")}
              </button>
            </div>
          </form>
        ) : mode === "pos" ? (
          <PosConnect />
        ) : (
          <div>
            <label
              htmlFor="csv"
              className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-line/20 py-9 text-center transition-colors hover:border-leaf hover:bg-leaf-wash/40"
            >
              <p className="text-sm font-medium text-ink">{t("inventory.dropCsv")}</p>
              <p className="mt-1 text-xs text-ink-muted">
                {t("inventory.csvHint")}
              </p>
              <input
                id="csv" ref={fileRef} type="file" aria-label={t("inventory.csv")} accept=".csv,text/csv" className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) uploadCsv(file);
                }}
              />
            </label>
            <a
              href={`${BASE}/inventory/csv-template`}
              className="mt-2 inline-block text-xs text-leaf underline underline-offset-2"
            >
              {t("inventory.downloadTemplate")}
            </a>

            {report && (
              <div className="mt-4 rounded-xl bg-leaf-wash p-4">
                <p className="text-sm font-medium text-leaf">
                  {t("inventory.imported", {
                    imported: String(report.imported_batches),
                    total: String(report.total_lines),
                    products: Number(report.new_products) > 0
                      ? t("inventory.newProducts", { count: String(report.new_products) })
                      : "",
                  })}
                </p>
                {Number(report.rejected_rows) > 0 && (
                  <ul className="mt-2 space-y-1">
                    {(report.errors as any[]).map((row) => (
                      <li key={row.line} className="font-mono text-[11px] text-tomato">
                        line {row.line}: {row.reason}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        )}
      </Card>

      <Card className="p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line/10 px-5 py-4">
          <SectionTitle title={t("inventory.stockOnHand", { count: visible.length })}
            hint={t("inventory.soonestFirst")} />
          <input
            className="input max-w-[220px]" placeholder={t("common.search")}
            aria-label={t("common.search")}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              reset();
            }}
          />
          <select
            className="input max-w-[170px]"
            aria-label={t("inventory.risk")}
            value={band}
            onChange={(event) => {
              setBand(event.target.value);
              reset();
            }}
          >
            <option value="">{t("common.allRisks")}</option>
            {["critical", "high", "medium", "low"].map((level) => (
              <option key={level} value={level}>
                {bandLabel(level)}
              </option>
            ))}
          </select>
          <input
            type="date"
            className="input max-w-[170px]"
            aria-label={t("common.bestBefore")}
            value={onDate}
            onChange={(event) => {
              setOnDate(event.target.value);
              reset();
            }}
          />
          {(band || onDate || search) && (
            <button
              type="button"
              onClick={() => {
                setSearch("");
                setBand("");
                setOnDate("");
                reset();
              }}
              className="text-xs font-semibold text-leaf underline underline-offset-2"
            >
              {t("common.clearFilters")}
            </button>
          )}
        </div>

        {visible.length === 0 ? (
          <Empty title={t("inventory.emptyTitle")} hint={t("inventory.emptyHint")} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-line/10 text-left">
                  {[t("common.item"), t("common.quantity"), t("common.bestBefore"),
                    t("inventory.risk"), t("inventory.whatToDo"), ""].map((head, index) => (
                    <th key={index} className="label px-5 py-2.5 font-medium">
                      {head}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((batch) => {
                  const band = batch.risk?.band ?? "low";
                  const style = BAND_STYLE[band];
                  const expanded = open === batch.id;
                  return (
                    <Fragment key={batch.id}>
                      <tr
                        className="cursor-pointer border-b border-line/5 transition-colors hover:bg-ink/[0.02]"
                        onClick={() => {
                          setOpen(expanded ? null : batch.id);
                          if (!expanded) loadDiscount(batch.id);
                        }}
                      >
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-2.5">
                            <span className={`h-2 w-2 shrink-0 rounded-full ${style.dot}`} />
                            <div>
                              <p className="font-medium text-ink">{batch.product_name}</p>
                              <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                                {batch.category.replace("_", " ")}
                                {batch.storage_location && ` | ${batch.storage_location}`}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="px-5 py-3 font-mono text-xs">
                          {num(batch.quantity)} {batch.unit}
                        </td>
                        <td className="px-5 py-3">
                          <p className="text-xs text-ink">{dayLabel(batch.best_before)}</p>
                          <p
                            className={`font-mono text-[10px] ${
                              batch.days_to_expiry <= 1 ? "text-tomato" : "text-ink-muted"
                            }`}
                          >
                            {expiryPhrase(batch.days_to_expiry)}
                          </p>
                        </td>
                        <td className="px-5 py-3">
                          <RiskChip band={band} label={bandLabel(band)} score={batch.risk?.score} />
                        </td>
                        <td className="px-5 py-3 text-xs text-ink-muted">
                          {actionLabel(batch.risk?.recommended_action)}
                        </td>
                        <td className="px-5 py-3 text-right font-mono text-[10px] text-ink-muted">
                          {expanded ? t("common.close") : t("common.why")}
                        </td>
                      </tr>

                      {expanded && (
                        <tr className="border-b border-line/5 bg-paper-deep/40">
                          <td colSpan={6} className="px-5 py-4">
                            <div className="grid gap-4 lg:grid-cols-3">
                              <div className="lg:col-span-2">
                                <p className="label mb-1">{t("inventory.whyScore")}</p>
                                <p className="text-sm leading-relaxed text-ink">
                                  {batch.risk?.explanation ?? t("inventory.notScored")}
                                </p>
                                {batch.risk && (
                                  <div className="mt-3 flex flex-wrap gap-4">
                                    {[
                                      [t("inventory.expiryPressure"), batch.risk.components.expiry_pressure],
                                      [t("inventory.surplusPressure"), batch.risk.components.surplus_pressure],
                                      [t("inventory.perishability"), batch.risk.components.perishability_weight],
                                    ].map(([label, value]) => (
                                      <div key={String(label)}>
                                        <p className="label">{label}</p>
                                        <p className="font-mono text-sm text-ink">
                                          {Math.round((Number(value) || 0) * 100)}%
                                        </p>
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>
                              <div>
                                <p className="label mb-1">{t("inventory.markdownAdvice")}</p>
                                {discount[batch.id] ? (
                                  discount[batch.id].applied ? (
                                    <>
                                      <p className="font-display text-xl text-ink">
                                        {t("inventory.percentOff", {
                                          percent: num(discount[batch.id].discount_pct),
                                        })}
                                        <span className="ml-2 text-sm text-ink-muted">
                                          {t("inventory.toPrice", {
                                            price: inr(discount[batch.id].suggested_price),
                                          })}
                                        </span>
                                      </p>
                                      <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                                        {discount[batch.id].rationale}
                                      </p>
                                    </>
                                  ) : (
                                    <p className="text-xs text-ink-muted">
                                      {discount[batch.id].rationale}
                                    </p>
                                  )
                                ) : (
                                  <p className="text-xs text-ink-muted">{t("inventory.workingItOut")}</p>
                                )}
                                <div className="mt-3 flex gap-2">
                                  <Link
                                    to={`/surplus?batch=${batch.id}`}
                                    className="btn-primary px-3 py-1.5 text-[11px]"
                                  >
                                    {t("inventory.listForDonation")}
                                  </Link>
                                  <Link
                                    to={`/recovery?batch=${batch.id}`}
                                    className="btn-ghost px-3 py-1.5 text-[11px]"
                                  >
                                    {t("nav.recovery")}
                                  </Link>
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {visible.length > PAGE_SIZE && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line/10 px-5 py-3">
            <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
              {t("common.showingRange", {
                from: String(start + 1),
                to: String(start + rows.length),
                total: String(visible.length),
              })}
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => goTo(current - 1)}
                disabled={current === 1}
                aria-label={t("common.prev")}
                className="rounded-lg border border-line/15 px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-35"
              >
                &larr;
              </button>
              <p className="font-mono text-[11px] text-ink-muted">
                {t("common.pageOf", { page: String(current), pages: String(pages) })}
              </p>
              <button
                type="button"
                onClick={() => goTo(current + 1)}
                disabled={current === pages}
                aria-label={t("common.next")}
                className="rounded-lg border border-line/15 px-2.5 py-1 text-xs font-semibold text-ink transition-colors hover:bg-ink/5 disabled:cursor-not-allowed disabled:opacity-35"
              >
                &rarr;
              </button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
