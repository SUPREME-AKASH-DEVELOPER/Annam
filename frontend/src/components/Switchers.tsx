/** Theme and language controls, used in the shell and on the sign in screen. */
import { LANGUAGES, useI18n } from "../lib/i18n";
import type { Language } from "../lib/i18n";
import { useTheme } from "../lib/theme";
import type { ThemeChoice } from "../lib/theme";

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" fill="none"
         stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" fill="none"
         stroke="currentColor" strokeWidth="2" strokeLinecap="round"
         strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z" />
    </svg>
  );
}

function SystemIcon() {
  return (
    <svg viewBox="0 0 24 24" width="15" height="15" fill="none"
         stroke="currentColor" strokeWidth="2" strokeLinecap="round"
         strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="4" width="18" height="12" rx="2" />
      <path d="M8 20h8M12 16v4" />
    </svg>
  );
}

const THEME_OPTIONS: { value: ThemeChoice; icon: JSX.Element; labelKey: "common.light" | "common.dark" | "common.system" }[] = [
  { value: "light", icon: <SunIcon />, labelKey: "common.light" },
  { value: "dark", icon: <MoonIcon />, labelKey: "common.dark" },
  { value: "system", icon: <SystemIcon />, labelKey: "common.system" },
];

export function ThemeSwitcher({ tone = "light" }: { tone?: "light" | "shell" }) {
  const { choice, setChoice } = useTheme();
  const { t } = useI18n();

  const base = tone === "shell"
    ? "border-shell-text/15 bg-shell-text/5"
    : "border-line/15 bg-paper-card";
  const idle = tone === "shell" ? "text-shell-text/55" : "text-ink-muted";
  const on = tone === "shell"
    ? "bg-shell-text/15 text-shell-text"
    : "bg-ink/10 text-ink";

  return (
    <div
      role="radiogroup"
      aria-label={t("common.theme")}
      className={`inline-flex items-center gap-0.5 rounded-lg border p-0.5 ${base}`}
    >
      {THEME_OPTIONS.map((option) => (
        <button
          key={option.value}
          role="radio"
          data-theme-option={option.value}
          aria-checked={choice === option.value}
          aria-label={t(option.labelKey)}
          title={t(option.labelKey)}
          onClick={() => setChoice(option.value)}
          className={`flex h-6 w-7 items-center justify-center rounded-md transition-colors ${
            choice === option.value ? on : `${idle} hover:text-ink`
          }`}
        >
          {option.icon}
        </button>
      ))}
    </div>
  );
}

export function LanguageSwitcher({ tone = "light" }: { tone?: "light" | "shell" }) {
  const { language, setLanguage, t } = useI18n();

  const base = tone === "shell"
    ? "border-shell-text/15 bg-shell-text/5"
    : "border-line/15 bg-paper-card";
  const idle = tone === "shell" ? "text-shell-text/55" : "text-ink-muted";
  const on = tone === "shell"
    ? "bg-shell-text/15 text-shell-text"
    : "bg-ink/10 text-ink";

  return (
    <div
      role="radiogroup"
      aria-label={t("common.language")}
      className={`inline-flex items-center gap-0.5 rounded-lg border p-0.5 ${base}`}
    >
      {LANGUAGES.map((option) => (
        <button
          key={option.code}
          role="radio"
          data-language-option={option.code}
          aria-checked={language === option.code}
          aria-label={option.label}
          onClick={() => setLanguage(option.code as Language)}
          className={`rounded-md px-2 py-0.5 text-[11px] font-semibold transition-colors ${
            language === option.code ? on : `${idle} hover:text-ink`
          }`}
        >
          {option.native}
        </button>
      ))}
    </div>
  );
}
