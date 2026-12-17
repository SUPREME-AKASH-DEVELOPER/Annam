/**
 * The five rungs of the recovery cascade as an accordion: the open rung
 * widens, the rest tilt away slightly in 3D, and the open rung's story
 * slides in. Built on GSAP, after the React Bits accordion gallery, but
 * for text panels rather than photographs.
 *
 * Hover, focus or tap opens a rung; arrow keys move between them. On a
 * phone the rungs simply stack with everything showing, and with reduced
 * motion turned on the changes happen without animation.
 */
import { gsap } from "gsap";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

export interface CascadeRung {
  key: string;
  label: string;
  description: string;
  color: string;
  wash: string;
}

const EXPAND_RATIO = 0.33;
const DURATION = 0.6;
const EASE = "power3.out";
const TILT = 7;

export default function CascadeAccordion({ rungs, highlight }: {
  rungs: CascadeRung[];
  /** The rung the latest decision landed on: it opens and stays marked. */
  highlight?: string | null;
}) {
  const count = rungs.length;
  const highlightIndex = rungs.findIndex((rung) => rung.key === highlight);
  const [active, setActive] = useState(highlightIndex >= 0 ? highlightIndex : 0);
  const [stacked, setStacked] = useState(false);

  const panels = useRef<(HTMLDivElement | null)[]>([]);
  const bodies = useRef<(HTMLDivElement | null)[]>([]);
  const numerals = useRef<(HTMLSpanElement | null)[]>([]);
  const timeline = useRef<gsap.core.Timeline | null>(null);
  const firstRun = useRef(true);
  const root = useRef<HTMLDivElement | null>(null);
  // The open rung's text is set to the open rung's real width, measured,
  // so it never reflows while the panel animates and never clips.
  const [bodyWidth, setBodyWidth] = useState<number | null>(null);

  useEffect(() => {
    const element = root.current;
    if (!element) return;
    const measure = () => {
      const gaps = (parseFloat(getComputedStyle(element).columnGap) || 10) * (count - 1);
      const sample = panels.current[0];
      const style = sample ? getComputedStyle(sample) : null;
      const inset = style
        ? parseFloat(style.paddingLeft) + parseFloat(style.paddingRight)
          + parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth)
        : 36;
      // Flex shares out only the space left after every panel's padding,
      // so the open panel's text area is that share, padding excluded.
      const open = (element.clientWidth - gaps - inset * count) * EXPAND_RATIO;
      setBodyWidth(Math.max(140, Math.floor(open - 2)));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [count]);

  const reduced =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  // A new decision opens its rung.
  useEffect(() => {
    if (highlightIndex >= 0) setActive(highlightIndex);
  }, [highlightIndex]);

  // Phones stack the rungs instead.
  useEffect(() => {
    const query = window.matchMedia("(max-width: 1279px)");
    const update = () => setStacked(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  const layout = useCallback((animate: boolean) => {
    timeline.current?.kill();
    const duration = animate && !reduced ? DURATION : 0;
    const grow = count > 1 ? (EXPAND_RATIO * (count - 1)) / (1 - EXPAND_RATIO) : 1;
    const tl = gsap.timeline();

    panels.current.forEach((panel, index) => {
      if (!panel) return;
      const body = bodies.current[index];
      const numeral = numerals.current[index];
      const open = stacked || index === active;

      if (stacked) {
        gsap.set(panel, { clearProps: "flexGrow,rotateY,transform" });
      } else {
        const rotate = index === active ? 0 : index < active ? TILT : -TILT;
        tl.to(panel, { flexGrow: open ? grow : 1, rotateY: rotate, duration, ease: EASE }, 0);
      }
      if (body) {
        tl.to(body, open
          ? { autoAlpha: 1, y: 0, duration, ease: EASE, delay: animate && !reduced ? 0.08 : 0 }
          : { autoAlpha: 0, y: 12, duration: duration * 0.5, ease: EASE }, 0);
      }
      if (numeral) {
        tl.to(numeral, { scale: open ? 1 : 0.72, opacity: open ? 0.16 : 0.08, duration, ease: EASE }, 0);
      }
    });
    timeline.current = tl;
  }, [active, count, stacked, reduced]);

  useLayoutEffect(() => {
    layout(!firstRun.current);
    firstRun.current = false;
  }, [layout]);

  useEffect(() => () => {
    timeline.current?.kill();
  }, []);

  const onKey = (index: number, event: React.KeyboardEvent) => {
    if (event.key === "ArrowRight" || event.key === "ArrowDown") {
      event.preventDefault();
      const next = (index + 1) % count;
      setActive(next);
      panels.current[next]?.focus();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
      event.preventDefault();
      const previous = (index - 1 + count) % count;
      setActive(previous);
      panels.current[previous]?.focus();
    }
  };

  return (
    <div
      ref={root}
      className={stacked ? "grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5" : "flex flex-row gap-2.5"}
      style={{ perspective: 1400 }}
      role="list"
    >
      {rungs.map((rung, index) => {
        const open = stacked || index === active;
        const decided = rung.key === highlight;
        return (
          <div
            key={rung.key}
            ref={(element) => { panels.current[index] = element; }}
            role="listitem"
            tabIndex={0}
            aria-current={index === active ? "true" : undefined}
            onMouseEnter={() => setActive(index)}
            onFocus={() => setActive(index)}
            onClick={() => setActive(index)}
            onKeyDown={(event) => onKey(index, event)}
            className={`relative min-w-0 flex-1 basis-0 cursor-pointer overflow-hidden rounded-2xl border p-4 outline-none transition-shadow focus-visible:ring-2 focus-visible:ring-leaf/40 ${
              decided ? "border-leaf shadow-lift" : "border-line/10"
            } ${open ? "shadow-card" : ""}`}
            style={{
              background: `linear-gradient(160deg, ${rung.wash} 0%, transparent 85%)`,
              transformStyle: "preserve-3d",
              willChange: "flex-grow, transform",
            }}
          >
            {/* A big numeral sits behind the text as a watermark. */}
            <span
              ref={(element) => { numerals.current[index] = element; }}
              aria-hidden="true"
              className="pointer-events-none absolute -bottom-6 -right-1 select-none font-display leading-none"
              style={{ color: rung.color, fontSize: 150, transformOrigin: "bottom right" }}
            >
              {index + 1}
            </span>

            <div className="relative flex items-center gap-2">
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: rung.color }} />
              <span className="font-mono text-xs text-ink-muted">{index + 1}</span>
              {decided && (
                <span className="chip ml-auto bg-leaf text-paper-card">✓</span>
              )}
            </div>
            <p className="relative mt-2 truncate font-display text-lg text-ink 2xl:text-xl">{rung.label}</p>
            <span
              className="relative mt-2 block h-[3px] rounded-full transition-all duration-500"
              style={{ background: rung.color, width: open ? 44 : 18 }}
            />
            <div
              ref={(element) => { bodies.current[index] = element; }}
              className="relative mt-3 pb-6 text-sm leading-relaxed text-ink/80"
              style={stacked || !bodyWidth ? undefined : { width: bodyWidth, maxWidth: "none" }}
            >
              {rung.description}
            </div>
          </div>
        );
      })}
    </div>
  );
}
