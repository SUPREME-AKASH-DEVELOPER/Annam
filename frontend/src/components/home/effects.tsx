import { useEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { useI18n } from "../../lib/i18n";

export const reducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function useInView<T extends Element>(options: IntersectionObserverInit = { threshold: 0.2 }) {
  const ref = useRef<T | null>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof IntersectionObserver === "undefined") return setInView(true);
    const io = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), options);
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return [ref, inView] as const;
}

export function useReveal<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  useEffect(() => {
    const root = ref.current;
    if (!root) return;
    const targets = Array.from(root.querySelectorAll<HTMLElement>(".reveal"));
    if (typeof IntersectionObserver === "undefined") {
      targets.forEach((el) => el.classList.add("is-in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      }),
      { threshold: 0.12, rootMargin: "0px 0px -60px 0px" },
    );
    targets.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);
  return ref;
}

export function Container({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-[1180px] px-6 sm:px-10 ${className}`}>{children}</div>;
}

export function DotField({ className = "", color = "--c-shell-text", accent = "--c-saffron" }: {
  className?: string; color?: string; accent?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const css = getComputedStyle(document.documentElement);
    const rgb = (name: string) => css.getPropertyValue(name).trim().split(/\s+/).join(",");
    const base = rgb(color);
    const hot = rgb(accent);
    const gap = 26;
    let w = 0, h = 0, dpr = 1, raf = 0, visible = true;
    const pointer = { x: -9999, y: -9999, tx: -9999, ty: -9999 };

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = rect.width; h = rect.height;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      pointer.x += (pointer.tx - pointer.x) * 0.12;
      pointer.y += (pointer.ty - pointer.y) * 0.12;
      const time = t * 0.0006;
      for (let x = gap / 2; x < w; x += gap) {
        for (let y = gap / 2; y < h; y += gap) {
          const wave = (Math.sin(x * 0.012 + time) + Math.cos(y * 0.014 - time * 1.3)) * 0.25 + 0.5;
          const dx = x - pointer.x, dy = y - pointer.y;
          const d = Math.sqrt(dx * dx + dy * dy);
          const near = Math.max(0, 1 - d / 150);
          const push = near * 9;
          const px = x + (d ? (dx / d) * push : 0);
          const py = y + (d ? (dy / d) * push : 0);
          const r = 0.9 + wave * 0.6 + near * 1.6;
          ctx.fillStyle = near > 0.02
            ? `rgba(${hot},${0.25 + near * 0.75})`
            : `rgba(${base},${0.06 + wave * 0.1})`;
          ctx.beginPath();
          ctx.arc(px, py, r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (visible && !reducedMotion()) raf = requestAnimationFrame(draw);
    };

    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointer.tx = e.clientX - rect.left; pointer.ty = e.clientY - rect.top;
    };
    const onLeave = () => { pointer.tx = -9999; pointer.ty = -9999; };

    resize();
    draw(0);
    const ro = new ResizeObserver(() => { resize(); if (reducedMotion()) draw(0); });
    ro.observe(canvas);
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      cancelAnimationFrame(raf);
      if (visible && !reducedMotion()) raf = requestAnimationFrame(draw);
    });
    io.observe(canvas);
    const host = canvas.parentElement ?? canvas;
    host.addEventListener("pointermove", onMove);
    host.addEventListener("pointerleave", onLeave);
    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
      host.removeEventListener("pointermove", onMove);
      host.removeEventListener("pointerleave", onLeave);
    };
  }, [color, accent]);
  return <canvas ref={canvasRef} aria-hidden="true" className={`pointer-events-none absolute inset-0 h-full w-full ${className}`} />;
}

export function BlurText({ text, delay = 0, step = 70, className = "" }: {
  text: string; delay?: number; step?: number; className?: string;
}) {
  return (
    <span className={className}>
      <span className="sr-only">{text}</span>
      {text.split(" ").map((word, i) => (
        <span key={`${word}-${i}`} aria-hidden="true">
          <span className="blur-word" style={{ animationDelay: `${delay + i * step}ms` }}>{word}</span>
          {i < text.split(" ").length - 1 ? " " : ""}
        </span>
      ))}
    </span>
  );
}

export function RotatingWord({ words, interval = 2200, className = "" }: {
  words: string[]; interval?: number; className?: string;
}) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (reducedMotion() || words.length < 2) return;
    const id = window.setInterval(() => setIndex((i) => (i + 1) % words.length), interval);
    return () => window.clearInterval(id);
  }, [words.length, interval]);
  useEffect(() => setIndex(0), [words.join("|")]);
  return <span key={index} className={`rotate-in inline-block whitespace-nowrap ${className}`}>{words[index]}</span>;
}

export function ScrollMarquee({ items, reverse = false, outline = false, className = "" }: {
  items: string[]; reverse?: boolean; outline?: boolean; className?: string;
}) {
  const track = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const el = track.current;
    if (!el || reducedMotion()) return;
    let x = 0, last = window.scrollY, boost = 0, raf = 0, prev = performance.now();
    const loop = (now: number) => {
      const dt = Math.min(64, now - prev); prev = now;
      const y = window.scrollY;
      boost += (Math.min(40, Math.abs(y - last)) - boost) * 0.08;
      last = y;
      const half = el.scrollWidth / 2;
      x -= (0.035 + boost * 0.02) * dt * (reverse ? -1 : 1);
      if (x <= -half) x += half;
      if (x > 0) x -= half;
      el.style.transform = `translate3d(${x}px,0,0)`;
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [reverse, items.join("|")]);
  const row = [...items, ...items];
  return (
    <div className={`overflow-hidden py-[0.12em] ${className}`} aria-hidden="true">
      <div ref={track} className="flex w-max will-change-transform">
        {row.map((item, i) => (
          <span key={i} className="flex items-center whitespace-nowrap">
            <span className={outline && i % 2 ? "marquee-outline" : ""}>{item}</span>
            <span className="mx-6 inline-block h-2 w-2 rounded-full bg-saffron sm:mx-9" />
          </span>
        ))}
      </div>
    </div>
  );
}

export function ScrollRevealText({ text, className = "" }: { text: string; className?: string }) {
  const ref = useRef<HTMLParagraphElement | null>(null);
  const [progress, setProgress] = useState(reducedMotion() ? 1 : 0);
  useEffect(() => {
    if (reducedMotion()) return;
    let raf = 0;
    const update = () => {
      raf = 0;
      const el = ref.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const vh = window.innerHeight;
      setProgress(Math.min(1, Math.max(0, (vh * 0.85 - r.top) / (r.height + vh * 0.35))));
    };
    const onScroll = () => { if (!raf) raf = requestAnimationFrame(update); };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, []);
  const words = text.split(" ");
  return (
    <p ref={ref} className={className}>
      <span className="sr-only">{text}</span>
      {words.map((word, i) => {
        const o = Math.min(1, Math.max(0.58, 0.58 + (progress * words.length * 1.15 - i) * 0.42));
        return (
          <span key={i} aria-hidden="true" style={{ opacity: o, transition: "opacity .25s linear" }}>
            {word}{" "}
          </span>
        );
      })}
    </p>
  );
}

export function Spotlight({ children, className = "", style }: {
  children: ReactNode; className?: string; style?: CSSProperties;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  return (
    <div
      ref={ref}
      className={`spotlight ${className}`}
      style={style}
      onPointerMove={(e) => {
        const el = ref.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty("--mx", `${e.clientX - r.left}px`);
        el.style.setProperty("--my", `${e.clientY - r.top}px`);
      }}
    >
      {children}
    </div>
  );
}

export function Magnet({ children, strength = 0.28 }: { children: ReactNode; strength?: number }) {
  const ref = useRef<HTMLSpanElement | null>(null);
  return (
    <span
      ref={ref}
      className="inline-flex transition-transform duration-300 ease-out"
      onPointerMove={(e) => {
        if (reducedMotion() || e.pointerType !== "mouse") return;
        const el = ref.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.transform = `translate(${(e.clientX - r.left - r.width / 2) * strength}px,${(e.clientY - r.top - r.height / 2) * strength}px)`;
      }}
      onPointerLeave={() => { if (ref.current) ref.current.style.transform = ""; }}
    >
      {children}
    </span>
  );
}

export function CountUp({ to, decimals = 0, suffix = "", duration = 1600 }: {
  to: number; decimals?: number; suffix?: string; duration?: number;
}) {
  const { locale } = useI18n();
  const [ref, inView] = useInView<HTMLSpanElement>({ threshold: 0.4 });
  const [value, setValue] = useState(reducedMotion() ? to : 0);
  const done = useRef(false);
  useEffect(() => {
    if (!inView || done.current) return;
    done.current = true;
    if (reducedMotion()) return setValue(to);
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      setValue(to * (1 - Math.pow(1 - p, 3)));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, to, duration]);
  return (
    <span ref={ref} className="tabular-nums">
      {value.toLocaleString(locale, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}
      {suffix}
    </span>
  );
}

export function useActiveStep(count: number) {
  const refs = useRef<(HTMLElement | null)[]>([]);
  const [active, setActive] = useState(0);
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => {
        if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.step));
      }),
      { rootMargin: "-45% 0px -45% 0px" },
    );
    refs.current.slice(0, count).forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, [count]);
  return { refs, active };
}
