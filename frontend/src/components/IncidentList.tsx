import type { Incident } from "../types";
import LevelBadge from "./LevelBadge";

interface Props {
  incidents: Incident[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  onClear: () => void;
  onDelete: (id: number) => void;
}

const time = (iso: string) =>
  new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

export default function IncidentList({
  incidents,
  selectedId,
  onSelect,
  onClear,
  onDelete,
}: Props) {
  const handleClear = () => {
    if (incidents.length === 0) return;
    if (window.confirm(`Delete all ${incidents.length} incident(s)?`)) onClear();
  };

  const handleDelete = (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    onDelete(id);
  };

  return (
    <div className="panel incident-list">
      <div className="panel-head">
        <h2>Incident Log</h2>
        <div className="head-actions">
          <span className="panel-sub">{incidents.length} events</span>
          <button
            type="button"
            className="ghost-btn"
            onClick={handleClear}
            disabled={incidents.length === 0}
            title="Delete all incidents"
          >
            Clear log
          </button>
        </div>
      </div>
      <ul>
        {incidents.length === 0 && (
          <li className="empty">No incidents yet. Upload a frame to begin.</li>
        )}
        {incidents.map((i) => (
          <li
            key={i.id}
            className={`row ${selectedId === i.id ? "active" : ""}`}
            onClick={() => onSelect(i.id)}
          >
            <LevelBadge level={i.threat_level} />
            <div className="row-main">
              <div className="row-title">
                {i.camera_id} · {i.faces_detected} face(s)
              </div>
              <div className="row-sub">{i.summary}</div>
            </div>
            <div className="row-time">{time(i.created_at)}</div>
            <button
              type="button"
              className="row-delete"
              onClick={(e) => handleDelete(e, i.id)}
              title="Delete this incident"
              aria-label={`Delete incident ${i.id}`}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
