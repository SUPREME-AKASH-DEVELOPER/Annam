/**
 * A short two tone buzz for new alerts, made with the Web Audio API so there
 * is no sound file to ship. Browsers only allow audio after the person has
 * clicked or typed on the page, so the context is unlocked on the first
 * interaction and a buzz before that is skipped quietly.
 */
const STORAGE_KEY = "annam.alertSound";

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor = window.AudioContext ?? (window as any).webkitAudioContext;
  if (!Ctor) return null;
  if (!context) context = new Ctor();
  return context;
}

/** Call once at start up: the first click or key press unlocks sound. */
export function unlockAudioOnFirstGesture(): void {
  const unlock = () => {
    audio()?.resume().catch(() => undefined);
    window.removeEventListener("pointerdown", unlock);
    window.removeEventListener("keydown", unlock);
  };
  window.addEventListener("pointerdown", unlock);
  window.addEventListener("keydown", unlock);
}

export function soundEnabled(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== "off";
  } catch {
    return true;
  }
}

export function setSoundEnabled(on: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  } catch {
    /* private browsing: the choice lasts for this visit only */
  }
}

/** Three quick buzzes, loud enough to hear across a kitchen, not harsh. */
export function buzz(): void {
  const ctx = audio();
  if (!ctx || ctx.state !== "running") return;
  const start = ctx.currentTime + 0.02;
  for (let pulse = 0; pulse < 3; pulse += 1) {
    const at = start + pulse * 0.22;
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = "square";
    oscillator.frequency.setValueAtTime(pulse === 2 ? 660 : 880, at);
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(0.12, at + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.16);
    oscillator.connect(gain).connect(ctx.destination);
    oscillator.start(at);
    oscillator.stop(at + 0.18);
  }
}
