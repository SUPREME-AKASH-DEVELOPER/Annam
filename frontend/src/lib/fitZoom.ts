import { useLayoutEffect } from "react";
import type { RefObject } from "react";

/**
 * Draws a public page larger on big screens, the way it looks at 125%
 * browser zoom, but never so large that the first screen needs a scroll.
 *
 * The zoom is written to `--page-zoom` on the root element. It is the
 * smallest of: `max`, what the width allows (`designWidth` stays the
 * width the layout was built for), and what the height allows for the
 * measured content in `fit` plus `extra` pixels of chrome and breathing
 * room, but never below `min`. Below `minWidth` the page is left at its
 * normal size.
 */
export function useFitZoom(
  root: RefObject<HTMLElement>,
  fit: RefObject<HTMLElement>[],
  { max = 1.25, min = 1, minWidth = 1280, designWidth = 1152, extra = 0 } = {},
) {
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;

    const current = () => parseFloat(element.style.getPropertyValue("--page-zoom")) || 1;

    const apply = () => {
      if (window.innerWidth < minWidth) {
        element.style.setProperty("--page-zoom", "1");
        return;
      }
      const zoom = current();
      // Rects come back in screen pixels, so divide the zoom out again.
      const natural = Math.max(
        0,
        ...fit.map((ref) => (ref.current ? ref.current.getBoundingClientRect().height / zoom : 0)),
      );
      const byHeight = natural > 0 ? window.innerHeight / (natural + extra) : max;
      const next = Math.max(min, Math.min(max, window.innerWidth / designWidth, byHeight));
      element.style.setProperty("--page-zoom", next.toFixed(3));
    };

    // Twice: text rewraps at the new size, which can change the height.
    const settle = () => { apply(); apply(); };
    settle();
    document.fonts?.ready.then(settle);
    const observer = new ResizeObserver(settle);
    fit.forEach((ref) => ref.current && observer.observe(ref.current));
    window.addEventListener("resize", settle);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", settle);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
