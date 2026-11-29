/**
 * A word with a plain-English explanation on hover or keyboard focus (BUILD_PROMPT §9.3), e.g.
 * "to arrive", "cushion", "promised to customers". Tap on a phone also focuses it.
 * The definitions live in one place (GLOSSARY) so every page says the same thing.
 * Only the word's own hover or keyboard focus opens its bubble (not a hover on the row around it).
 * The bubble ignores the mouse (pointer-events-none): otherwise it can open over a button above the
 * word and swallow the click (found in the Phase 5 click-through: "Set real date" under "on hold").
 * It's placed against the window (position: fixed), kept 16 px inside the screen, and opens below the
 * word when there's no room above, so a box with overflow: hidden can't cut it off (Ishan 2026-11-29:
 * "six-month line" at the right edge of the stuck list was clipped).
 */
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

// eslint-disable-next-line react-refresh/only-export-components
export const GLOSSARY = {
  arrive: "Time to arrive means from placing the order to having it in our building.",
  cushion: "Cushion means extra stock for when ships slip.",
  promised: "Promised to customers means open orders not yet shipped.",
  onHold: "On hold means waiting on paperwork or a temperature check. Not counted until it passes.",
  sixMonth:
    "Inside the six-month line means less than six months left before it expires. Customers won't take it, so it needs discounting or moving now.",
  harbor: "Harbor Cold Storage is overflow storage we pay for by the pallet, every month.",
  late: "A late PO is one whose arrival date has passed with nothing received. It isn't counted until you set a real date.",
} as const;

const GUTTER = 16; // px kept clear of the screen's edges
const WIDTH = 256; // the bubble's width (16rem), narrower on a small screen
const ROOM_ABOVE = 140; // px a bubble of a few lines needs above the word

interface TermProps {
  explain: keyof typeof GLOSSARY;
  children: ReactNode;
}

interface Place {
  left: number;
  top: number;
  width: number;
  above: boolean;
}

export function Term({ explain, children }: TermProps) {
  const id = useId();
  const word = useRef<HTMLSpanElement>(null);
  const [place, setPlace] = useState<Place | null>(null);

  const show = () => {
    const el = word.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const width = Math.min(WIDTH, window.innerWidth - 2 * GUTTER);
    const left = Math.min(Math.max(GUTTER, r.left), window.innerWidth - GUTTER - width);
    const above = r.top >= ROOM_ABOVE;
    setPlace({ left, top: above ? r.top - 4 : r.bottom + 4, width, above });
  };
  const hide = () => setPlace(null);

  // A fixed bubble doesn't move with the page, so it closes when the page scrolls.
  useEffect(() => {
    if (!place) return;
    window.addEventListener("scroll", hide, { capture: true, passive: true });
    return () => window.removeEventListener("scroll", hide, { capture: true });
  }, [place]);

  return (
    <span
      className="inline-block"
      onMouseEnter={show}
      onMouseLeave={hide}
      onFocus={show}
      onBlur={hide}
    >
      <span
        ref={word}
        tabIndex={0}
        aria-describedby={id}
        className="cursor-help underline decoration-fog decoration-dotted underline-offset-4"
      >
        {children}
      </span>
      <span
        id={id}
        role="tooltip"
        hidden={!place}
        style={
          place
            ? {
                position: "fixed",
                left: place.left,
                top: place.top,
                width: place.width,
                transform: place.above ? "translateY(-100%)" : undefined,
              }
            : undefined
        }
        className="pointer-events-none z-50 rounded-md bg-ink px-3 py-2 text-sm font-normal text-hull shadow-md"
      >
        {GLOSSARY[explain]}
      </span>
    </span>
  );
}
