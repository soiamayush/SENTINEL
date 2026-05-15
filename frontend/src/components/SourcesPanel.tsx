import { useState } from "react";
import type { Incident } from "../types";
import UploadCard from "./UploadCard";
import VideoUploadCard from "./VideoUploadCard";
import WebcamCard from "./WebcamCard";

type Tab = "image" | "video" | "webcam";

const TABS: { id: Tab; label: string; sub: string }[] = [
  { id: "image", label: "Image", sub: "Single frame" },
  { id: "video", label: "Video", sub: "File → live stream" },
  { id: "webcam", label: "Webcam", sub: "Browser camera" },
];

interface Props {
  onIncident: (incident: Incident) => void;
}

export default function SourcesPanel({ onIncident }: Props) {
  const [tab, setTab] = useState<Tab>("image");

  return (
    <div className="panel sources-panel">
      <div className="panel-head">
        <h2>Frame Sources</h2>
        <span className="panel-sub">{TABS.find((t) => t.id === tab)?.sub}</span>
      </div>

      <div className="tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "image" && <UploadCard onIngested={onIncident} />}
      {tab === "video" && <VideoUploadCard />}
      {tab === "webcam" && <WebcamCard onIngested={onIncident} />}
    </div>
  );
}
