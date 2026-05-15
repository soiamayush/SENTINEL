import type { ThreatLevel } from "../types";

const TONE: Record<ThreatLevel, string> = {
  info: "badge-info",
  low: "badge-low",
  medium: "badge-medium",
  high: "badge-high",
  critical: "badge-critical",
};

export default function LevelBadge({ level }: { level: ThreatLevel }) {
  return <span className={`badge ${TONE[level]}`}>{level.toUpperCase()}</span>;
}
