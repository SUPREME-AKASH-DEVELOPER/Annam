/** Profile, organisation, notification channels, appearance and password. */
import { useEffect, useState } from "react";
import { Card, SectionTitle, Toggle } from "../components/ui";
import { LanguageSwitcher, ThemeSwitcher } from "../components/Switchers";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useI18n } from "../lib/i18n";
import type { NotificationPreferences } from "../lib/types";
import type { TranslationKey } from "../lib/locales/en";
import { Avatar, AVATARS } from "../components/Avatar";

const MANAGER_ROLES = ["owner", "ngo_coordinator", "admin"];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <span className="label mb-1 block">{label}</span>
      {children}
    </div>
  );
}

export default function Settings() {
  const { t } = useI18n();
  const { session, applySession } = useAuth();
  const user = session?.user;
  const org = session?.organization ?? null;
  const canEditOrg = !!org && MANAGER_ROLES.includes(user?.role ?? "");

  const [profile, setProfile] = useState({
    full_name: user?.full_name ?? "",
    phone: user?.phone ?? "",
  });
  const [orgForm, setOrgForm] = useState({
    name: org?.name ?? "",
    address: org?.address ?? "",
    city: org?.city ?? "",
    phone: org?.phone ?? "",
    daily_capacity_meals: String(org?.daily_capacity_meals ?? 0),
    service_radius_km: String(org?.service_radius_km ?? 10),
    latitude: org?.latitude == null ? "" : String(org.latitude),
    longitude: org?.longitude == null ? "" : String(org.longitude),
    has_cold_storage: !!org?.has_cold_storage,
    has_own_transport: !!org?.has_own_transport,
  });
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "" });
  const [channels, setChannels] = useState<NotificationPreferences | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.preferences().then(setChannels).catch(() => setChannels(null));
  }, []);

  function flash(section: string) {
    setDone(section);
    setError(null);
    window.setTimeout(() => setDone((current) => (current === section ? null : current)), 2500);
  }

  async function run(section: string, work: () => Promise<void>) {
    setBusy(section);
    setError(null);
    try {
      await work();
      flash(section);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  const saveProfile = () =>
    run("profile", async () => {
      applySession(
        await api.updateProfile({
          full_name: profile.full_name.trim(),
          phone: profile.phone.trim(),
        }),
      );
    });

  const pickAvatar = (avatar: string) =>
    run("avatar", async () => {
      applySession(await api.updateProfile({ avatar }));
    });

  const initials = (user?.full_name ?? "A")
    .split(" ").slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  const current = user?.avatar ?? "";

  const saveOrg = () =>
    run("org", async () => {
      applySession(
        await api.updateOrganization({
          name: orgForm.name.trim(),
          address: orgForm.address.trim() || null,
          city: orgForm.city.trim() || null,
          phone: orgForm.phone.trim() || null,
          daily_capacity_meals: Number(orgForm.daily_capacity_meals) || 0,
          service_radius_km: Number(orgForm.service_radius_km) || 10,
          latitude: orgForm.latitude === "" ? null : Number(orgForm.latitude),
          longitude: orgForm.longitude === "" ? null : Number(orgForm.longitude),
          has_cold_storage: orgForm.has_cold_storage,
          has_own_transport: orgForm.has_own_transport,
        }),
      );
    });

  const savePassword = () =>
    run("password", async () => {
      applySession(
        await api.changePassword(passwords.current_password, passwords.new_password),
      );
      setPasswords({ current_password: "", new_password: "" });
    });

  const saveChannel = (channel: "email" | "web_push" | "telegram", value: boolean) =>
    run("channels", async () => {
      const fresh = await api.savePreferences({ [channel]: value });
      setChannels(fresh);
    });

  const saveTelegram = (chatId: string) =>
    run("channels", async () => {
      setChannels(await api.savePreferences({ telegram_chat_id: chatId }));
    });

  const saved = (section: string) =>
    done === section ? <span className="ml-3 text-xs text-leaf">{t("settings.saved")}</span> : null;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("settings.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">{t("settings.subtitle")}</p>
      </header>

      {error && (
        <p className="rounded-xl bg-tomato-wash px-3.5 py-2.5 text-sm text-tomato">{error}</p>
      )}

      {/* Profile */}
      <Card>
        <SectionTitle title={t("settings.profile")} />
        <div className="mt-2">
          <div className="flex items-center gap-3">
            <p className="label">{t("settings.avatar")}</p>
            {saved("avatar")}
          </div>
          <p className="mt-1 text-xs text-ink-muted">{t("settings.avatarHint")}</p>
          <div className="mt-3 grid grid-cols-4 gap-3 sm:grid-cols-7" role="radiogroup" aria-label={t("settings.avatar")}>
            {(["", ...AVATARS] as string[]).map((key) => {
              const selected = current === key;
              return (
                <button
                  key={key || "none"}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  disabled={busy === "avatar"}
                  onClick={() => !selected && pickAvatar(key)}
                  className={`flex flex-col items-center gap-2 rounded-2xl border-2 px-2 py-3 transition-all ${
                    selected
                      ? "border-leaf bg-leaf-wash/60"
                      : "border-line/10 hover:-translate-y-0.5 hover:border-leaf/50"
                  }`}
                >
                  <Avatar avatar={key || null} initials={initials} size={56} />
                  <span className={`text-xs ${selected ? "font-semibold text-leaf" : "text-ink-muted"}`}>
                    {key ? t(`avatar.${key}` as TranslationKey) : t("settings.avatarNone")}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <Field label={t("settings.fullName")}>
            <input
              className="input" value={profile.full_name}
              onChange={(event) => setProfile({ ...profile, full_name: event.target.value })}
            />
          </Field>
          <Field label={t("settings.phone")}>
            <input
              className="input" value={profile.phone}
              onChange={(event) => setProfile({ ...profile, phone: event.target.value })}
            />
          </Field>
          <Field label={t("settings.email")}>
            <input className="input" value={user?.email ?? ""} readOnly disabled />
          </Field>
          <Field label={t("settings.role")}>
            <input
              className="input" value={(user?.role ?? "").replace("_", " ")} readOnly disabled
            />
          </Field>
        </div>
        <p className="mt-2 text-xs text-ink-muted">{t("settings.emailFixed")}</p>
        <div className="mt-4 flex items-center">
          <button className="btn-primary" onClick={saveProfile} disabled={busy === "profile"}>
            {busy === "profile" ? t("settings.saving") : t("settings.save")}
          </button>
          {saved("profile")}
        </div>
      </Card>

      {/* Organisation */}
      <Card>
        <SectionTitle title={t("settings.org")} hint={t("settings.matchingNote")} />
        {!org ? (
          <p className="mt-3 text-sm text-ink-muted">{t("settings.noOrg")}</p>
        ) : (
          <>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label={t("settings.orgName")}>
                <input
                  className="input" value={orgForm.name} disabled={!canEditOrg}
                  onChange={(event) => setOrgForm({ ...orgForm, name: event.target.value })}
                />
              </Field>
              <Field label={t("settings.city")}>
                <input
                  className="input" value={orgForm.city} disabled={!canEditOrg}
                  onChange={(event) => setOrgForm({ ...orgForm, city: event.target.value })}
                />
              </Field>
              <Field label={t("settings.phone")}>
                <input
                  className="input" value={orgForm.phone} disabled={!canEditOrg}
                  onChange={(event) => setOrgForm({ ...orgForm, phone: event.target.value })}
                />
              </Field>
              <div className="sm:col-span-2 lg:col-span-3">
                <Field label={t("settings.address")}>
                  <input
                    className="input" value={orgForm.address} disabled={!canEditOrg}
                    onChange={(event) => setOrgForm({ ...orgForm, address: event.target.value })}
                  />
                </Field>
              </div>
              <Field label={t("settings.capacity")}>
                <input
                  className="input" type="number" min="0" value={orgForm.daily_capacity_meals}
                  disabled={!canEditOrg}
                  onChange={(event) =>
                    setOrgForm({ ...orgForm, daily_capacity_meals: event.target.value })
                  }
                />
              </Field>
              <Field label={t("settings.radius")}>
                <input
                  className="input" type="number" min="1" step="0.5"
                  value={orgForm.service_radius_km} disabled={!canEditOrg}
                  onChange={(event) =>
                    setOrgForm({ ...orgForm, service_radius_km: event.target.value })
                  }
                />
              </Field>
              <Field label={t("settings.latitude")}>
                <input
                  className="input" type="number" step="any" value={orgForm.latitude}
                  disabled={!canEditOrg}
                  onChange={(event) => setOrgForm({ ...orgForm, latitude: event.target.value })}
                />
              </Field>
              <Field label={t("settings.longitude")}>
                <input
                  className="input" type="number" step="any" value={orgForm.longitude}
                  disabled={!canEditOrg}
                  onChange={(event) => setOrgForm({ ...orgForm, longitude: event.target.value })}
                />
              </Field>
              <div className="flex items-end">
                <Toggle
                  checked={orgForm.has_cold_storage}
                  onChange={(value) =>
                    canEditOrg && setOrgForm({ ...orgForm, has_cold_storage: value })
                  }
                  label={t("settings.coldStorage")}
                />
              </div>
              <div className="flex items-end">
                <Toggle
                  checked={orgForm.has_own_transport}
                  onChange={(value) =>
                    canEditOrg && setOrgForm({ ...orgForm, has_own_transport: value })
                  }
                  label={t("settings.ownTransport")}
                />
              </div>
            </div>
            {canEditOrg ? (
              <div className="mt-4 flex items-center">
                <button className="btn-primary" onClick={saveOrg} disabled={busy === "org"}>
                  {busy === "org" ? t("settings.saving") : t("settings.save")}
                </button>
                {saved("org")}
              </div>
            ) : (
              <p className="mt-3 text-xs text-ink-muted">{t("settings.managerOnly")}</p>
            )}
          </>
        )}
      </Card>

      {/* Notifications */}
      <Card>
        <SectionTitle title={t("settings.notifications")} hint={t("settings.noSms")} />
        {channels && (
          <div className="mt-4 space-y-3">
            <Toggle
              checked={channels.preferences.email}
              onChange={(value) => saveChannel("email", value)}
              label={t("settings.channelEmail")}
            />
            <Toggle
              checked={channels.preferences.web_push}
              onChange={(value) => saveChannel("web_push", value)}
              label={t("settings.channelPush")}
            />
            <Toggle
              checked={channels.preferences.telegram}
              onChange={(value) => saveChannel("telegram", value)}
              label={t("settings.channelTelegram")}
            />
            <Field label={t("settings.telegramId")}>
              <input
                className="input max-w-xs"
                defaultValue={channels.telegram_chat_id ?? ""}
                onBlur={(event) => saveTelegram(event.target.value.trim())}
              />
            </Field>
            {saved("channels")}
          </div>
        )}
      </Card>

      {/* Appearance */}
      <Card>
        <SectionTitle title={t("settings.appearance")} />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <LanguageSwitcher />
          <ThemeSwitcher />
        </div>
      </Card>

      {/* Password */}
      <Card>
        <SectionTitle title={t("settings.security")} hint={t("settings.passwordRule")} />
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Field label={t("settings.currentPassword")}>
            <input
              className="input" type="password" autoComplete="current-password"
              value={passwords.current_password}
              onChange={(event) =>
                setPasswords({ ...passwords, current_password: event.target.value })
              }
            />
          </Field>
          <Field label={t("settings.newPassword")}>
            <input
              className="input" type="password" autoComplete="new-password"
              value={passwords.new_password}
              onChange={(event) =>
                setPasswords({ ...passwords, new_password: event.target.value })
              }
            />
          </Field>
        </div>
        <div className="mt-4 flex items-center">
          <button
            className="btn-primary" onClick={savePassword}
            disabled={
              busy === "password" ||
              !passwords.current_password ||
              passwords.new_password.length < 8
            }
          >
            {busy === "password" ? t("settings.saving") : t("settings.changePassword")}
          </button>
          {saved("password")}
        </div>
      </Card>
    </div>
  );
}
