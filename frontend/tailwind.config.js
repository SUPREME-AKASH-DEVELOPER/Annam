/**
 * Annam design tokens.
 *
 * Every colour is a CSS variable holding an "R G B" triple, written with
 * Tailwind's <alpha-value> placeholder. That form works everywhere a colour
 * can appear, including inside @apply, which a function based token does
 * not: `@apply border-line/10` fails to resolve against a function.
 *
 * One block in index.css flips the entire product between light and dark,
 * with no dark: prefix anywhere in the components.
 *
 * `shell` is deliberately separate from `ink`. The sidebar stays dark in
 * both themes while `ink` is body text and inverts. Using one token for
 * both is what makes most hand rolled dark modes fall apart.
 */
const token = (name) => `rgb(var(${name}) / <alpha-value>)`;

export default {
  darkMode: ["class", '[data-theme="dark"]'],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: token("--c-paper"),
          deep: token("--c-paper-deep"),
          card: token("--c-paper-card"),
        },
        ink: {
          DEFAULT: token("--c-ink"),
          soft: token("--c-ink-soft"),
          muted: token("--c-ink-muted"),
        },
        shell: {
          DEFAULT: token("--c-shell"),
          soft: token("--c-shell-soft"),
          text: token("--c-shell-text"),
        },
        leaf: {
          DEFAULT: token("--c-leaf"),
          light: token("--c-leaf-light"),
          wash: token("--c-leaf-wash"),
        },
        tomato: {
          DEFAULT: token("--c-tomato"),
          light: token("--c-tomato-light"),
          wash: token("--c-tomato-wash"),
        },
        saffron: {
          DEFAULT: token("--c-saffron"),
          light: token("--c-saffron-light"),
          wash: token("--c-saffron-wash"),
          deep: token("--c-saffron-deep"),
        },
        sage: { DEFAULT: token("--c-sage"), wash: token("--c-sage-wash") },
        slate: { DEFAULT: token("--c-slate"), wash: token("--c-slate-wash") },
        line: { DEFAULT: token("--c-line") },
      },
      fontFamily: {
        display: ["Fraunces", "Georgia", "serif"],
        sans: ["Inter", "Noto Sans Devanagari", "system-ui", "sans-serif"],
        mono: ["'IBM Plex Mono'", "ui-monospace", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgb(var(--c-shadow) / 0.05), 0 8px 24px -12px rgb(var(--c-shadow) / 0.18)",
        lift: "0 2px 4px rgb(var(--c-shadow) / 0.06), 0 18px 40px -18px rgb(var(--c-shadow) / 0.28)",
      },
      borderRadius: { xl: "0.875rem", "2xl": "1.125rem" },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.35s cubic-bezier(0.22, 1, 0.36, 1) both",
      },
    },
  },
  plugins: [],
};
