/** Connect a till or POS system: create, copy and revoke its API keys. */
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { ErrorNote } from "./ui";

type PosKey = {
  id: number;
  name: string;
  prefix: string;
  is_active: boolean;
  created_at?: string | null;
  last_used_at?: string | null;
};

const SAMPLE = `curl -X POST http://localhost:8000/api/v1/pos/sales \\
  -H "X-API-Key: <your key>" -H "Content-Type: application/json" \\
  -d '{"receipt_id":"BILL-1042","lines":[{"sku":"BRD-1","quantity":3,"revenue":180}]}'`;

export default function PosConnect() {
  const { t } = useI18n();
  const [keys, setKeys] = useState<PosKey[]>([]);
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setKeys(await api.posKeys());
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get("name") || "").trim();
    if (!name) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createPosKey(name);
      setFresh(created.api_key);
      setCopied(false);
      form.reset();
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: number) {
    try {
      await api.revokePosKey(id);
      await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }

  async function copy() {
    if (!fresh) return;
    try {
      await navigator.clipboard.writeText(fresh);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-muted">{t("pos.intro")}</p>

      <form onSubmit={create} className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="flex-1">
          <label className="label mb-1 block" htmlFor="pos-key-name">{t("pos.keyName")}</label>
          <input id="pos-key-name" name="name" className="input" maxLength={80}
                 placeholder={t("pos.keyPlaceholder")} required />
        </div>
        <button className="btn-primary" disabled={busy}>{t("pos.create")}</button>
      </form>

      {error && <ErrorNote error={error} />}

      {fresh && (
        <div className="rounded-xl bg-saffron-wash p-4">
          <p className="text-sm font-medium text-ink">{t("pos.showOnce")}</p>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center">
            <code className="flex-1 break-all rounded-lg bg-paper px-3 py-2 font-mono text-[12px] text-ink">
              {fresh}
            </code>
            <button type="button" onClick={copy} className="btn-ghost">
              {copied ? t("pos.copied") : t("pos.copy")}
            </button>
          </div>
        </div>
      )}

      {keys.length > 0 && (
        <ul className="divide-y divide-line/10 rounded-xl border border-line/10">
          {keys.map((key) => (
            <li key={key.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
              <div>
                <p className="text-sm font-medium text-ink">{key.name}</p>
                <p className="font-mono text-[11px] text-ink-muted">
                  annam_pos_{key.prefix}… ·{" "}
                  {key.last_used_at
                    ? t("pos.lastUsed", { when: new Date(key.last_used_at + "Z").toLocaleString() })
                    : t("pos.neverUsed")}
                </p>
              </div>
              {key.is_active ? (
                <button type="button" onClick={() => revoke(key.id)} className="btn-ghost text-tomato">
                  {t("pos.revoke")}
                </button>
              ) : (
                <span className="text-xs text-ink-muted">{t("pos.revoked")}</span>
              )}
            </li>
          ))}
        </ul>
      )}

      <details className="text-xs text-ink-muted">
        <summary className="cursor-pointer text-leaf">{t("pos.howTo")}</summary>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-ink/5 p-3 font-mono text-[11px] text-ink">{SAMPLE}</pre>
        <p className="mt-2">{t("pos.howToNote")}</p>
      </details>
    </div>
  );
}
