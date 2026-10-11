import { useId } from "react";
import { useTranslation } from "react-i18next";

export type AvatarState = "idle" | "thinking" | "speaking";

/** Animierte Coach-Figur (SVG): atmet und blinzelt, schaut beim Auswerten nach oben und bewegt beim Vorlesen den Mund.
 *  Die Mundbewegung läuft, solange gesprochen wird; sie ist keine Lippensynchronisation. Ohne Bewegung bei «weniger Bewegung». */
export function CoachAvatar({ state = "idle", size = 72 }: { state?: AvatarState; size?: number }) {
  const { t } = useTranslation();
  const id = useId().replace(/:/g, "");
  return (
    <svg className={`coach-avatar is-${state}`} width={size} height={size} viewBox="0 0 120 120" role="img" aria-label={t(`coach.avatar.${state}`)}>
      <defs>
        <linearGradient id={`g${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#5b6cff" /><stop offset="1" stopColor="#1fb8a0" />
        </linearGradient>
      </defs>
      <g className="body">
        <rect x="14" y="16" width="92" height="88" rx="34" fill={`url(#g${id})`} />
        <g className="eyes">
          <ellipse cx="44" cy="54" rx="11" ry="12" fill="#fff" /><ellipse cx="76" cy="54" rx="11" ry="12" fill="#fff" />
          <g className="pupils" fill="#14161c"><circle cx="44" cy="56" r="5" /><circle cx="76" cy="56" r="5" /></g>
        </g>
        <path className="brows" d="M31 38 q13 -8 26 0 M63 38 q13 -8 26 0" stroke="#fff" strokeWidth="3.5" strokeLinecap="round" fill="none" opacity=".85" />
        <ellipse className="mouth" cx="60" cy="82" rx="12" ry="6" fill="#14161c" />
        <circle cx="26" cy="74" r="6" fill="#fff" opacity=".18" /><circle cx="94" cy="74" r="6" fill="#fff" opacity=".18" />
      </g>
      <g className="dots" fill="currentColor" opacity="0">
        <circle cx="46" cy="8" r="3.5" /><circle cx="60" cy="8" r="3.5" /><circle cx="74" cy="8" r="3.5" />
      </g>
    </svg>
  );
}
