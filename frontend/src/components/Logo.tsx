/**
 * The Annam mark.
 *
 * "Annam" is food, so the mark is a bowl with a sprout rising out of it:
 * the bowl is what the food goes into, the sprout is what it becomes when
 * it is not thrown away. Two shapes, no gradients, no text inside the
 * glyph, so it stays readable at 16px in a browser tab and at 200px on a
 * slide.
 */

export function LogoMark({ size = 32, className = "" }: {
  size?: number; className?: string;
}) {
  return (
    <svg
      width={size} height={size} viewBox="0 0 32 32" fill="none"
      className={className} aria-hidden="true"
    >
      {/* The bowl. A half round that reads as a katori. */}
      <path
        d="M4.5 17h23a11.5 11.5 0 0 1-23 0Z"
        fill="currentColor"
      />
      {/* The rim, lifted slightly so the bowl reads as an object. */}
      <rect x="3" y="14.6" width="26" height="2.6" rx="1.3" fill="currentColor" />
      {/* The stem. */}
      <path
        d="M16 14V7.5"
        stroke="currentColor" strokeWidth="2.1" strokeLinecap="round"
      />
      {/* Two leaves, one larger, so the sprout has direction. */}
      <path
        d="M16.4 11.2c0-3.3 2.6-5.9 5.9-5.9 0 3.3-2.6 5.9-5.9 5.9Z"
        fill="currentColor" opacity="0.92"
      />
      <path
        d="M15.4 13.4c0-2.5-2-4.5-4.5-4.5 0 2.5 2 4.5 4.5 4.5Z"
        fill="currentColor" opacity="0.6"
      />
    </svg>
  );
}

/** The mark inside its badge, as it appears in the sidebar and on sign in. */
export function LogoBadge({ size = 44 }: { size?: number }) {
  return (
    <span
      className="flex shrink-0 items-center justify-center rounded-xl bg-saffron text-shell"
      style={{ width: size, height: size }}
    >
      <LogoMark size={Math.round(size * 0.62)} />
    </span>
  );
}

export function Wordmark({ name, tagline, size = "md" }: {
  name: string; tagline: string; size?: "md" | "lg";
}) {
  const big = size === "lg";
  return (
    <div className="flex items-center gap-3">
      <LogoBadge size={big ? 48 : 42} />
      <div className="leading-tight">
        <p className={`font-display ${big ? "text-[1.6rem]" : "text-xl"} tracking-tight`}>
          {name}
        </p>
        <p className="whitespace-nowrap font-mono text-[9px] uppercase tracking-[0.16em] opacity-55">
          {tagline}
        </p>
      </div>
    </div>
  );
}
