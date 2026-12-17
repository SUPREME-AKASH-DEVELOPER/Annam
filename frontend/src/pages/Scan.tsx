/**
 * Barcode scanning in the phone browser.
 *
 * html5-qrcode is open source and runs on the device, so there is no
 * scanning SDK licence and nothing to install on a staff phone. The camera
 * is optional: the same screen takes a typed code, which matters in a cold
 * room where the camera is slow or the light is poor.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Card, ErrorNote, SectionTitle } from "../components/ui";
import { api } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { num } from "../lib/format";

const READER_ID = "annam-scanner";

interface Found {
  barcode: string;
  found: boolean;
  name?: string | null;
  brand?: string | null;
  category: string;
  unit: string;
  unit_weight_kg: number;
  suggested_best_before?: string;
  source: string;
  valid_checksum: boolean;
}

export default function Scan() {
  const { t } = useI18n();
  const [camera, setCamera] = useState(false);
  const [code, setCode] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [quantity, setQuantity] = useState("20");
  const [bestBefore, setBestBefore] = useState("");
  const scannerRef = useRef<any>(null);

  const lookup = useCallback(async (value: string) => {
    const digits = value.replace(/\D/g, "");
    if (!digits) return;
    setError(null);
    try {
      const result = (await api.scan(digits)) as unknown as Found;
      setFound(result);
      setBestBefore(
        result.suggested_best_before ??
          new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10),
      );
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }, []);

  // The camera is started only when asked for, and always stopped on exit.
  useEffect(() => {
    if (!camera) return;
    let active = true;

    (async () => {
      try {
        const { Html5Qrcode } = await import("html5-qrcode");
        if (!active) return;
        const scanner = new Html5Qrcode(READER_ID);
        scannerRef.current = scanner;
        await scanner.start(
          { facingMode: "environment" },
          { fps: 10, qrbox: { width: 260, height: 160 } },
          (text: string) => {
            setCode(text);
            lookup(text);
            scanner.pause(true);
          },
          () => undefined,
        );
      } catch {
        if (active) {
          setError(t("scan.cameraFailed"));
          setCamera(false);
        }
      }
    })();

    return () => {
      active = false;
      const scanner = scannerRef.current;
      if (scanner) {
        scannerRef.current = null;
        const release = () => { try { scanner.clear?.(); } catch { return; } };
        try {
          if (scanner.isScanning) scanner.stop().catch(() => undefined).finally(release);
          else release();
        } catch {
          release();
        }
      }
    };
  }, [camera, lookup]);

  async function addToInventory() {
    if (!found) return;
    setError(null);
    try {
      await api.addBatch({
        product: {
          name: found.name ?? `Item ${found.barcode}`,
          category: found.category,
          barcode: found.barcode,
          unit: found.unit,
          unit_weight_kg: found.unit_weight_kg,
        },
        quantity: Number(quantity) || 1,
        best_before: bestBefore,
      });
      setSaved(t("scan.added", { name: found.name ?? found.barcode }));
      setFound(null);
      setCode("");
      scannerRef.current?.resume?.();
      window.setTimeout(() => setSaved(null), 4000);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : t("error.generic"));
    }
  }

  return (
    <div className="flex flex-col gap-5 lg:min-h-[calc(100vh-11rem)]">
      <header>
        <h1 className="font-display text-[1.75rem] text-ink">{t("scan.title")}</h1>
        <p className="mt-0.5 text-sm text-ink-muted">
          {t("scan.subtitle")}
        </p>
      </header>

      {saved && <p className="rounded-xl bg-leaf-wash px-4 py-2.5 text-sm text-leaf">{saved}</p>}
      {error && <ErrorNote error={error} />}

      <div className="grid flex-1 gap-5 md:grid-cols-2">
      <Card className="flex flex-col">
        {camera ? (
          <div className="flex-1">
            <div id={READER_ID} className="overflow-hidden rounded-xl bg-ink" />
            <button className="btn-ghost mt-3 w-full text-xs" onClick={() => setCamera(false)}>
              {t("scan.stopCamera")}
            </button>
          </div>
        ) : (
          <button
            className="flex w-full flex-1 flex-col items-center justify-center rounded-xl border-2 border-dashed border-line/20 py-16 transition-colors hover:border-leaf hover:bg-leaf-wash/40"
            onClick={() => setCamera(true)}
          >
            <span className="font-display text-xl text-ink">{t("scan.openCamera")}</span>
            <span className="mt-1 text-sm text-ink-muted">
              {t("scan.openSource")}
            </span>
          </button>
        )}

        <div className="mt-4">
          <label className="label mb-1 block">{t("scan.orType")}</label>
          <div className="flex gap-2">
            <input
              id="scan-barcode" className="input font-mono" value={code}
              inputMode="numeric" aria-label={t("scan.orType")}
              placeholder="8901262010016"
              onChange={(event) => setCode(event.target.value)}
              onKeyDown={(event) => event.key === "Enter" && lookup(code)}
            />
            <button className="btn-primary shrink-0 whitespace-nowrap px-5 text-sm" onClick={() => lookup(code)}>
              {t("scan.lookUp")}
            </button>
          </div>
          <button
            className="mt-2 text-xs text-leaf underline underline-offset-2"
            onClick={() => {
              setCode("8901262010016");
              lookup("8901262010016");
            }}
          >
            {t("scan.trySample")}
          </button>
        </div>
      </Card>

      {!found && (
        <Card className="flex flex-col">
          <SectionTitle title={t("scan.howTitle")} hint={t("scan.howHint")} />
          <ol className="flex flex-1 flex-col justify-evenly gap-6">
            {(["scan.step1", "scan.step2", "scan.step3"] as const).map((key, index) => (
              <li key={key} className="flex gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-leaf-wash font-mono text-sm text-leaf">
                  {index + 1}
                </span>
                <p className="pt-1 text-[15px] leading-relaxed text-ink/80">{t(key)}</p>
              </li>
            ))}
          </ol>
        </Card>
      )}

      {found && (
        <Card className="flex flex-col">
          <SectionTitle
            title={found.found ? t("scan.found") : t("scan.notFound")}
            hint={
              found.found
                ? t("scan.source", { source: found.source.replace(/_/g, " ") })
                : t("scan.teachIt")
            }
          />

          {found.found ? (
            <>
              <p className="font-display text-xl text-ink">{found.name}</p>
              <p className="text-xs text-ink-muted">
                {found.brand && `${found.brand} | `}
                {found.category.replace(/_/g, " ")} |{" "}
                {t("scan.perUnit", { kg: num(found.unit_weight_kg, 2) })}
              </p>
            </>
          ) : (
            <p className="text-sm text-ink-muted">
              Barcode <span className="font-mono">{found.barcode}</span>
              {!found.valid_checksum && ` (${t("scan.badChecksum")})`}
            </p>
          )}

          <div className="mt-4 grid grid-cols-2 gap-3">
            <div>
              <label className="label mb-1 block" htmlFor="scan-common-quantity-1">{t("common.quantity")}</label>
              <input id="scan-common-quantity-1"
                className="input" type="number" min="1" value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
              />
            </div>
            <div>
              <label className="label mb-1 block" htmlFor="scan-common-bestbefore-2">{t("common.bestBefore")}</label>
              <input id="scan-common-bestbefore-2"
                className="input" type="date" value={bestBefore}
                onChange={(event) => setBestBefore(event.target.value)}
              />
            </div>
          </div>

          <button
            className="btn-primary mt-4 w-full"
            disabled={!found.found || !bestBefore}
            onClick={addToInventory}
          >
            {t("inventory.add")}
          </button>
          <button
            className="btn-ghost mt-2 w-full text-xs"
            onClick={() => {
              setFound(null);
              setCode("");
              scannerRef.current?.resume?.();
            }}
          >
            {t("scan.scanNext")}
          </button>
        </Card>
      )}
      </div>
    </div>
  );
}
