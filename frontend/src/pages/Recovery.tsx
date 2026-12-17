/**
 * The waste to resource cascade.
 *
 * The screen deliberately shows the rungs that were refused as well as the
 * one that was chosen, because the refusals are the safety story.
 */
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import CascadeAccordion from "../components/CascadeAccordion";
import type { TranslationKey } from "../lib/locales/en";
import { Card, ErrorNote, Loading, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { num } from "../lib/format";
import { useI18n, useLanguageEffect } from "../lib/i18n";
import { useLabels } from "../lib/labels";
import type { Batch, CascadeDecision } from "../lib/types";

const CONDITIONS = [
  "fresh", "near_expiry", "past_best_before", "stale", "spoiled", "contaminated",
] as const;

export default function Recovery() {
  const { t } = useI18n();
  const { tierLabel, tierColor, tierWash } = useLabels();
  const [params] = useSearchParams();
  const { isBusiness } = useAuth();
  const [cascade, setCascade] = useState<any | null>(null);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [records, setRecords] = useState<any[]>([]);
  const [result, setResult] = useState<{ decision: CascadeDecision; suggested_partners: any[]; committed: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [batchId, setBatchId] = useState<string>(params.get("batch") ?? "");
  const [condition, setCondition] = useState("past_best_before");
  const [weight, setWeight] = useState("10");
  const [daysPast, setDaysPast] = useState("1");
  const [checks, setChecks] = useState<Record<string, boolean>>({});

  const load = useCallback(async () => {
    try {
      const [reference, stock, history] = await Promise.all([
        api.cascade(),
        isBusiness ? api.batches().catch(() => [] as Batch[]) : Promise.resolve([] as Batch[]),
        api.recoveryRecords().catch(() => ({ records: [] })),
      ]);
      setCascade(reference);
      setBatches(stock);
      setRecords(history.records);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, [isBusiness]);

  useEffect(() => {
    load();
  }, [load]);

  // Arriving with a batch fills in how many days past its date it is.
  useEffect(() => {
    const selected = batches.find((row) => String(row.id) === batchId);
    if (selected) setDaysPast(String(Math.max(0, -selected.days_to_expiry)));
  }, [batchId, batches]);

  useLanguageEffect(load);

  async function assess(commit: boolean) {
    setBusy(true);
    setError(null);
    try {
      const selected = batches.find((row) => String(row.id) === batchId);
      const outcome = await api.assess({
        batch_id: batchId ? Number(batchId) : null,
        category: selected ? null : "other",
        condition,
        weight_kg: batchId ? null : Number(weight) || 1,
        quantity: batchId ? selected?.quantity : null,
        days_past_expiry: Number(daysPast) || 0,
        safety_checks: checks,
        commit,
      });
      setResult(outcome);
      if (commit) await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  if (!cascade) return <Loading rows={3} label={t("common.loading")} />;

  const decision = result?.decision;


  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("recovery.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">
          {t("recovery.subtitle")}
        </p>
      </header>

      <Card>
        <CascadeAccordion
          highlight={decision?.tier}
          rungs={cascade.tiers.map((tier: any) => ({
            key: tier.tier,
            label: tierLabel(tier.tier),
            description: tier.description,
            color: tierColor(tier.tier),
            wash: `color-mix(in srgb, ${tierColor(tier.tier)} 16%, transparent)`,
          }))}
        />
      </Card>

      {error && <ErrorNote error={error} />}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <SectionTitle title={t("recovery.assess")} hint={t("recovery.assessHint")} />
          <div className="space-y-3.5">
            {isBusiness && (
              <div>
                <label className="label mb-1 block" htmlFor="recovery-recovery-fromstock-1">{t("recovery.fromStock")}</label>
                <select id="recovery-recovery-fromstock-1"
                  className="input" value={batchId}
                  onChange={(event) => setBatchId(event.target.value)}
                >
                  <option value="">{t("recovery.notFromStock")}</option>
                  {batches.map((batch) => (
                    <option key={batch.id} value={batch.id}>
                      {batch.product_name} ({num(batch.quantity)} {batch.unit})
                    </option>
                  ))}
                </select>
              </div>
            )}

            {!batchId && (
              <div>
                <label className="label mb-1 block" htmlFor="recovery-recovery-weightkg-2">{t("recovery.weightKg")}</label>
                <input id="recovery-recovery-weightkg-2"
                  className="input" type="number" min="0.1" step="any" value={weight}
                  onChange={(event) => setWeight(event.target.value)}
                />
              </div>
            )}

            <div className="grid gap-3">
              <div>
                <label className="label mb-1 block" htmlFor="recovery-recovery-condition-3">{t("recovery.condition")}</label>
                <select id="recovery-recovery-condition-3"
                  className="input" value={condition}
                  onChange={(event) => setCondition(event.target.value)}
                >
                  {CONDITIONS.map((value) => (
                    <option key={value} value={value}>
                      {t(`condition.${value}` as TranslationKey)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label mb-1 block" htmlFor="recovery-recovery-dayspast-4">{t("recovery.daysPast")}</label>
                <input id="recovery-recovery-dayspast-4"
                  className="input" type="number" min="0" value={daysPast}
                  onChange={(event) => setDaysPast(event.target.value)}
                />
              </div>
            </div>

            <div className="rounded-xl bg-tomato-wash/60 p-3.5">
              <p className="label mb-2 text-tomato">{t("recovery.safetyChecks")}</p>
              <div className="grid gap-1.5 sm:grid-cols-2">
                {Object.entries(cascade.animal_blocking_checks as Record<string, string>).map(
                  ([flag, description]) => (
                    <label key={flag} className="flex items-start gap-2 text-[11px] text-ink">
                      <input
                        type="checkbox" className="mt-0.5 accent-tomato"
                        checked={Boolean(checks[flag])}
                        onChange={(event) =>
                          setChecks({ ...checks, [flag]: event.target.checked })
                        }
                      />
                      <span>{description}</span>
                    </label>
                  ),
                )}
              </div>
              <p className="mt-2 text-[11px] text-tomato">
                {t("recovery.anyOneMeans")}
              </p>
            </div>

            <div className="flex gap-2">
              <button className="btn-ghost flex-1 text-xs" onClick={() => assess(false)} disabled={busy}>
                {t("recovery.whatCanBecome")}
              </button>
              <button className="btn-primary flex-1 text-xs" onClick={() => assess(true)} disabled={busy}>
                {t("recovery.recordIt")}
              </button>
            </div>
          </div>
        </Card>

        <Card>
          <SectionTitle title={t("recovery.decision")} />
          {!decision ? (
            <p className="py-12 text-center text-sm text-ink-muted">
              {t("recovery.decisionEmpty")}
            </p>
          ) : (
            <div>
              <div className="flex items-center gap-3">
                <span
                  className="flex h-12 w-12 items-center justify-center rounded-xl font-display text-lg text-paper-card"
                  style={{ background: tierColor(decision.tier) }}
                >
                  {tierLabel(decision.tier).slice(0, 1)}
                </span>
                <div>
                  <p className="font-display text-2xl text-ink">{tierLabel(decision.tier)}</p>
                  {result?.committed && (
                    <p className="font-mono text-[10px] uppercase tracking-wider text-leaf">
                      {t("recovery.recorded")}
                    </p>
                  )}
                </div>
              </div>

              <p className="mt-3 text-sm leading-relaxed text-ink">{decision.reason}</p>

              {decision.rejected_tiers.length > 0 && (
                <div className="mt-4 rounded-xl bg-paper-deep p-3.5">
                  <p className="label mb-1.5">{t("recovery.whyNotHigher")}</p>
                  <ul className="space-y-1">
                    {decision.rejected_tiers.map((row) => (
                      <li key={row.tier} className="text-xs text-ink-muted">
                        <strong className="capitalize text-ink">
                          {tierLabel(row.tier)}
                        </strong>
                        : {row.reason}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line/10 pt-3 sm:grid-cols-4">
                {decision.meals > 0 && (
                  <div><p className="label">{t("common.meals")}</p>
                    <p className="font-display text-lg">{num(decision.meals)}</p></div>
                )}
                {decision.compost_kg > 0 && (
                  <div><p className="label">{t("recovery.compost")}</p>
                    <p className="font-display text-lg">{num(decision.compost_kg, 1)} kg</p></div>
                )}
                {decision.biogas_m3 > 0 && (
                  <>
                    <div><p className="label">{t("recovery.biogas")}</p>
                      <p className="font-display text-lg">{num(decision.biogas_m3, 2)} m3</p></div>
                    <div><p className="label">{t("recovery.electricity")}</p>
                      <p className="font-display text-lg">{num(decision.electrical_kwh, 1)} kWh</p></div>
                  </>
                )}
                <div><p className="label">{t("impact.co2Avoided")}</p>
                  <p className="font-display text-lg">{num(decision.co2e_avoided_kg, 1)} kg</p></div>
              </div>

              {result && result.suggested_partners.length > 0 && (
                <div className="mt-4">
                  <p className="label mb-1.5">{t("recovery.nearestPartners")}</p>
                  {result.suggested_partners.slice(0, 3).map((partner: any) => (
                    <div key={partner.organization_id}
                         className="flex items-center justify-between py-1 text-xs">
                      <span className="text-ink">{partner.name}</span>
                      <span className="font-mono text-ink-muted">
                        {partner.distance_km !== null ? `${num(partner.distance_km, 1)} km` : ""}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      {records.length > 0 && (
        <Card className="p-0">
          <div className="border-b border-line/10 px-5 py-4">
            <SectionTitle title={t("recovery.log", { count: records.length })}
              hint={t("recovery.logHint")} />
          </div>
          <div className="divide-y divide-line/5">
            {records.slice(0, 12).map((record) => (
              <div key={record.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <span
                  className={`chip ${tierWash(record.tier)}`}
                >
                  {tierLabel(record.tier)}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm text-ink">{num(record.weight_kg, 1)} kg, {record.condition.replace(/_/g, " ")}</p>
                  <p className="text-[11px] text-ink-muted">{record.reason}</p>
                </div>
                <span className="font-mono text-[10px] text-ink-muted">{record.recorded_on}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
