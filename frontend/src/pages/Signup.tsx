import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { LanguageSwitcher, ThemeSwitcher } from "../components/Switchers";
import { Wordmark } from "../components/Logo";
import { DotField } from "../components/home/effects";
import { useAuth } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import type { TranslationKey } from "../lib/locales/en";

type Kind = "business" | "ngo";

const CITIES: { name: string; hi: string; lat: number; lon: number }[] = [
  { name: "Pune", hi: "पुणे", lat: 18.5204, lon: 73.8567 },
  { name: "Mumbai", hi: "मुंबई", lat: 19.076, lon: 72.8777 },
  { name: "Delhi", hi: "दिल्ली", lat: 28.6139, lon: 77.209 },
  { name: "Bengaluru", hi: "बेंगलुरु", lat: 12.9716, lon: 77.5946 },
  { name: "Hyderabad", hi: "हैदराबाद", lat: 17.385, lon: 78.4867 },
  { name: "Chennai", hi: "चेन्नई", lat: 13.0827, lon: 80.2707 },
  { name: "Kolkata", hi: "कोलकाता", lat: 22.5726, lon: 88.3639 },
  { name: "Ahmedabad", hi: "अहमदाबाद", lat: 23.0225, lon: 72.5714 },
  { name: "Jaipur", hi: "जयपुर", lat: 26.9124, lon: 75.7873 },
  { name: "Lucknow", hi: "लखनऊ", lat: 26.8467, lon: 80.9462 },
];

const FOOD: { key: string; en: string; hi: string }[] = [
  { key: "cooked_meals", en: "Cooked meals", hi: "पका खाना" },
  { key: "bakery", en: "Bakery", hi: "बेकरी" },
  { key: "fruits_veg", en: "Fruits and vegetables", hi: "फल और सब्ज़ियाँ" },
  { key: "dairy", en: "Dairy", hi: "डेयरी" },
  { key: "grains_staples", en: "Grains and staples", hi: "अनाज और राशन" },
  { key: "packaged", en: "Packaged", hi: "पैक्ड" },
  { key: "beverages", en: "Beverages", hi: "पेय" },
  { key: "frozen", en: "Frozen", hi: "फ़्रोज़न" },
];

const PERKS: Record<Kind, TranslationKey[]> = {
  business: ["home.roles.business.p1", "home.roles.business.p2", "home.roles.business.p3"],
  ngo: ["home.roles.ngo.p1", "home.roles.ngo.p2", "home.roles.ngo.p3"],
};

export default function Signup() {
  const { signUp } = useAuth();
  const { t, language } = useI18n();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [kind, setKind] = useState<Kind>(params.get("as") === "ngo" ? "ngo" : "business");
  const [step, setStep] = useState<1 | 2>(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    fullName: "", email: "", password: "", phone: "",
    orgName: "", city: "Pune", address: "", pincode: "",
    capacity: "100", radius: "10", cold: false, transport: false,
    accepts: [] as string[],
  });

  const passwordOk = useMemo(
    () => form.password.length >= 8 && /\d/.test(form.password) && /[a-z]/i.test(form.password),
    [form.password],
  );
  const stepOneOk = form.fullName.trim().length >= 2 && /\S+@\S+\.\S+/.test(form.email) && passwordOk;

  function choose(next: Kind) {
    setKind(next);
    setParams({ as: next }, { replace: true });
  }

  function set<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (step === 1) {
      if (stepOneOk) setStep(2);
      return;
    }
    setBusy(true);
    setError(null);
    const city = CITIES.find((c) => c.name === form.city) ?? CITIES[0];
    try {
      const session = await signUp({
        full_name: form.fullName.trim(),
        email: form.email.trim(),
        password: form.password,
        phone: form.phone.trim() || null,
        organization: {
          name: form.orgName.trim(),
          kind,
          subtype: kind === "ngo" ? "ngo" : "shop",
          city: city.name,
          address: form.address.trim() || null,
          pincode: form.pincode.trim() || null,
          latitude: city.lat,
          longitude: city.lon,
          phone: form.phone.trim() || null,
          ...(kind === "ngo"
            ? {
                daily_capacity_meals: Math.max(0, Number(form.capacity) || 0),
                service_radius_km: Math.min(200, Math.max(1, Number(form.radius) || 10)),
                has_cold_storage: form.cold,
                has_own_transport: form.transport,
                accepted_categories: form.accepts,
              }
            : {}),
        },
      });
      navigate(session.organization?.kind === "ngo" ? "/feed" : "/overview", { replace: true });
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("signup.failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-full flex-col lg:flex-row">
      <section className="relative flex flex-col justify-between overflow-hidden bg-shell px-7 py-10 text-shell-text lg:w-[42%] lg:px-14 lg:py-14">
        <DotField />
        <div className="hero-vignette pointer-events-none absolute inset-0" />
        <div className="relative flex flex-wrap items-center justify-between gap-3">
          <Link to="/" aria-label={t("auth.backHome")}>
            <Wordmark name={t("app.name")} tagline={t("app.tagline")} size="lg" />
          </Link>
          <div className="flex items-center gap-2">
            <LanguageSwitcher tone="shell" />
            <ThemeSwitcher tone="shell" />
          </div>
        </div>

        <div key={kind} className="relative my-10 max-w-md animate-fade-up lg:my-0">
          <p className="font-mono text-[10.5px] uppercase tracking-[0.2em] text-saffron">
            {t(kind === "ngo" ? "home.roles.ngo.who" : "home.roles.business.who")}
          </p>
          <h1 className="mt-3 font-display text-[2.1rem] leading-[1.1] sm:text-[2.5rem]">
            {t(kind === "ngo" ? "home.roles.ngo.title" : "home.roles.business.title")}
          </h1>
          <ul className="mt-7 space-y-3.5">
            {PERKS[kind].map((key, index) => (
              <li key={key} className="flex items-start gap-3 text-[15px] text-shell-text/80">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-saffron font-mono text-[10px] text-shell">
                  {index + 1}
                </span>
                {t(key)}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative font-mono text-[10px] uppercase tracking-[0.14em] text-shell-text/60">
          {t("signup.terms")}
        </p>
      </section>

      <section className="flex flex-1 items-start justify-center px-6 py-12 sm:px-10 lg:items-center">
        <div className="w-full max-w-md animate-fade-up">
          <Link to="/" className="mb-8 inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted transition-colors hover:text-leaf">
            <span aria-hidden="true">&larr;</span> {t("auth.backHome")}
          </Link>
          <h2 className="font-display text-2xl text-ink">{t("signup.title")}</h2>
          <p className="mt-1 text-sm text-ink-muted">{t("signup.subtitle")}</p>

          <div className="mt-6">
            <p className="label mb-1.5">{t("signup.as")}</p>
            <div role="tablist" aria-label={t("signup.as")}
                 className="grid grid-cols-2 gap-1 rounded-xl border border-line/15 bg-paper-card p-1">
              {(["business", "ngo"] as const).map((option) => (
                <button key={option} type="button" role="tab" aria-selected={kind === option}
                        onClick={() => choose(option)}
                        className={`rounded-lg px-3 py-2 text-xs font-semibold transition-all ${
                          kind === option ? "bg-leaf text-paper-card shadow-card" : "text-ink-muted hover:bg-ink/5 hover:text-ink"
                        }`}>
                  {t(option === "ngo" ? "signup.ngo" : "signup.business")}
                </button>
              ))}
            </div>
          </div>

          <ol className="mt-6 flex items-center gap-3 text-xs">
            {[1, 2].map((n) => (
              <li key={n} className="flex flex-1 items-center gap-2">
                <span className={`flex h-6 w-6 items-center justify-center rounded-full font-mono text-[10px] transition-colors ${
                  step >= n ? "bg-leaf text-paper-card" : "bg-ink/10 text-ink-muted"
                }`}>{n}</span>
                <span className={step === n ? "font-semibold text-ink" : "text-ink-muted"}>
                  {t(n === 1 ? "signup.stepYou" : "signup.stepOrg")}
                </span>
                {n === 1 && <span className={`h-px flex-1 transition-colors ${step === 2 ? "bg-leaf" : "bg-line/15"}`} />}
              </li>
            ))}
          </ol>

          <form onSubmit={submit} className="mt-6 space-y-4" noValidate={step === 1 ? false : undefined}>
            {step === 1 ? (
              <div key="one" className="space-y-4 animate-fade-up">
                <Field id="fullName" label={t("signup.fullName")}>
                  <input id="fullName" className="input" value={form.fullName} autoComplete="name"
                         onChange={(e) => set("fullName", e.target.value)} required minLength={2} />
                </Field>
                <Field id="email" label={t("signup.email")}>
                  <input id="email" type="email" className="input" value={form.email} autoComplete="email"
                         onChange={(e) => set("email", e.target.value)} required />
                </Field>
                <Field id="password" label={t("signup.password")}
                       hint={t("signup.passwordHint")} ok={form.password ? passwordOk : undefined}>
                  <input id="password" type="password" className="input" value={form.password}
                         autoComplete="new-password" minLength={8}
                         onChange={(e) => set("password", e.target.value)} required />
                </Field>
                <Field id="phone" label={t("signup.phone")}>
                  <input id="phone" type="tel" className="input" value={form.phone} autoComplete="tel"
                         onChange={(e) => set("phone", e.target.value)} placeholder="+91" />
                </Field>
                <button type="submit" className="btn-primary w-full" disabled={!stepOneOk}>
                  {t("signup.next")}
                </button>
              </div>
            ) : (
              <div key="two" className="space-y-4 animate-fade-up">
                <Field id="orgName" label={t(kind === "ngo" ? "signup.orgNameNgo" : "signup.orgNameBusiness")}>
                  <input id="orgName" className="input" value={form.orgName} autoComplete="organization"
                         onChange={(e) => set("orgName", e.target.value)} required minLength={2} />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field id="city" label={t("signup.city")} hint={t("signup.cityNote")}>
                    <select id="city" className="input" value={form.city}
                            onChange={(e) => set("city", e.target.value)}>
                      {CITIES.map((c) => (
                        <option key={c.name} value={c.name}>{language === "hi" ? c.hi : c.name}</option>
                      ))}
                    </select>
                  </Field>
                  <Field id="pincode" label={t("signup.pincode")}>
                    <input id="pincode" className="input" value={form.pincode} inputMode="numeric"
                           maxLength={6} onChange={(e) => set("pincode", e.target.value.replace(/\D/g, ""))} />
                  </Field>
                </div>
                <Field id="address" label={t("signup.address")}>
                  <input id="address" className="input" value={form.address} autoComplete="street-address"
                         onChange={(e) => set("address", e.target.value)} />
                </Field>

                {kind === "ngo" && (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <Field id="capacity" label={t("signup.capacity")}>
                        <input id="capacity" type="number" min={0} className="input" value={form.capacity}
                               onChange={(e) => set("capacity", e.target.value)} />
                      </Field>
                      <Field id="radius" label={t("signup.radius")}>
                        <input id="radius" type="number" min={1} max={200} className="input" value={form.radius}
                               onChange={(e) => set("radius", e.target.value)} />
                      </Field>
                    </div>
                    <div className="flex flex-wrap gap-x-6 gap-y-2">
                      <label className="flex items-center gap-2 text-sm text-ink">
                        <input type="checkbox" className="h-4 w-4 accent-leaf" checked={form.cold}
                               onChange={(e) => set("cold", e.target.checked)} />
                        {t("signup.coldStorage")}
                      </label>
                      <label className="flex items-center gap-2 text-sm text-ink">
                        <input type="checkbox" className="h-4 w-4 accent-leaf" checked={form.transport}
                               onChange={(e) => set("transport", e.target.checked)} />
                        {t("signup.transport")}
                      </label>
                    </div>
                    <fieldset>
                      <legend className="label mb-2">{t("signup.accepts")}</legend>
                      <div className="flex flex-wrap gap-2">
                        {FOOD.map((food) => {
                          const on = form.accepts.includes(food.key);
                          return (
                            <button key={food.key} type="button" aria-pressed={on}
                                    onClick={() => set("accepts", on
                                      ? form.accepts.filter((k) => k !== food.key)
                                      : [...form.accepts, food.key])}
                                    className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                                      on ? "border-leaf bg-leaf text-paper-card shadow-card" : "border-line/20 text-ink-muted hover:border-leaf/50 hover:text-ink"
                                    }`}>
                              {on && <span aria-hidden="true" className="mr-1">&#10003;</span>}
                              {language === "hi" ? food.hi : food.en}
                            </button>
                          );
                        })}
                      </div>
                    </fieldset>
                  </>
                )}

                {error && (
                  <p role="alert" className="rounded-xl bg-tomato-wash px-3.5 py-2.5 text-sm text-tomato">{error}</p>
                )}

                <div className="grid grid-cols-[auto_1fr] gap-2">
                  <button type="button" className="btn-ghost" onClick={() => setStep(1)} disabled={busy}>
                    {t("signup.back")}
                  </button>
                  <button type="submit" className="btn-primary" disabled={busy || form.orgName.trim().length < 2}>
                    {busy ? t("signup.creating") : t("signup.submit")}
                  </button>
                </div>
              </div>
            )}
          </form>

          <p className="mt-6 text-center text-sm text-ink-muted">
            {t("auth.haveAccount")}{" "}
            <Link to={`/login?as=${kind}`} className="font-semibold text-leaf hover:underline">
              {t("common.signIn")}
            </Link>
          </p>
        </div>
      </section>
    </div>
  );
}

function Field({ id, label, hint, ok, children }: {
  id: string; label: string; hint?: string; ok?: boolean; children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="label mb-1.5 block">{label}</label>
      {children}
      {hint && (
        <p className={`mt-1.5 text-[11.5px] ${ok === false ? "text-tomato" : ok ? "text-leaf" : "text-ink-muted"}`}>
          {hint}
        </p>
      )}
    </div>
  );
}
