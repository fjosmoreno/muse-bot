import { useId } from "react";
import { DEFAULT_POIND, type Poind } from "./poinds";

/** Illustration palettes for the companion character (light → shade). */
export const MOCHI_VARIANTS = {
  cream: ["#fff7ec", "#e6cdb0"],
  peach: ["#ffe6d8", "#f2a184"],
  mint: ["#e4f8ee", "#93d3b5"],
  sky: ["#e5f0ff", "#93b8ef"],
  lilac: ["#f1e8ff", "#b79de9"],
  cocoa: ["#f2e2d5", "#b28465"],
} as const;

export type MochiVariant = keyof typeof MOCHI_VARIANTS;

export function Mascot({ variant, size, busy = false }: { variant: MochiVariant; size: number; busy?: boolean }) {
  const id = useId();
  const [light, shade] = MOCHI_VARIANTS[variant];
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden="true"
      className={busy ? "c-mascot-busy" : undefined}
    >
      <defs>
        <radialGradient id={`${id}-body`} cx="38%" cy="30%" r="75%">
          <stop offset="0%" stopColor={light} />
          <stop offset="100%" stopColor={shade} />
        </radialGradient>
      </defs>
      <ellipse cx="32" cy="58" rx="16" ry="2.5" fill="#000" opacity="0.08" />
      <path
        d="M32 7c13 0 23 9.5 23 24.5C55 47 45 57 32 57S9 47 9 31.5C9 16.5 19 7 32 7Z"
        fill={`url(#${id}-body)`}
      />
      <ellipse cx="24" cy="18" rx="6" ry="3.5" fill="#fff" opacity="0.55" transform="rotate(-20 24 18)" />
      <ellipse className="c-mascot-eye" cx="25.5" cy="33" rx="2.4" ry="3.2" fill="#3a2d27" />
      <ellipse className="c-mascot-eye" cx="38.5" cy="33" rx="2.4" ry="3.2" fill="#3a2d27" />
      <ellipse cx="20" cy="40" rx="4" ry="2.3" fill="#ff8a8a" opacity="0.35" />
      <ellipse cx="44" cy="40" rx="4" ry="2.3" fill="#ff8a8a" opacity="0.35" />
      <path d="M29.5 39.5q2.5 2 5 0" stroke="#3a2d27" strokeWidth="1.4" strokeLinecap="round" fill="none" />
    </svg>
  );
}

/** The new JHOW mascot as a still image. */
export function MascotImage({
  poind = DEFAULT_POIND,
  size,
  className = "",
  label,
}: {
  poind?: Poind;
  size?: number;
  className?: string;
  label?: string;
}) {
  const p = poind ?? DEFAULT_POIND;
  return (
    <img
      src={p.image}
      alt={label ?? p.name}
      width={size}
      height={size}
      style={size ? { width: size, height: size } : undefined}
      draggable={false}
      className={`block object-contain ${className}`}
    />
  );
}

/** The new JHOW mascot in motion, with its poster as fallback. */
export function MascotVideo({
  poind = DEFAULT_POIND,
  size,
  className = "",
  label,
}: {
  poind?: Poind;
  size?: number;
  className?: string;
  label?: string;
}) {
  const p = poind ?? DEFAULT_POIND;
  if (!p.video) return <MascotImage poind={p} size={size} className={className} label={label} />;
  return (
    <video
      autoPlay
      loop
      muted
      playsInline
      preload="metadata"
      poster={p.poster}
      aria-label={label ?? p.name}
      className={`block object-cover ${className}`}
      width={size}
      height={size}
      style={size ? { width: size, height: size } : undefined}
    >
      <source src={p.video} type="video/mp4" />
      <img src={p.image} alt={label ?? p.name} className="h-full w-full object-contain" />
    </video>
  );
}

/** Static image by default; pass `animated` to play the principal mascot video. */
export function JhowMascot({
  poind = DEFAULT_POIND,
  animated = false,
  ...props
}: {
  poind?: Poind;
  animated?: boolean;
  size?: number;
  className?: string;
  label?: string;
}) {
  return animated ? <MascotVideo poind={poind} {...props} /> : <MascotImage poind={poind} {...props} />;
}
