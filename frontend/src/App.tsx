import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import IncidentDetail from "./components/IncidentDetail";
import IncidentList from "./components/IncidentList";
import SourcesPanel from "./components/SourcesPanel";
import StatCard from "./components/StatCard";
import { useIncidentSocket } from "./hooks/useIncidentSocket";
import type { Health, Incident, Stats } from "./types";
import "./App.css";

const SECTOR_ID = "SECTOR-IND-01";
const MONTHS = [
  "JAN",
  "FEB",
  "MAR",
  "APR",
  "MAY",
  "JUN",
  "JUL",
  "AUG",
  "SEP",
  "OCT",
  "NOV",
  "DEC",
];

function pad2(n: number): string {
  return n.toString().padStart(2, "0");
}

function formatDtg(d: Date): string {
  return `${pad2(d.getDate())}${pad2(d.getHours())}${pad2(d.getMinutes())}L ${
    MONTHS[d.getMonth()]
  } ${String(d.getFullYear()).slice(2)}`;
}

function Insignia() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden
    >
      <path
        d="M12 2 L20 5 V12 C20 17 16 21 12 22 C8 21 4 17 4 12 V5 Z"
        stroke="currentColor"
        strokeWidth="1.6"
        fill="rgba(245,158,58,0.1)"
        strokeLinejoin="round"
      />
      <path
        d="M8 12 L11 15 L16 9"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function App() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [now, setNow] = useState<Date>(() => new Date());

  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);

  const refreshAll = useCallback(async () => {
    const [listing, s, h] = await Promise.all([
      api.list(50).catch(() => null),
      api.stats().catch(() => null),
      api.health().catch(() => null),
    ]);
    if (listing) setIncidents(listing.items);
    if (s) setStats(s);
    if (h) setHealth(h);
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const onLive = useCallback((incident: Incident) => {
    setIncidents((prev) => {
      const filtered = prev.filter((i) => i.id !== incident.id);
      return [{ ...incident, annotated_image: null }, ...filtered].slice(0, 50);
    });
    api.stats().then(setStats).catch(() => undefined);
  }, []);

  const wsStatus = useIncidentSocket(onLive);

  const selected = useMemo(
    () => incidents.find((i) => i.id === selectedId) ?? null,
    [incidents, selectedId]
  );

  const onIngested = useCallback((incident: Incident) => {
    setIncidents((prev) =>
      [incident, ...prev.filter((i) => i.id !== incident.id)].slice(0, 50)
    );
    setSelectedId(incident.id);
    api.stats().then(setStats).catch(() => undefined);
  }, []);

  const onClearAll = useCallback(async () => {
    try {
      await api.clearAll();
      setIncidents([]);
      setSelectedId(null);
      const s = await api.stats();
      setStats(s);
    } catch {
      // ignore
    }
  }, []);

  const onDeleteOne = useCallback(
    async (id: number) => {
      try {
        await api.deleteOne(id);
        setIncidents((prev) => prev.filter((i) => i.id !== id));
        if (selectedId === id) setSelectedId(null);
        const s = await api.stats();
        setStats(s);
      } catch {
        // ignore
      }
    },
    [selectedId]
  );

  const critical = stats?.by_level?.critical ?? 0;
  const high = stats?.by_level?.high ?? 0;
  const medium = stats?.by_level?.medium ?? 0;

  const opStatus = useMemo<"NOMINAL" | "ELEVATED" | "ALERT" | "CRITICAL">(() => {
    if (critical > 0) return "CRITICAL";
    if (high > 0) return "ALERT";
    if (medium > 0) return "ELEVATED";
    return "NOMINAL";
  }, [critical, high, medium]);

  return (
    <div className="shell">
      <div className="classification-bar" role="presentation">
        <span>RESTRICTED // OFFICIAL USE</span>
        <span className="tricolor" aria-hidden />
        <span>BHARAT OPERATIONS COMMAND</span>
      </div>

      <header className="topbar">
        <div className="brand">
          <div className="insignia">
            <Insignia />
          </div>
          <div className="brand-text">
            <div className="brand-title">SENTINEL VISION</div>
            <div className="brand-sub">
              <span lang="hi">सतर्क दृष्टि</span> · AI Surveillance Command
            </div>
          </div>
        </div>
        <div className="status-cluster">
          <span className="meta-block">
            <span className="meta-k">DTG</span>
            <span className="meta-v mono">{formatDtg(now)}</span>
          </span>
          <span className="meta-block">
            <span className="meta-k">Sector</span>
            <span className="meta-v mono">{SECTOR_ID}</span>
          </span>
          <span className={`pill ws-${wsStatus}`}>
            <span className="dot" /> LINK · {wsStatus.toUpperCase()}
          </span>
          <span className={`pill ${health?.llm_enabled ? "llm-on" : "llm-off"}`}>
            ANALYST · {health?.llm_model ?? "rules"}
          </span>
          <span className={`op-status op-${opStatus.toLowerCase()}`}>
            <span className="dot" /> {opStatus}
          </span>
        </div>
      </header>

      <section className="stat-row">
        <StatCard label="Total Events" value={stats?.total ?? 0} />
        <StatCard
          label="Last 24h"
          value={stats?.last_24h ?? 0}
          hint="rolling window"
        />
        <StatCard
          label="Critical"
          value={critical}
          tone={critical > 0 ? "danger" : "default"}
        />
        <StatCard
          label="High"
          value={high}
          tone={high > 0 ? "warn" : "default"}
        />
        <StatCard label="Medium" value={medium} tone="default" />
        <StatCard
          label="Kinetic Avg"
          value={`${((stats?.avg_motion ?? 0) * 100).toFixed(1)}%`}
          hint={`${stats?.cameras.length ?? 0} sensor(s)`}
        />
      </section>

      <section className="main-grid">
        <div className="col-left">
          <SourcesPanel onIncident={onIngested} />
          <IncidentList
            incidents={incidents}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onClear={onClearAll}
            onDelete={onDeleteOne}
          />
        </div>
        <div className="col-right">
          <IncidentDetail incident={selected} />
        </div>
      </section>

      <footer className="foot">
        <span className="mono">
          BUILD 0.1.0 ·{" "}
          {health?.llm_enabled
            ? `ANALYST: ${health?.llm_model}`
            : "ANALYST: rule-based"}
        </span>
        <span className="mono">RESTRICTED // OFFICIAL USE · NCS-IND</span>
      </footer>
    </div>
  );
}
