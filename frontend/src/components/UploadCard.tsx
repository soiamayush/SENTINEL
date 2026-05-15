import { useState } from "react";
import { api } from "../api";
import type { Incident } from "../types";

interface Props {
  onIngested: (incident: Incident) => void;
}

export default function UploadCard({ onIngested }: Props) {
  const [cameraId, setCameraId] = useState("CAM-01");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleFile = async (file: File | null) => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    try {
      const incident = await api.ingest(file, cameraId.trim() || "CAM-01");
      onIngested(incident);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="tab-body">
      <label className="field">
        <span>Camera ID</span>
        <input
          value={cameraId}
          onChange={(e) => setCameraId(e.target.value)}
          spellCheck={false}
        />
      </label>

      <label className={`dropzone ${busy ? "busy" : ""}`}>
        <input
          type="file"
          accept="image/*"
          disabled={busy}
          onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
        />
        <div className="dropzone-inner">
          <div className="dz-icon" aria-hidden>◎</div>
          <div className="dz-title">{busy ? "Analysing…" : "Drop image or click to upload"}</div>
          <div className="dz-sub">Runs OpenCV pipeline + LLM threat assessment</div>
        </div>
      </label>

      {err && <p className="error">{err}</p>}
    </div>
  );
}
