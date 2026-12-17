/**
 * Hindi and English, without a translation library.
 *
 * The dictionaries are plain typed objects, so a missing or invented key is
 * a TypeScript error rather than a string that silently falls back to
 * English in front of an audience. Interpolation is {named} placeholders,
 * and keys ending in _one and _other are selected by a count.
 *
 * Numbers and dates are formatted with the matching Intl locale, so Hindi
 * gets Devanagari month names and both get Indian digit grouping.
 */
import {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
} from "react";
import type { ReactNode } from "react";
import { en } from "./locales/en";
import type { TranslationKey } from "./locales/en";
import { hi } from "./locales/hi";

export type Language = "en" | "hi";

const STORAGE_KEY = "annam.language";

export const LANGUAGES: { code: Language; label: string; native: string }[] = [
  { code: "en", label: "English", native: "English" },
  { code: "hi", label: "Hindi", native: "हिन्दी" },
];

const DICTIONARIES: Record<Language, Record<string, string>> = { en, hi };
const LOCALES: Record<Language, string> = { en: "en-IN", hi: "hi-IN" };

export type Values = Record<string, string | number>;

interface I18nValue {
  language: Language;
  locale: string;
  setLanguage: (language: Language) => void;
  t: (key: TranslationKey, values?: Values) => string;
  tp: (key: string, count: number, values?: Values) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

function interpolate(template: string, values?: Values): string {
  if (!values) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in values ? String(values[name]) : match,
  );
}

function readStored(): Language {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === "en" || raw === "hi") return raw;
  } catch {
    /* fall through to the browser preference */
  }
  if (typeof navigator !== "undefined" && navigator.language?.startsWith("hi")) {
    return "hi";
  }
  return "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(readStored);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const setLanguage = useCallback((next: Language) => {
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* the choice still applies for this session */
    }
    setLanguageState(next);
    // The API generates its explanations server side, so the screens have to
    // ask again in the new language. Listeners re-run their own loaders.
    window.dispatchEvent(new CustomEvent("annam:language", { detail: next }));
  }, []);

  const value = useMemo<I18nValue>(() => {
    const dictionary = DICTIONARIES[language];

    const t = (key: TranslationKey, values?: Values): string =>
      interpolate(dictionary[key] ?? en[key] ?? String(key), values);

    const tp = (key: string, count: number, values?: Values): string => {
      const suffix = count === 1 ? "_one" : "_other";
      const plural = dictionary[key + suffix] ?? (en as Record<string, string>)[key + suffix];
      const base = plural ?? dictionary[key] ?? (en as Record<string, string>)[key] ?? key;
      return interpolate(base, { count, ...values });
    };

    return { language, locale: LOCALES[language], setLanguage, t, tp };
  }, [language, setLanguage]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

/** Re-run a loader whenever the language changes. */
export function useLanguageEffect(onChange: () => void) {
  useEffect(() => {
    const handler = () => onChange();
    window.addEventListener("annam:language", handler);
    return () => window.removeEventListener("annam:language", handler);
  }, [onChange]);
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n must be used inside I18nProvider");
  return value;
}

/** Translate a key that is only known at runtime, such as a tier from the API. */
export function useDynamic() {
  const { language } = useI18n();
  return useCallback(
    (prefix: string, key: string | null | undefined, fallback?: string): string => {
      if (!key) return fallback ?? "";
      const full = `${prefix}.${key}`;
      const dictionary = DICTIONARIES[language] as Record<string, string>;
      return dictionary[full] ?? (en as Record<string, string>)[full] ?? fallback ?? key;
    },
    [language],
  );
}
