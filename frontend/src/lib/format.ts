/** Formatting helpers. Indian numbering, friendly dates, risk colours. */

export const inr = (value: number) =>
  new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.round(value || 0));

export const num = (value: number, digits = 0) =>
  new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: digits, minimumFractionDigits: 0,
  }).format(value || 0);

export const kg = (value: number) => `${num(value, value < 10 ? 1 : 0)} kg`;

export function compact(value: number): string {
  if (Math.abs(value) >= 100000) return `${num(value / 100000, 1)}L`;
  if (Math.abs(value) >= 1000) return `${num(value / 1000, 1)}k`;
  return num(value);
}

/** Large litre counts, written so "lakh" can never be read as "litres". */
export function litres(value: number): string {
  if (value >= 100000) return `${num(value / 100000, 1)} lakh litres`;
  if (value >= 1000) return `${num(value / 1000, 1)} thousand litres`;
  return `${num(value)} litres`;
}

export function timeRange(startIso: string, endIso: string, locale = "en-IN"): string {
  const start = new Date(startIso);
  const end = new Date(endIso);
  const time = (d: Date) =>
    d.toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit", hour12: true });
  return `${time(start)} ${time(end) ? "-" : ""} ${time(end)}`.replace(" - ", " to ");
}

/** Whole days from today, negative when the date has passed. */
export function daysFromToday(iso: string): number {
  const date = new Date(iso);
  const today = new Date();
  return Math.round(
    (new Date(date.toDateString()).getTime() -
      new Date(today.toDateString()).getTime()) / 86400000,
  );
}

export function shortDate(iso: string, locale = "en-IN"): string {
  return new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "short" });
}

export const BAND_STYLE: Record<string, { chip: string; bar: string; dot: string; text: string }> = {
  critical: { chip: "bg-tomato text-paper-card", bar: "bg-tomato", dot: "bg-tomato", text: "text-tomato" },
  high: { chip: "bg-tomato-wash text-tomato", bar: "bg-tomato-light", dot: "bg-tomato-light", text: "text-tomato" },
  medium: { chip: "bg-saffron-wash text-saffron-deep", bar: "bg-saffron", dot: "bg-saffron", text: "text-saffron-deep" },
  low: { chip: "bg-leaf-wash text-leaf", bar: "bg-sage", dot: "bg-sage", text: "text-leaf" },
};

/**
 * Tier styling. Labels live in the dictionaries under `tier.*`, and the
 * colour is taken from the live palette so it follows the theme. Only the
 * wash classes, which are already theme aware, live here.
 */
export const TIER_STYLE: Record<string, { paletteKey: string; wash: string }> = {
  human: { paletteKey: "leaf", wash: "bg-leaf-wash text-leaf" },
  animal: { paletteKey: "saffron", wash: "bg-saffron-wash text-saffron-deep" },
  compost: { paletteKey: "sage", wash: "bg-sage-wash text-leaf" },
  biogas: { paletteKey: "slate", wash: "bg-slate-wash text-slate" },
  landfill: { paletteKey: "tomato", wash: "bg-tomato-wash text-tomato" },
};

export const TIER_ORDER = ["human", "animal", "compost", "biogas", "landfill"];
