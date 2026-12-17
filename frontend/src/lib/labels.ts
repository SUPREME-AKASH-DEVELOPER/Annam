/**
 * Human readable labels that depend on both the language and the theme.
 *
 * Keeping them in one hook means a tier, a risk band or an expiry phrase
 * reads identically everywhere, in either language, and the colour always
 * comes from the live palette rather than a hard coded hex.
 */
import { useCallback, useMemo } from "react";
import { daysFromToday, shortDate, TIER_STYLE } from "./format";
import { useI18n } from "./i18n";
import type { TranslationKey } from "./locales/en";
import { usePalette } from "./theme";
import type { Palette } from "./theme";

export function useLabels() {
  const { t, locale } = useI18n();
  const palette = usePalette();

  const dayLabel = useCallback(
    (iso: string): string => {
      const diff = daysFromToday(iso);
      if (diff === 0) return t("expiry.today");
      if (diff === 1) return t("expiry.tomorrow");
      if (diff === -1) return t("expiry.yesterday");
      return shortDate(iso, locale);
    },
    [t, locale],
  );

  const expiryPhrase = useCallback(
    (days: number): string => {
      if (days < 0) return t("expiry.daysPast", { days: Math.abs(days) });
      if (days === 0) return t("expiry.today");
      if (days === 1) return t("expiry.oneDayLeft");
      return t("expiry.daysLeft", { days });
    },
    [t],
  );

  const timeRange = useCallback(
    (startIso: string, endIso: string): string => {
      const time = (iso: string) =>
        new Date(iso).toLocaleTimeString(locale, {
          hour: "numeric", minute: "2-digit", hour12: true,
        });
      // A window that ends on another day says which day, or "today 6 PM
      // to 8 PM" would hide that it really runs until the 20th.
      const start = new Date(startIso);
      const end = new Date(endIso);
      if (start.toDateString() !== end.toDateString()) {
        const day = end.toLocaleDateString(locale, { day: "numeric", month: "short" });
        return `${time(startIso)} - ${day}, ${time(endIso)}`;
      }
      return `${time(startIso)} - ${time(endIso)}`;
    },
    [locale],
  );

  const tierLabel = useCallback(
    (tier: string): string => t(`tier.${tier}` as TranslationKey),
    [t],
  );

  const tierColor = useCallback(
    (tier: string): string => {
      const key = TIER_STYLE[tier]?.paletteKey as keyof Palette | undefined;
      return key ? palette[key] : palette.sage;
    },
    [palette],
  );

  const tierWash = useCallback(
    (tier: string): string => TIER_STYLE[tier]?.wash ?? "bg-ink/10 text-ink",
    [],
  );

  const actionLabel = useCallback(
    (action: string | undefined): string =>
      t(`action.${action ?? "monitor"}` as TranslationKey),
    [t],
  );

  const bandLabel = useCallback(
    (band: string): string => t(`band.${band}` as TranslationKey),
    [t],
  );

  const statusLabel = useCallback(
    (status: string): string => {
      const key = `status.${status}` as TranslationKey;
      const translated = t(key);
      return translated === key ? status.replace(/_/g, " ") : translated;
    },
    [t],
  );

  return useMemo(
    () => ({
      dayLabel, expiryPhrase, timeRange, tierLabel, tierColor, tierWash,
      actionLabel, bandLabel, statusLabel, locale,
    }),
    [dayLabel, expiryPhrase, timeRange, tierLabel, tierColor, tierWash,
     actionLabel, bandLabel, statusLabel, locale],
  );
}
