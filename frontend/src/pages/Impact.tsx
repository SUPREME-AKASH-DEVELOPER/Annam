/** What the surplus became: meals, carbon, water, and the cascade. */
import { useCallback, useEffect, useState } from "react";
import { BreakdownChart, WeeklyChart } from "../components/Charts";
import { Card, ErrorNote, Kpi, Loading, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { compact, inr, litres, num } from "../lib/format";
import { useAuth } from "../lib/auth";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import Donut from "../components/Donut";
import type { ImpactDashboard } from "../lib/types";

export default function Impact() {
  const { t } = useI18n();
  const { isNgo } = useAuth();
  const { tierLabel, tierColor } = useLabels();
  const [data, setData] = useState<ImpactDashboard | null>(null);
  const [board, setBoard] = useState<any | null>(null);
  const [certificate, setCertificate] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState(90);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [impact, leaderboard, cert] = await Promise.all([
        api.impact(days),
        api.leaderboard().catch(() => null),
        api.certificate(days).catch(() => null),
      ]);
      setData(impact);
      setBoard(leaderboard);
      setCertificate(cert);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, [days]);

  useEffect(() => {
    load();
  }, [load]);

  useLanguageEffect(load);

  if (error) return <ErrorNote error={error} onRetry={load} />;
  if (!data) return <Loading rows={4} label={t("common.loading")} />;

  const { totals, equivalents } = data;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-[1.75rem] text-ink">{t(isNgo ? "impact.titleNgo" : "impact.title")}</h1>
          <p className="mt-0.5 text-sm text-ink-muted">
            {t("impact.subtitle", { days })} {data.assumptions.note}
          </p>
        </div>
        <div className="flex gap-1.5">
          {[30, 90, 365].map((option) => (
            <button
              key={option}
              onClick={() => setDays(option)}
              className={`rounded-lg px-3 py-1.5 font-mono text-[11px] transition-colors ${
                days === option ? "bg-ink text-paper" : "border border-line/15 hover:bg-ink/5"
              }`}
            >
              {option}d
            </button>
          ))}
        </div>
      </header>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label={t("impact.mealsServed")} value={compact(totals.meals)} tone="leaf"
             note={t("impact.ofFood", { kg: num(totals.weight_kg) })} />
        <Kpi label={t("impact.foodSaved")} value={num(totals.weight_kg)} unit={t("common.kg")}
             tone="saffron" note={t("impact.rescues", { count: totals.entries })} />
        <Kpi label={t("impact.co2Avoided")} value={num(totals.co2e_avoided_kg)}
             unit={t("common.kg")} tone="slate"
             note={t("impact.likeNotDriven", { km: compact(equivalents.car_km_equivalent) })} />
        <Kpi label={t("impact.valueRescued")} value={inr(totals.value_inr)} unit={t("common.rupees")}
             note={t("impact.ofWater", { amount: litres(totals.water_litres_saved) })} />
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <SectionTitle title={t("impact.weekByWeek")} hint={t("impact.weekHint")} />
          <WeeklyChart data={data.weekly} height={240} />
        </Card>

        <Card className="lg:col-span-2">
          <SectionTitle title={t("impact.downTheCascade")} hint={t("impact.cascadeHint")} />
          <Donut
            size={168}
            thickness={24}
            centerLabel={t("impact.foodSaved")}
            centerUnit={t("common.kg")}
            format={(value) => num(value)}
            slices={data.by_tier.map((row) => ({
              key: row.tier,
              label: tierLabel(row.tier),
              value: row.weight_kg,
              color: tierColor(row.tier),
            }))}
          />
          <div className="mt-3 grid grid-cols-2 gap-2 border-t border-line/10 pt-3">
            <div>
              <p className="label">{t("impact.compostMade")}</p>
              <p className="font-display text-lg text-ink">{num(data.recovery.compost_kg, 1)} kg</p>
            </div>
            <div>
              <p className="label">{t("impact.biogasEnergy")}</p>
              <p className="font-display text-lg text-ink">{num(data.recovery.energy_kwh, 1)} kWh</p>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <SectionTitle title={t("impact.byFoodType")} />
          <BreakdownChart
            data={data.by_category.slice(0, 6).map((row) => ({
              label: row.label, value: row.weight_kg,
            }))}
            height={190}
          />
        </Card>

        {board?.leaderboard?.length > 0 && (
          <Card className="lg:col-span-3">
            <SectionTitle
              title={t("impact.leaderboard")}
              hint={t("impact.leaderboardHint", { days: board.window_days })}
            />
            <div className="space-y-1.5">
              {board.leaderboard.slice(0, 6).map((row: any) => (
                <div
                  key={row.organization_id}
                  className={`flex items-center gap-3 rounded-lg px-2.5 py-2 ${
                    board.you?.organization_id === row.organization_id ? "bg-leaf-wash" : ""
                  }`}
                >
                  <span className="w-4 font-mono text-xs text-ink-muted">{row.rank}</span>
                  <span className="min-w-0 flex-1 truncate text-sm text-ink">{row.name}</span>
                  {row.tier !== "member" && (
                    <span
                      className={`chip ${
                        row.tier === "gold" ? "bg-saffron text-ink"
                          : row.tier === "silver" ? "bg-ink/10 text-ink"
                            : "bg-saffron-wash text-saffron-deep"
                      }`}
                    >
                      {row.tier}
                    </span>
                  )}
                  <span className="w-20 text-right font-mono text-xs text-ink">
                    {num(row.weight_kg)} kg
                  </span>
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-5">
        {certificate && (
          <Card className="lg:col-span-3 border-saffron/30 bg-saffron-wash/50">
            <span className="chip bg-saffron text-ink">{t("impact.certificate")}</span>
            <h3 className="mt-3 font-display text-2xl text-ink">{certificate.organization}</h3>
            <p className="mt-2 text-sm leading-relaxed text-ink/80">{certificate.statement}</p>
            <button className="btn-ghost mt-4 text-xs no-print" onClick={() => window.print()}>
              {t("impact.printPdf")}
            </button>
          </Card>
        )}

        <Card className="lg:col-span-2">
          <SectionTitle
            title={t("impact.badges")}
            hint={t("impact.streak", { days: data.zero_waste_streak_days })}
          />
          <div className="grid grid-cols-2 gap-2">
            {data.badges.map((badge) => (
              <div
                key={badge.key}
                className={`rounded-xl border px-3 py-2.5 ${
                  badge.earned
                    ? "border-leaf/30 bg-leaf-wash"
                    : "border-line/10 bg-paper-deep"
                }`}
                title={badge.description}
              >
                <p className={`flex items-center gap-1.5 text-xs font-semibold ${
                  badge.earned ? "text-leaf" : "text-ink-muted"
                }`}>
                  <span
                    aria-hidden="true"
                    className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                      badge.earned ? "bg-leaf" : "bg-ink-muted/50"
                    }`}
                  />
                  {badge.label}
                </p>
                <p className="mt-0.5 text-[10px] leading-snug text-ink-muted">
                  {badge.description}
                </p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
