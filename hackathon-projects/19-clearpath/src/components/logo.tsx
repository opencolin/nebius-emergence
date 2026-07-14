/* ------------------------------------------------------------------ *
 * ClearPath brand — the "Corridor" mark (design 3a).
 *
 * A field of rounded blocks with a clear route carved through the middle
 * and a green status dot at the exit: the audit that found a clear path.
 * Blocks inherit `currentColor` so the mark drops onto light, dark, or a
 * single-color surface; only the dot carries the accent (default the app's
 * --accent). Pairs with the "ClearPath" wordmark in Space Grotesk.
 * ------------------------------------------------------------------ */

type LogoMarkProps = {
  size?: number;
  /** Dot color. Defaults to the app accent; pass "currentColor" for a true one-color mark. */
  dot?: string;
  className?: string;
  title?: string;
};

/* The 3×4 grid of cleared blocks + the exit dot, on a 64×64 canvas.
   Coordinates are lifted verbatim from the brand sheet so every size and
   surface renders the identical geometry. */
const BLOCKS: [number, number][] = [
  [5, 5], [19, 5], [33, 5],
  [5, 19], [19, 19], [47, 19],
  [5, 33], [33, 33], [47, 33],
  [19, 47], [33, 47], [47, 47],
];

export function LogoMark({
  size = 28,
  dot = "var(--accent)",
  className,
  title,
}: LogoMarkProps) {
  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      className={className}
      role={title ? "img" : "presentation"}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <g fill="currentColor">
        {BLOCKS.map(([x, y]) => (
          <rect key={`${x}-${y}`} x={x} y={y} width="10" height="10" rx="2.5" />
        ))}
      </g>
      <circle cx="52" cy="10" r="5" fill={dot} />
    </svg>
  );
}

type LogoProps = LogoMarkProps & {
  /** Render the "ClearPath" wordmark next to the mark. */
  wordmark?: boolean;
  /** Wordmark font size in px (mark scales independently via `size`). */
  wordmarkSize?: number;
  /** Gap between mark and wordmark, in px. */
  gap?: number;
};

export default function Logo({
  size = 28,
  dot = "var(--accent)",
  wordmark = true,
  wordmarkSize = 20,
  gap = 10,
  className,
  title = "ClearPath",
}: LogoProps) {
  return (
    <span
      className={className}
      style={{ display: "inline-flex", alignItems: "center", gap }}
    >
      <LogoMark size={size} dot={dot} title={wordmark ? undefined : title} />
      {wordmark && (
        <span
          style={{
            fontFamily: "var(--font-space-grotesk), var(--font-geist-sans), system-ui, sans-serif",
            fontWeight: 600,
            fontSize: wordmarkSize,
            letterSpacing: "-0.02em",
            lineHeight: 1,
            color: "currentColor",
          }}
        >
          ClearPath
        </span>
      )}
    </span>
  );
}
