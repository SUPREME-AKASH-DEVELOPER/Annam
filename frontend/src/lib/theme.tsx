/**
 * Theme: light, dark, or follow the system.
 *
 * The choice is written to the document element before React paints, so
 * there is no flash of the wrong theme on reload. Charts and map pins read
 * their colours from the same CSS variables through usePalette, which means
 * one definition drives the whole product.
 */
import {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
} from "react";
import type { ReactNode } from "react";

export type ThemeChoice = "light" | "dark" | "system";
export type Resolved = "light" | "dark";

const STORAGE_KEY = "annam.theme";

interface ThemeValue {
  choice: ThemeChoice;
  resolved: Resolved;
  setChoice: (choice: ThemeChoice) => void;
  toggle: () => void;
}

const ThemeContext = createContext<ThemeValue | null>(null);

function systemPrefersDark(): boolean {
  return typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-color-scheme: dark)").matches === true;
}

function readStored(): ThemeChoice {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === "light" || raw === "dark" || raw === "system") return raw;
  } catch {
    /* private browsing: fall through to the system preference */
  }
  return "system";
}

/** Applied from index.html before first paint, and again on every change. */
export function applyTheme(choice: ThemeChoice): Resolved {
  const resolved: Resolved =
    choice === "system" ? (systemPrefersDark() ? "dark" : "light") : choice;
  document.documentElement.setAttribute("data-theme", resolved);
  document.documentElement.style.colorScheme = resolved;
  return resolved;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setChoiceState] = useState<ThemeChoice>(readStored);
  const [resolved, setResolved] = useState<Resolved>(() => applyTheme(readStored()));

  const setChoice = useCallback((next: ThemeChoice) => {
    setChoiceState(next);
    setResolved(applyTheme(next));
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* the theme still applies for this session */
    }
  }, []);

  // Following the system means reacting when the system changes.
  useEffect(() => {
    if (choice !== "system" || !window.matchMedia) return;
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setResolved(applyTheme("system"));
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, [choice]);

  const toggle = useCallback(() => {
    setChoice(resolved === "dark" ? "light" : "dark");
  }, [resolved, setChoice]);

  const value = useMemo(
    () => ({ choice, resolved, setChoice, toggle }),
    [choice, resolved, setChoice, toggle],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeValue {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}

/** One CSS variable, as a colour string a canvas or SVG can use. */
export function cssColor(name: string, fallback = "#000000"): string {
  if (typeof window === "undefined") return fallback;
  const raw = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return raw ? `rgb(${raw})` : fallback;
}

export interface Palette {
  leaf: string; leafLight: string; saffron: string; tomato: string;
  slate: string; sage: string; ink: string; inkMuted: string;
  paper: string; paperCard: string; grid: string; shell: string;
}

/** Chart and map colours, re-read whenever the theme changes. */
export function usePalette(): Palette {
  const { resolved } = useTheme();
  return useMemo(
    () => ({
      leaf: cssColor("--c-leaf", "#2F5D3A"),
      leafLight: cssColor("--c-leaf-light", "#4A7C52"),
      saffron: cssColor("--c-saffron", "#D9A441"),
      tomato: cssColor("--c-tomato", "#C2503A"),
      slate: cssColor("--c-slate", "#5B7C99"),
      sage: cssColor("--c-sage", "#8BA283"),
      ink: cssColor("--c-ink", "#1C2B22"),
      inkMuted: cssColor("--c-ink-muted", "#617067"),
      paper: cssColor("--c-paper", "#F4F0E6"),
      paperCard: cssColor("--c-paper-card", "#FBF9F3"),
      grid: cssColor("--c-ink-muted", "#9AA79D"),
      shell: cssColor("--c-shell", "#1C2B22"),
    }),
    // resolved is the dependency: the variables change with it.
    [resolved],
  );
}
