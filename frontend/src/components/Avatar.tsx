/** Six friendly cartoon characters a person can wear instead of initials. */
import type { ReactNode } from "react";

export const AVATARS = ["chef", "baker", "farmer", "volunteer", "grocer", "driver"] as const;
export type AvatarKey = (typeof AVATARS)[number];

const INK = "#1f2a22";

/** A face on a coloured disc. Everything else is drawn per character. */
function Face({ bg, skin, children, behind }: {
  bg: string; skin: string; children?: ReactNode; behind?: ReactNode;
}) {
  return (
    <>
      <circle cx="32" cy="32" r="32" fill={bg} />
      {behind}
      {/* shoulders */}
      <path d="M12 64c2-11 10-16 20-16s18 5 20 16z" fill="#fffaf0" opacity=".92" />
      {/* neck and head */}
      <rect x="28" y="40" width="8" height="8" rx="3" fill={skin} />
      <circle cx="32" cy="32" r="12.5" fill={skin} />
      {/* eyes, cheeks, smile */}
      <circle cx="27.5" cy="32" r="1.5" fill={INK} />
      <circle cx="36.5" cy="32" r="1.5" fill={INK} />
      <circle cx="25" cy="36" r="2" fill="#e07a5f" opacity=".35" />
      <circle cx="39" cy="36" r="2" fill="#e07a5f" opacity=".35" />
      <path d="M28.5 37.2c2 2 5 2 7 0" stroke={INK} strokeWidth="1.5" fill="none" strokeLinecap="round" />
      {children}
    </>
  );
}

const ART: Record<AvatarKey, ReactNode> = {
  chef: (
    <Face bg="#d9a441" skin="#c98b5e">
      <path d="M21 25c-4-1-5-7 0-9 1-5 7-6 9-3 2-4 8-4 10 0 3-2 8 0 7 4 4 2 3 8-1 8z" fill="#fffaf0" />
      <rect x="21" y="22" width="22" height="5" rx="2" fill="#fffaf0" stroke="#e9dcc4" />
      <path d="M26 50l6 5 6-5" stroke="#b5462f" strokeWidth="2.5" fill="none" strokeLinecap="round" />
    </Face>
  ),
  baker: (
    <Face bg="#b5462f" skin="#e8b48a">
      <path d="M19.5 30c0-9 5.5-14 12.5-14s12.5 5 12.5 14c-3-4-8-6-12.5-6s-9.5 2-12.5 6z" fill="#5a3a26" />
      <path d="M20 21c3-5 21-5 24 0l-1 3H21z" fill="#fffaf0" />
      <circle cx="41" cy="38" r="1" fill="#fffaf0" />
      <circle cx="23" cy="39" r=".8" fill="#fffaf0" />
    </Face>
  ),
  farmer: (
    <Face bg="#3f6b4a" skin="#a86f47">
      <ellipse cx="32" cy="22" rx="20" ry="4" fill="#e6c26b" />
      <path d="M23 22c0-7 4-10 9-10s9 3 9 10z" fill="#e6c26b" />
      <rect x="23" y="19" width="18" height="3" fill="#b5462f" />
      <path d="M27.5 41c3 1.5 6 1.5 9 0" stroke={INK} strokeWidth="1.4" fill="none" opacity=".5" />
    </Face>
  ),
  volunteer: (
    <Face
      bg="#7aa37a" skin="#d9a27a"
      behind={<circle cx="45" cy="22" r="6" fill="#2b1d14" />}
    >
      <path d="M19.5 31c0-9 5.5-14.5 12.5-14.5S44.5 22 44.5 31c-2-5-7-8-12.5-8S21.5 26 19.5 31z" fill="#2b1d14" />
      <rect x="20" y="22.5" width="24" height="3.2" rx="1.6" fill="#d9a441" />
      <path d="M26 50h12" stroke="#3f6b4a" strokeWidth="3" strokeLinecap="round" />
    </Face>
  ),
  grocer: (
    <Face bg="#e9dcc4" skin="#b07a52">
      <path d="M20 29c0-8 5-13 12-13s12 5 12 13c-2-3-4-4-6-4H26c-2 0-4 1-6 4z" fill="#3a2a20" />
      <path d="M21.5 36c1 7 5 10 10.5 10s9.5-3 10.5-10c-2 2-4 3-5 3-2-2-9-2-11 0-1 0-3-1-5-3z" fill="#3a2a20" />
      <circle cx="27.5" cy="32" r="3.6" fill="none" stroke={INK} strokeWidth="1.3" />
      <circle cx="36.5" cy="32" r="3.6" fill="none" stroke={INK} strokeWidth="1.3" />
      <path d="M31.1 32h1.8" stroke={INK} strokeWidth="1.3" />
    </Face>
  ),
  driver: (
    <Face bg="#2f4a3a" skin="#8d5a3b">
      <path d="M19.5 28c0-8 5.5-12.5 12.5-12.5S44.5 20 44.5 28z" fill="#d9a441" />
      <path d="M30 27h20c0 2-2 3-4 3H30z" fill="#b8862f" />
      <circle cx="32" cy="16.5" r="1.6" fill="#b8862f" />
      <path d="M22 51l10 4 10-4" stroke="#d9a441" strokeWidth="2.5" fill="none" strokeLinecap="round" />
    </Face>
  ),
};

export function isAvatarKey(value: unknown): value is AvatarKey {
  return typeof value === "string" && (AVATARS as readonly string[]).includes(value);
}

/** The chosen character, or the initials on a leaf disc when there is none. */
export function Avatar({ avatar, initials, size = 32, className = "" }: {
  avatar?: string | null; initials: string; size?: number; className?: string;
}) {
  if (isAvatarKey(avatar)) {
    return (
      <svg
        viewBox="0 0 64 64" width={size} height={size} role="img" aria-label={avatar}
        className={`shrink-0 overflow-hidden rounded-full ${className}`}
      >
        <clipPath id={`avatar-clip-${avatar}`}><circle cx="32" cy="32" r="32" /></clipPath>
        <g clipPath={`url(#avatar-clip-${avatar})`}>{ART[avatar]}</g>
      </svg>
    );
  }
  return (
    <span
      style={{ width: size, height: size, fontSize: Math.max(10, size * 0.34) }}
      className={`flex shrink-0 items-center justify-center rounded-full bg-leaf font-mono text-paper-card ${className}`}
    >
      {initials}
    </span>
  );
}
