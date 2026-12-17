import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import { useFitZoom } from "../lib/fitZoom";
import type { TranslationKey } from "../lib/locales/en";
import { LanguageSwitcher, ThemeSwitcher } from "../components/Switchers";
import { Wordmark } from "../components/Logo";
import { DotField } from "../components/home/effects";

const DEMO = [
  { role: "business", roleKey: "login.roleBusiness", email: "akash@sharmabakery.in", who: "Sharma Bakery, Pune" },
  { role: "ngo", roleKey: "login.roleNgo", email: "coordinator@hopefoundation.org", who: "Hope Foundation" },
  { role: "admin", roleKey: "login.roleAdmin", email: "admin@annam.in", who: "Annam platform" },
] as const;
type Role = (typeof DEMO)[number]["role"];

function roleFrom(value: string | null): Role {
  return value === "ngo" || value === "admin" ? value : "business";
}

const CASCADE: { tierKey: TranslationKey; noteKey: TranslationKey }[] = [
  { tierKey: "tier.human", noteKey: "tier.human.note" },
  { tierKey: "tier.animal", noteKey: "tier.animal.note" },
  { tierKey: "tier.compost", noteKey: "tier.compost.note" },
  { tierKey: "tier.biogas", noteKey: "tier.biogas.note" },
];
const DEMO_PASSWORD = "Annam@2026";

export default function Login() {
  const { signIn } = useAuth();
  const { t } = useI18n();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [role, setRole] = useState<Role>(() => roleFrom(params.get("as")));
  const [email, setEmail] = useState<string>(
    () => DEMO.find((account) => account.role === roleFrom(params.get("as")))!.email,
  );
  const [password, setPassword] = useState<string>(DEMO_PASSWORD);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function pickRole(next: Role) {
    setRole(next);
    setEmail(DEMO.find((account) => account.role === next)!.email);
    setPassword(DEMO_PASSWORD);
    setError(null);
    setParams({ as: next }, { replace: true });
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const session = await signIn(email.trim(), password);
      navigate(
        session.user.role === "admin"
          ? "/console"
          : session.organization?.kind === "ngo"
            ? "/feed"
            : "/overview",
        { replace: true },
      );
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("login.failed"));
    } finally {
      setBusy(false);
    }
  }

  const page = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLDivElement>(null);
  // Larger on big screens, but the whole form stays on one screen.
  useFitZoom(page, [form], { extra: 64 + 24, designWidth: 1100, min: 0.8 });

  return (
    <div
      ref={page}
      className="page-zoom flex min-h-full flex-col lg:min-h-[calc(100svh/var(--page-zoom,1))] lg:flex-row"
    >
      {/* The story, on the left */}
      <section className="relative flex flex-col justify-between overflow-hidden bg-shell px-7 py-10 text-shell-text lg:w-[46%] lg:px-14 lg:py-14">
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

        <div className="relative my-10 max-w-md lg:my-0">
          <h1 className="font-display text-[2.1rem] leading-[1.12] text-shell-text sm:text-[2.6rem]">
            {t("login.headline1")}
            <br />
            <span className="text-saffron">{t("login.headline2")}</span>
          </h1>
          <p className="mt-5 text-[15px] leading-relaxed text-shell-text/70">
            {t("login.blurb")}
          </p>

          <ul className="mt-8 space-y-3">
            {CASCADE.map((row, index) => (
              <li key={row.tierKey} className="flex items-start gap-3">
                <span className="mt-0.5 font-mono text-[10px] text-saffron">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <p className="text-sm text-shell-text/80">
                  <strong className="font-semibold text-shell-text">{t(row.tierKey)}</strong>
                  <span className="text-shell-text/55"> {t(row.noteKey)}</span>
                </p>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative font-mono text-[10px] uppercase tracking-[0.14em] text-shell-text/60">
          {t("login.stat")}
          <span className="mx-2">|</span>
          {t("login.statSource")}
        </p>
      </section>

      {/* The form, on the right */}
      <section className="flex flex-1 items-center justify-center px-6 py-12 sm:px-10 lg:py-8">
        <div ref={form} className="w-full max-w-sm animate-fade-up">
          <Link to="/" className="mb-8 inline-flex items-center gap-1.5 text-xs lg:mb-5 font-medium text-ink-muted transition-colors hover:text-leaf">
            <span aria-hidden="true">&larr;</span> {t("auth.backHome")}
          </Link>
          <h2 className="font-display text-2xl text-ink">{t("common.signIn")}</h2>
          <p className="mt-1 text-sm text-ink-muted">
            {t("login.subtitle")}
          </p>

          <div className="mt-6 lg:mt-4">
            <p className="label mb-1.5">{t("auth.chooseRole")}</p>
            <div role="tablist" aria-label={t("auth.chooseRole")}
                 className="grid grid-cols-3 gap-1 rounded-xl border border-line/15 bg-paper-card p-1">
              {DEMO.map((account) => (
                <button
                  key={account.role} type="button" role="tab" aria-selected={role === account.role}
                  onClick={() => pickRole(account.role)}
                  className={`rounded-lg px-2 py-2 text-xs font-semibold transition-all ${
                    role === account.role ? "bg-leaf text-paper-card shadow-card" : "text-ink-muted hover:bg-ink/5 hover:text-ink"
                  }`}
                >
                  {t(account.roleKey)}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={submit} className="mt-5 space-y-4 lg:mt-4 lg:space-y-3">
            <div>
              <label htmlFor="email" className="label mb-1.5 block">
                {t("login.email")}
              </label>
              <input
                id="email"
                type="email"
                className="input"
                value={email}
                autoComplete="username"
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </div>
            <div>
              <label htmlFor="password" className="label mb-1.5 block">
                {t("login.password")}
              </label>
              <input
                id="password"
                type="password"
                className="input"
                value={password}
                autoComplete="current-password"
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </div>

            {error && (
              <p className="rounded-xl bg-tomato-wash px-3.5 py-2.5 text-sm text-tomato">
                {error}
              </p>
            )}

            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy ? t("login.signingIn") : t("common.signIn")}
            </button>
          </form>

          <div className="mt-8 rounded-xl border border-dashed border-line/20 p-4 lg:mt-5 lg:px-4 lg:py-3">
            <p className="label mb-2.5">{t("login.demoAccounts")}</p>
            {DEMO.map((account) => (
              <button
                key={account.email}
                onClick={() => pickRole(account.role)}
                className="mb-1.5 flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-xs lg:mb-0.5 lg:py-1 transition-colors hover:bg-ink/5"
              >
                <span>
                  <strong className="text-ink">{t(account.roleKey)}</strong>
                  <span className="text-ink-muted"> {account.who}</span>
                </span>
                <span className="font-mono text-[10px] text-leaf">{t("login.use")}</span>
              </button>
            ))}
            <p className="mt-2 font-mono text-[10px] text-ink-muted">
              {t("login.passwordIs")} {DEMO_PASSWORD}
            </p>
          </div>

          {role !== "admin" && (
            <p className="mt-6 text-center text-sm text-ink-muted lg:mt-4">
              {t("auth.noAccount")}{" "}
              <Link to={`/signup?as=${role}`} className="font-semibold text-leaf hover:underline">
                {t("auth.createOne")}
              </Link>
            </p>
          )}
        </div>
      </section>
    </div>
  );
}
