/** The business overview: what needs action today. */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ForecastChart, WeeklyChart } from "../components/Charts";
import { Card, ErrorNote, Kpi, Loading, RiskBar, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { compact, inr, num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import type { BusinessDashboard, ForecastResponse, ReorderRow } from "../lib/types";

export default function Overview() {
  const { t, tp } = useI18n();
  const { expiryPhrase, actionLabel } = useLabels();
  const [data, setData] = useState<BusinessDashboard | null>(null);
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [advice, setAdvice] = useState<ReorderRow | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [batchNote, setBatchNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const dashboard = await api.businessDashboard(30);
      setData(dashboard);

      // The headline chart follows the riskiest line in the shop.
      const top = dashboard.risk_table[0];
      if (top) {
        const [detail, reorder] = await Promise.all([
          api.batch(top.batch_id).then((batch) => api.forecast(batch.product_id, 7)),
          api.reorder().catch(() => ({ recommendations: [] as ReorderRow[] })),
        ]);
        setForecast(detail);
        setAdvice(
          reorder.recommendations.find((row) => row.product_name === top.product) ??
            reorder.recommendations[0] ?? null,
        );
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  async function runBatch() {
    setRunning(true);
    setBatchNote(null);
    try {
      const report = await api.runNightly();
      setBatchNote(t("overview.batchDone", {
        batches: report.batches_scored, risk: report.high_risk,
        seconds: report.duration_seconds,
      }));
      await load();
    } catch (problem) {
      setBatchNote(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setRunning(false);
    }
  }

  if (error) return <ErrorNote error={error} onRetry={load} />;
  if (!data) return <Loading rows={4} label={t("common.loading")} />;

  const { kpis } = data;
  const hour = new Date().getHours();
  const greeting = t(hour < 12 ? "overview.morning"
    : hour < 17 ? "overview.afternoon" : "overview.evening");
  const topRisk = data.risk_table[0];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[1.75rem] leading-tight text-ink">
            {greeting}, {data.organization.name.split(" ")[0]}
          </h1>
          <p className="mt-0.5 text-sm text-ink-muted">
            {kpis.at_high_risk > 0
              ? tp("overview.needYou", kpis.at_high_risk)
              : t("overview.nothingHighRisk")}
          </p>
        </div>
        <button className="btn-ghost text-xs" onClick={runBatch} disabled={running}>
          {running ? t("overview.running") : t("overview.runBatch")}
        </button>
      </header>

      {batchNote && (
        <p className="rounded-xl bg-leaf-wash px-4 py-2.5 text-sm text-leaf">{batchNote}</p>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          label={t("overview.atHighRisk")} value={kpis.at_high_risk} unit={t("common.items")}
          note={t("overview.expiringToday", { count: kpis.expiring_today })}
          tone={kpis.at_high_risk > 0 ? "tomato" : "leaf"}
        />
        <Kpi
          label={t("overview.surplusForecast")} value={num(kpis.surplus_kg_projected, 1)}
          unit={t("common.kg")} note={t("overview.willNotSell")} tone="saffron"
        />
        <Kpi
          label={t("overview.donated30")} value={num(kpis.donated_kg)} unit={t("common.kg")}
          note={`${compact(kpis.meals)} ${t("common.meals")}`} tone="leaf"
        />
        <Kpi
          label={t("overview.valueRescued")} value={`${inr(kpis.money_saved_inr)}`}
          unit={t("common.rupees")}
          note={t("overview.co2Avoided", { amount: num(kpis.co2e_avoided_kg) })} tone="ink"
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <SectionTitle
            title={forecast
              ? t("overview.forecastTitle", { product: forecast.product_name })
              : t("overview.forecastFallback")}
            hint={
              forecast
                ? t("overview.modelNote", {
                    backend: forecast.forecast.backend,
                    days: forecast.forecast.history_days,
                    error: forecast.forecast.mape !== null
                      ? num(forecast.forecast.mape, 1) : "-",
                  })
                : undefined
            }
          />
          {forecast ? (
            <ForecastChart data={forecast} stock={topRisk?.quantity} />
          ) : (
            <p className="py-10 text-center text-sm text-ink-muted">
              {t("overview.noForecast")}
            </p>
          )}
        </Card>

        <Card className="lg:col-span-2">
          <SectionTitle
            title={t("overview.wasteRisk")}
            hint={t("overview.wasteRiskHint")}
            action={
              <Link to="/inventory" className="text-xs text-leaf underline underline-offset-2">
                {t("overview.allStock")}
              </Link>
            }
          />
          <div className="space-y-3">
            {data.risk_table.slice(0, 6).map((row) => (
              <div key={row.batch_id} className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-ink">{row.product}</p>
                  <p className="font-mono text-[10px] uppercase tracking-wider text-ink-muted">
                    {num(row.quantity)} {row.unit}
                    <span className="mx-1.5 text-ink/20">|</span>
                    {expiryPhrase(row.days_to_expiry)}
                  </p>
                </div>
                <RiskBar score={row.score} band={row.band} />
              </div>
            ))}
            {data.risk_table.length === 0 && (
              <p className="py-6 text-center text-sm text-ink-muted">{t("overview.noStock")}</p>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        {advice && (
          <Card className="border-leaf/25 bg-leaf-wash lg:col-span-3">
            <span className="chip bg-leaf text-paper-card">{t("overview.aiSuggestion")}</span>
            <h3 className="mt-3 font-display text-xl leading-snug text-ink">
              {advice.recommended_quantity <= 0
                ? t("overview.orderNone", { product: advice.product_name.toLowerCase() })
                : advice.previous_order_quantity > advice.recommended_quantity
                  ? t("overview.orderInstead", {
                      quantity: num(advice.recommended_quantity),
                      product: advice.product_name.toLowerCase(),
                      previous: num(advice.previous_order_quantity),
                    })
                  : t("overview.orderNext", {
                      quantity: num(advice.recommended_quantity),
                      product: advice.product_name.toLowerCase(),
                    })}
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-ink/75">{advice.rationale}</p>
            {advice.expected_saving_inr > 0 && (
              <p className="mt-3 font-mono text-xs text-leaf">
                {t("overview.savesPerOrder", { amount: inr(advice.expected_saving_inr) })}
              </p>
            )}
          </Card>
        )}

        {topRisk && (
          <Card className="lg:col-span-2">
            <span className={`chip ${topRisk.band === "critical" ? "bg-tomato text-paper" : "bg-saffron-wash text-saffron-deep"}`}>
              {t("overview.readyToAct")}
            </span>
            <h3 className="mt-3 font-display text-xl text-ink">
              {num(topRisk.projected_surplus, 1)} {topRisk.unit} {topRisk.product.toLowerCase()}
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-ink/75">{topRisk.explanation}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link
                to={`/${topRisk.recommended_action === "assess_recovery" ? "recovery" : "surplus"}?batch=${topRisk.batch_id}`}
                className="btn-primary text-xs"
              >
                {actionLabel(topRisk.recommended_action)}
              </Link>
              <Link to="/inventory" className="btn-ghost text-xs">
                {t("overview.openStock")}
              </Link>
            </div>
          </Card>
        )}
      </div>

      <Card>
        <SectionTitle
          title={t("overview.weeklyTitle")}
          hint={t("overview.weeklyHint")}
          action={
            <Link to="/impact" className="text-xs text-leaf underline underline-offset-2">
              {t("overview.fullImpact")}
            </Link>
          }
        />
        <WeeklyChart data={data.weekly} />
      </Card>
    </div>
  );
}
