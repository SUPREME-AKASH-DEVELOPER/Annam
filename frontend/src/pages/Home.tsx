import { useEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import { Link } from "react-router-dom";
import { LanguageSwitcher, ThemeSwitcher } from "../components/Switchers";
import { LogoBadge, LogoMark } from "../components/Logo";
import {
  BlurText, Container, CountUp, DotField, Magnet, RotatingWord, ScrollMarquee,
  ScrollRevealText, Spotlight, useActiveStep, useReveal,
} from "../components/home/effects";
import {
  AlertsVisual, CalendarVisual, ColdVisual, ForecastVisual, GaugeVisual, ImpactVisual,
  LanguageVisual, MatchVisual, RouteVisual, StockVisual,
} from "../components/home/visuals";
import { useI18n } from "../lib/i18n";
import { useFitZoom } from "../lib/fitZoom";
import type { TranslationKey } from "../lib/locales/en";

const Arrow = ({ className = "h-4 w-4" }: { className?: string }) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
       strokeLinejoin="round" className={className} aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
);

const NAV: { href: string; key: TranslationKey }[] = [
  { href: "#problem", key: "home.nav.problem" },
  { href: "#how", key: "home.nav.how" },
  { href: "#features", key: "home.nav.features" },
  { href: "#roles", key: "home.nav.roles" },
];

const H2 = "font-display text-[2.1rem] leading-[1.08] tracking-[-0.01em] sm:text-[2.8rem]";

function Kicker({ children, light = false }: { children: ReactNode; light?: boolean }) {
  return (
    <p className={`flex items-center gap-3 font-mono text-[10.5px] uppercase tracking-[0.22em] ${light ? "text-saffron" : "text-leaf"}`}>
      <span className={`h-px w-8 ${light ? "bg-saffron/60" : "bg-leaf/50"}`} />
      {children}
    </p>
  );
}

function Header() {
  const { t } = useI18n();
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={`fixed inset-x-0 top-0 z-50 transition-[background-color,border-color] duration-300 ${
      scrolled || open ? "border-b border-shell-text/10 bg-shell/85 backdrop-blur-xl" : "border-b border-transparent"}`}>
      <Container className="flex h-16 items-center justify-between gap-4 text-shell-text">
        <a href="#top" className="flex shrink-0 items-center gap-2.5" aria-label={t("app.name")}>
          <LogoBadge size={34} />
          <span className="font-display text-xl tracking-tight">{t("app.name")}</span>
        </a>
        <nav className="hidden items-center gap-0.5 lg:flex" aria-label="Primary">
          {NAV.map((item) => (
            <a key={item.href} href={item.href}
               className="nav-link whitespace-nowrap rounded-lg px-2.5 py-2 text-[13.5px] text-shell-text/70 transition-colors hover:text-shell-text">
              {t(item.key)}
            </a>
          ))}
        </nav>
        <div className="hidden items-center gap-2 lg:flex">
          <LanguageSwitcher tone="shell" />
          <ThemeSwitcher tone="shell" />
          <Link to="/login" className="ml-1 whitespace-nowrap rounded-xl px-3 py-2 text-sm font-semibold text-shell-text/85 hover:text-shell-text">
            {t("home.nav.signIn")}
          </Link>
          <Link to="/signup" className="btn whitespace-nowrap bg-saffron text-shell hover:bg-saffron-light">{t("home.nav.getStarted")}</Link>
        </div>
        <button className="flex h-10 w-10 items-center justify-center rounded-xl border border-shell-text/15 lg:hidden"
                onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-controls="mobile-nav" aria-label={t("home.nav.menu")}>
          <span className="relative block h-3 w-4">
            <span className={`absolute left-0 h-0.5 w-4 rounded bg-current transition-all ${open ? "top-1.5 rotate-45" : "top-0"}`} />
            <span className={`absolute left-0 top-1.5 h-0.5 w-4 rounded bg-current transition-opacity ${open ? "opacity-0" : ""}`} />
            <span className={`absolute left-0 h-0.5 w-4 rounded bg-current transition-all ${open ? "top-1.5 -rotate-45" : "top-3"}`} />
          </span>
        </button>
      </Container>
      {open && (
        <div id="mobile-nav" className="border-t border-shell-text/10 pb-6 pt-2 text-shell-text lg:hidden">
          <Container>
            <nav className="flex flex-col" aria-label="Mobile">
              {NAV.map((item) => (
                <a key={item.href} href={item.href} onClick={() => setOpen(false)}
                   className="border-b border-shell-text/10 py-3.5 font-display text-lg text-shell-text/90">{t(item.key)}</a>
              ))}
            </nav>
            <div className="mt-4 flex flex-wrap items-center gap-2"><LanguageSwitcher tone="shell" /><ThemeSwitcher tone="shell" /></div>
            <div className="mt-4 grid grid-cols-2 gap-2">
              <Link to="/login" className="btn border border-shell-text/20 text-shell-text">{t("home.nav.signIn")}</Link>
              <Link to="/signup" className="btn bg-saffron text-shell">{t("home.nav.getStarted")}</Link>
            </div>
          </Container>
        </div>
      )}
    </header>
  );
}

function HeroCard() {
  const { t } = useI18n();
  return (
    <div className="relative mx-auto w-full max-w-[430px]" aria-hidden="true">
      <div className="home-pop rounded-2xl border border-line/10 bg-paper-card p-5 text-ink shadow-lift" style={{ ["--d" as string]: "0.5s" }}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-ink-muted">{t("home.demo.risk")}</p>
            <p className="mt-1.5 font-display text-xl">{t("home.demo.batch")}</p>
            <p className="mt-0.5 text-xs text-ink-muted">{t("home.demo.batchMeta")}</p>
          </div>
          <div className="relative h-[66px] w-[66px] shrink-0">
            <svg viewBox="0 0 68 68" className="h-full w-full -rotate-90">
              <circle cx="34" cy="34" r="28" fill="none" strokeWidth="6" className="stroke-ink/10" />
              <circle cx="34" cy="34" r="28" fill="none" strokeWidth="6" strokeLinecap="round"
                      className="home-ring stroke-tomato" style={{ ["--to" as string]: "17.6" }} />
            </svg>
            <span className="absolute inset-0 flex items-center justify-center font-display text-lg"><CountUp to={90} duration={1500} /></span>
          </div>
        </div>
        <div className="mt-4 rounded-xl bg-paper-deep/70 p-3">
          <svg viewBox="0 0 300 64" className="h-16 w-full" preserveAspectRatio="none">
            <path d="M0 18 H300" className="stroke-tomato/50" strokeWidth="1.5" strokeDasharray="4 4" fill="none" />
            <path d="M0 54 C30 48 45 36 70 40 S110 26 140 32 S190 22 215 26 S260 36 300 30" fill="none" strokeWidth="2.5"
                  strokeLinecap="round" className="home-draw stroke-leaf" style={{ ["--len" as string]: "340", ["--d" as string]: "0.9s" }} />
          </svg>
          <div className="mt-1 flex items-center justify-between text-[11px]">
            <span className="text-ink-muted">{t("home.demo.forecast")}</span>
            <span className="chip bg-tomato-wash text-tomato">{t("home.demo.critical")}</span>
          </div>
        </div>
      </div>
      <div className="flex justify-center py-1.5">
        <svg width="2" height="30" viewBox="0 0 2 30"><path d="M1 0V30" className="home-draw stroke-saffron" strokeWidth="2" strokeDasharray="3 4"
          style={{ ["--len" as string]: "30", ["--d" as string]: "1.6s" }} /></svg>
      </div>
      <div className="home-pop ml-8 rounded-2xl border border-line/10 bg-paper-card p-4 text-ink shadow-lift sm:ml-12" style={{ ["--d" as string]: "1.9s" }}>
        <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-leaf">{t("home.demo.matched")} · 94</p>
        <p className="mt-1 text-sm font-semibold">{t("home.demo.ngo")}</p>
        <p className="text-[11px] text-ink-muted">{t("home.demo.ngoMeta")}</p>
        <div className="home-pop mt-3 flex items-center justify-between gap-2 rounded-xl bg-leaf px-3 py-2 text-paper-card" style={{ ["--d" as string]: "2.6s" }}>
          <span className="text-xs font-semibold">{t("home.demo.booked")}</span>
          <span className="hidden text-[11px] sm:inline">{t("home.demo.meals")}</span>
        </div>
      </div>
    </div>
  );
}

function Hero({ fitRef }: { fitRef: RefObject<HTMLDivElement> }) {
  const { t } = useI18n();
  const [before, after] = t("home.hero.rescueTpl").split("{food}");
  return (
    <section
      id="top"
      className="relative overflow-hidden bg-shell text-shell-text lg:flex lg:min-h-[calc(100svh/var(--page-zoom,1))] lg:flex-col lg:justify-center lg:pt-16"
    >
      <DotField />
      <div className="hero-vignette pointer-events-none absolute inset-0" />
      <Container className="relative grid items-center gap-14 pb-20 pt-32 lg:grid-cols-[1.25fr_1fr] lg:py-0">
        <div ref={fitRef}>
          <p className="home-pop font-mono text-[10.5px] uppercase tracking-[0.22em] text-saffron" style={{ ["--d" as string]: "0s" }}>
            {t("home.hero.kicker")}
          </p>
          <h1 className="mt-6 font-display text-[2.6rem] lg:mt-4 leading-[1.04] tracking-[-0.02em] sm:text-[3.6rem] lg:text-[3.9rem]">
            <BlurText text={t("home.hero.title1")} delay={80} className="block" />
            <span className="blur-word block text-saffron" style={{ animationDelay: "380ms" }}>
              {before}<RotatingWord words={t("home.hero.foods").split("|")} />{after}
            </span>
          </h1>
          <p className="home-pop mt-7 max-w-[34rem] lg:mt-5 text-[15.5px] leading-relaxed text-shell-text/70 sm:text-base" style={{ ["--d" as string]: "0.6s" }}>
            {t("home.hero.body")}
          </p>
          <div className="home-pop mt-9 flex flex-wrap items-center gap-3 lg:mt-7" style={{ ["--d" as string]: "0.75s" }}>
            <Magnet>
              <a href="#roles" className="btn-shine btn group bg-saffron px-5 py-3 text-shell">
                {t("home.hero.ctaPrimary")}<Arrow className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
              </a>
            </Magnet>
            <a href="#how" className="btn px-4 py-3 text-shell-text/85 underline decoration-shell-text/25 underline-offset-[6px] hover:text-shell-text hover:decoration-saffron">
              {t("home.hero.ctaSecondary")}
            </a>
          </div>
          <dl className="home-pop mt-12 grid max-w-md grid-cols-3 gap-4 border-t border-shell-text/10 pt-6 lg:mt-8 lg:pt-5" style={{ ["--d" as string]: "0.9s" }}>
            {(["home.hero.trust1", "home.hero.trust2", "home.hero.trust3"] as const).map((key, i) => (
              <div key={key}>
                <dt className="font-mono text-[10px] text-saffron">0{i + 1}</dt>
                <dd className="mt-1 text-[12.5px] leading-snug text-shell-text/70">{t(key)}</dd>
              </div>
            ))}
          </dl>
        </div>
        <HeroCard />
      </Container>
    </section>
  );
}

function Marquee() {
  const { t } = useI18n();
  return (
    <section className="border-b border-line/10 bg-paper py-10 sm:py-14">
      <ScrollMarquee items={t("home.marquee.a").split("|")} outline className="font-display text-[2.1rem] leading-[1.15] text-ink sm:text-[3.4rem]" />
      <ScrollMarquee items={t("home.marquee.b").split("|")} reverse className="mt-4 font-mono text-[12px] uppercase tracking-[0.2em] text-ink-muted sm:mt-6" />
    </section>
  );
}

function Stats() {
  const { t } = useI18n();
  const items: { node: ReactNode; label: TranslationKey }[] = [
    { node: <CountUp to={1.05} decimals={2} suffix={t("home.stats.bn")} />, label: "home.stats.tonnes" },
    { node: <CountUp to={19} suffix="%" />, label: "home.stats.share" },
    { node: <CountUp to={1} suffix={`${t("home.stats.bn")}+`} />, label: "home.stats.meals" },
    { node: <CountUp to={783} suffix={t("home.stats.mn")} />, label: "home.stats.hungry" },
  ];
  return (
    <section id="stats" className="bg-paper py-20">
      <Container>
        <div className="reveal"><Kicker>{t("home.stats.kicker")}</Kicker></div>
        <div className="mt-10 grid grid-cols-2 border-t border-line/15 lg:grid-cols-4">
          {items.map((item, i) => (
            <div key={item.label}
                 className={`reveal border-b border-line/15 py-7 pr-4 lg:border-b-0 ${i % 2 ? "border-l pl-5" : ""} ${i ? "lg:border-l lg:pl-6" : ""}`}
                 style={{ ["--d" as string]: `${i * 90}ms` }}>
              <p className="font-display text-[2.2rem] leading-none tracking-tight text-ink sm:text-[2.9rem]">{item.node}</p>
              <p className="mt-3 max-w-[15rem] text-[13.5px] leading-snug text-ink-muted">{t(item.label)}</p>
            </div>
          ))}
        </div>
        <p className="reveal mt-6 font-mono text-[10px] uppercase tracking-[0.14em] text-ink-muted">{t("home.stats.source")}</p>
      </Container>
    </section>
  );
}

function Problem() {
  const { t } = useI18n();
  return (
    <section id="problem" className="scroll-mt-16 bg-paper-deep/50 py-24 sm:py-28">
      <Container>
        <div className="reveal"><Kicker>{t("home.problem.kicker")}</Kicker></div>
        <ScrollRevealText text={t("home.problem.statement")}
                          className="mt-8 max-w-[56rem] font-display text-[1.75rem] leading-[1.22] tracking-[-0.01em] text-ink sm:text-[2.6rem]" />
        <div className="mt-16 border-t border-line/15">
          {[1, 2, 3].map((n, i) => (
            <article key={n} className="reveal group grid gap-4 border-b border-line/15 py-8 sm:grid-cols-[5rem_1fr_1fr] sm:gap-8"
                     style={{ ["--d" as string]: `${i * 100}ms` }}>
              <span className="font-display text-[2.6rem] leading-none text-ink-muted transition-colors duration-500 group-hover:text-saffron">0{n}</span>
              <div>
                <h3 className="font-display text-[1.45rem] leading-tight text-ink">{t(`home.problem.p${n}.title` as TranslationKey)}</h3>
                <p className="mt-2 text-[14.5px] leading-relaxed text-ink-muted">{t(`home.problem.p${n}.body` as TranslationKey)}</p>
              </div>
              <p className="self-end border-l-2 border-leaf pl-4 text-[14px] font-medium leading-snug text-leaf sm:self-center">
                {t(`home.problem.p${n}.fix` as TranslationKey)}
              </p>
            </article>
          ))}
        </div>
      </Container>
    </section>
  );
}

function HowItWorks() {
  const { t } = useI18n();
  const steps = [<StockVisual key="s" />, <GaugeVisual key="g" />, <MatchVisual key="m" />, <ImpactVisual key="i" />];
  const { refs, active } = useActiveStep(steps.length);
  return (
    <section id="how" className="scroll-mt-16 bg-paper py-24 sm:py-28">
      <Container className="grid gap-12 lg:grid-cols-[0.85fr_1.15fr] lg:gap-20">
        <div className="lg:sticky lg:top-28 lg:self-start">
          <div className="reveal"><Kicker>{t("home.how.kicker")}</Kicker></div>
          <h2 className={`reveal mt-4 text-ink ${H2}`}>{t("home.how.title")}</h2>
          <ol className="mt-10 hidden space-y-1 lg:block">
            {steps.map((_, i) => (
              <li key={i} className="flex items-center gap-4 py-2.5">
                <span className={`h-px transition-all duration-500 ${active === i ? "w-12 bg-saffron" : "w-6 bg-line/25"}`} />
                <span className={`font-display text-xl transition-colors duration-300 ${active === i ? "text-ink" : "text-ink-muted"}`}>
                  {t(`home.how.s${i + 1}.title` as TranslationKey)}
                </span>
              </li>
            ))}
          </ol>
        </div>
        <div className="space-y-6 lg:space-y-24 lg:py-10">
          {steps.map((visual, i) => (
            <div key={i} data-step={i} ref={(el) => { refs.current[i] = el; }} className="reveal">
            <article className={`rounded-[1.4rem] border bg-paper-card p-6 shadow-card transition-[border-color,box-shadow] duration-500 sm:p-8 ${active === i ? "border-saffron/50 shadow-lift" : "border-line/10"}`}>
              <div className="flex items-baseline justify-between">
                <span className="font-mono text-[11px] text-ink-muted">0{i + 1} / 04</span>
                <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-leaf">{t("home.how.live")}</span>
              </div>
              <h3 className="mt-3 font-display text-[1.7rem] text-ink">{t(`home.how.s${i + 1}.title` as TranslationKey)}</h3>
              <p className="mt-2 max-w-lg text-[14.5px] leading-relaxed text-ink-muted">{t(`home.how.s${i + 1}.body` as TranslationKey)}</p>
              <div className="mt-6 rounded-2xl bg-paper-deep/60 p-4 sm:p-5">{visual}</div>
            </article>
            </div>
          ))}
        </div>
      </Container>
    </section>
  );
}

function Cascade() {
  const { t } = useI18n();
  const rungs: { tier: TranslationKey; note: TranslationKey; width: string; tone: string }[] = [
    { tier: "tier.human", note: "tier.human.note", width: "100%", tone: "bg-leaf text-paper-card" },
    { tier: "tier.animal", note: "tier.animal.note", width: "87%", tone: "bg-sage text-shell" },
    { tier: "tier.compost", note: "tier.compost.note", width: "74%", tone: "bg-saffron text-shell" },
    { tier: "tier.biogas", note: "tier.biogas.note", width: "61%", tone: "bg-slate text-paper-card" },
    { tier: "tier.landfill", note: "home.cascade.landfill", width: "48%", tone: "bg-tomato text-paper-card" },
  ];
  return (
    <section className="relative overflow-hidden bg-shell py-24 text-shell-text sm:py-28">
      <DotField className="opacity-60" />
      <Container className="relative grid gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
        <div>
          <div className="reveal"><Kicker light>{t("home.cascade.kicker")}</Kicker></div>
          <h2 className={`reveal mt-4 ${H2}`}>{t("home.cascade.title")}</h2>
          <p className="reveal mt-5 max-w-md text-[15px] leading-relaxed text-shell-text/70">{t("home.cascade.body")}</p>
        </div>
        <div className="reveal space-y-2.5">
          {rungs.map((rung, i) => (
            <div key={rung.tier} className="flex items-center gap-4">
              <span className="w-6 shrink-0 font-mono text-[10px] text-shell-text/60">0{i + 1}</span>
              <div className="min-w-0 flex-1">
                <div className={`home-bar rounded-xl px-4 py-3 shadow-card ${rung.tone}`}
                     style={{ width: rung.width, minWidth: "10rem", ["--d" as string]: `${i * 140}ms` }}>
                  <p className="text-sm font-semibold leading-snug">{t(rung.tier)}</p>
                  <p className="text-[11.5px] leading-snug">{t(rung.note)}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </Container>
    </section>
  );
}

function Tile({ title, body, children, className = "", d = 0 }: {
  title: string; body: string; children: ReactNode; className?: string; d?: number;
}) {
  return (
    <Spotlight className={`reveal flex flex-col rounded-[1.4rem] border border-line/10 bg-paper-card p-5 shadow-card sm:p-6 ${className}`}
               style={{ ["--d" as string]: `${d}ms` }}>
      <div className="relative flex-1 rounded-2xl bg-paper-deep/60 p-4">{children}</div>
      <h3 className="relative mt-5 font-display text-[1.15rem] leading-snug text-ink">{title}</h3>
      <p className="relative mt-1.5 text-[13.5px] leading-relaxed text-ink-muted">{body}</p>
    </Spotlight>
  );
}

function Features() {
  const { t } = useI18n();
  const f = (n: number, part: "title" | "body") => t(`home.features.f${n}.${part}` as TranslationKey);
  return (
    <section id="features" className="scroll-mt-16 border-t border-line/10 bg-paper-deep/50 py-24 sm:py-28">
      <Container>
        <div className="max-w-2xl">
          <div className="reveal"><Kicker>{t("home.features.kicker")}</Kicker></div>
          <h2 className={`reveal mt-4 text-ink ${H2}`}>{t("home.features.title")}</h2>
        </div>
        <div className="mt-12 grid gap-4 md:grid-cols-6">
          <Tile className="md:col-span-2" title={f(1, "title")} body={f(1, "body")}><AlertsVisual /></Tile>
          <Tile className="md:col-span-4" title={f(2, "title")} body={f(2, "body")} d={80}><ForecastVisual /></Tile>
          <Tile className="md:col-span-3" title={f(5, "title")} body={f(5, "body")}><CalendarVisual /></Tile>
          <Tile className="md:col-span-3" title={f(4, "title")} body={f(4, "body")} d={80}><ColdVisual /></Tile>
          <Tile className="md:col-span-2" title={f(6, "title")} body={f(6, "body")}><RouteVisual /></Tile>
          <Tile className="md:col-span-2" title={f(3, "title")} body={f(3, "body")} d={80}><GaugeVisual value={66} /></Tile>
          <Tile className="md:col-span-2" title={f(8, "title")} body={f(8, "body")} d={160}>
            <div className="flex h-full min-h-[96px] items-center"><LanguageVisual /></div>
          </Tile>
        </div>
      </Container>
    </section>
  );
}

function Roles() {
  const { t } = useI18n();
  const roles = [
    { key: "business", accent: "bg-saffron", signUp: true },
    { key: "ngo", accent: "bg-leaf", signUp: true },
    { key: "admin", accent: "bg-slate", signUp: false },
  ] as const;
  return (
    <section id="roles" className="scroll-mt-16 bg-paper py-24 sm:py-28">
      <Container>
        <div className="grid gap-6 lg:grid-cols-2 lg:items-end">
          <div>
            <div className="reveal"><Kicker>{t("home.roles.kicker")}</Kicker></div>
            <h2 className={`reveal mt-4 text-ink ${H2}`}>{t("home.roles.title")}</h2>
          </div>
          <p className="reveal max-w-md text-[15px] leading-relaxed text-ink-muted lg:justify-self-end">{t("home.roles.body")}</p>
        </div>
        <div className="mt-12 grid gap-4 lg:grid-cols-3">
          {roles.map((role, i) => (
            <Spotlight key={role.key} className="reveal flex flex-col overflow-hidden rounded-[1.4rem] border border-line/10 bg-paper-card shadow-card"
                       style={{ ["--d" as string]: `${i * 110}ms` }}>
              <div className={`relative h-1.5 ${role.accent}`} />
              <div className="relative flex flex-1 flex-col p-6 sm:p-7">
                <div className="flex items-baseline justify-between gap-3">
                  <h3 className="font-display text-[1.6rem] text-ink">{t(`home.roles.${role.key}.title` as TranslationKey)}</h3>
                  <span className="font-mono text-[11px] text-ink-muted">0{i + 1}</span>
                </div>
                <p className="mt-1 text-[13px] text-ink-muted">{t(`home.roles.${role.key}.who` as TranslationKey)}</p>
                <ul className="mt-6 flex-1 space-y-3 border-t border-line/10 pt-5">
                  {(["p1", "p2", "p3"] as const).map((p) => (
                    <li key={p} className="flex gap-3 text-[14px] leading-snug text-ink-soft">
                      <span className={`mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full ${role.accent}`} />
                      {t(`home.roles.${role.key}.${p}` as TranslationKey)}
                    </li>
                  ))}
                </ul>
                <div className="mt-7 grid gap-2">
                  {role.signUp ? (
                    <>
                      <Link to={`/signup?as=${role.key}`} className="btn-primary group w-full">
                        {t("home.roles.signUp")}<Arrow className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                      </Link>
                      <Link to={`/login?as=${role.key}`} className="btn-ghost w-full">{t("home.roles.signIn")}</Link>
                    </>
                  ) : (
                    <>
                      <Link to="/login?as=admin" className="btn-primary group w-full">
                        {t("home.roles.signIn")}<Arrow className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                      </Link>
                      <p className="flex min-h-[42px] items-center justify-center text-center text-[12px] text-ink-muted">{t("home.roles.adminOnly")}</p>
                    </>
                  )}
                </div>
              </div>
            </Spotlight>
          ))}
        </div>
      </Container>
    </section>
  );
}

function Impact() {
  const { t } = useI18n();
  const items: { node: ReactNode; label: TranslationKey }[] = [
    { node: <CountUp to={42.3} decimals={1} suffix="%" />, label: "home.impact.forecast" },
    { node: <CountUp to={200} suffix="+" />, label: "home.impact.tests" },
    { node: <CountUp to={97.96} decimals={2} suffix="%" />, label: "home.impact.recovered" },
    { node: <CountUp to={2} />, label: "home.impact.languages" },
  ];
  return (
    <section className="border-t border-line/10 bg-paper py-24">
      <Container className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr]">
        <div>
          <div className="reveal"><Kicker>{t("home.impact.kicker")}</Kicker></div>
          <h2 className={`reveal mt-4 text-ink ${H2}`}>{t("home.impact.title")}</h2>
        </div>
        <div className="grid grid-cols-2 gap-x-6 gap-y-10">
          {items.map((item, i) => (
            <div key={item.label} className="reveal border-t-2 border-leaf pt-4" style={{ ["--d" as string]: `${i * 90}ms` }}>
              <p className="font-display text-[2.4rem] leading-none text-ink sm:text-[3rem]">{item.node}</p>
              <p className="mt-3 text-[13.5px] leading-snug text-ink-muted">{t(item.label)}</p>
            </div>
          ))}
        </div>
      </Container>
    </section>
  );
}

function FinalCta() {
  const { t } = useI18n();
  return (
    <section className="bg-paper pb-24">
      <Container>
        <div className="reveal relative overflow-hidden rounded-[1.75rem] bg-shell px-6 py-16 text-center text-shell-text sm:px-12 sm:py-20">
          <DotField />
          <div className="hero-vignette pointer-events-none absolute inset-0" />
          <div className="relative">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-saffron text-shell"><LogoMark size={32} /></span>
            <h2 className="mx-auto mt-6 max-w-2xl font-display text-[2rem] leading-tight sm:text-[2.9rem]">{t("home.cta.title")}</h2>
            <p className="mx-auto mt-4 max-w-xl text-[15px] text-shell-text/70">{t("home.cta.body")}</p>
            <div className="mt-9 flex flex-wrap justify-center gap-3">
              <Magnet>
                <Link to="/signup" className="btn-shine btn bg-saffron px-5 py-3 text-shell">{t("home.cta.primary")}<Arrow /></Link>
              </Magnet>
              <Link to="/login" className="btn border border-shell-text/20 px-5 py-3 text-shell-text hover:bg-shell-text/10">{t("home.cta.secondary")}</Link>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}

function Footer() {
  const { t } = useI18n();
  return (
    <footer className="border-t border-line/10 bg-paper-deep/60 py-10">
      <Container className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <LogoBadge size={34} />
          <div>
            <p className="font-display text-lg text-ink">{t("app.name")}</p>
            <p className="text-[12.5px] text-ink-muted">{t("home.footer.tagline")}</p>
          </div>
        </div>
        <div className="flex flex-col gap-1 text-[12.5px] text-ink-muted sm:items-end">
          <p>{t("home.footer.built")}</p>
          <a href="#top" className="text-leaf hover:underline">{t("home.footer.back")}</a>
        </div>
      </Container>
    </footer>
  );
}

export default function Home() {
  const ref = useReveal<HTMLDivElement>();
  const { t } = useI18n();
  const heroText = useRef<HTMLDivElement>(null);
  // The hero fills the first screen: its text plus the 64px header must fit.
  useFitZoom(ref, [heroText], { extra: 64 + 64 });

  useEffect(() => {
    const previous = document.title;
    document.title = `${t("app.name")} · ${t("home.footer.tagline")}`;
    return () => { document.title = previous; };
  }, [t]);

  return (
    <div ref={ref} className="page-zoom min-h-full bg-paper">
      <Header />
      <main>
        <Hero fitRef={heroText} />
        <Marquee />
        <Stats />
        <Problem />
        <HowItWorks />
        <Cascade />
        <Features />
        <Roles />
        <Impact />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
