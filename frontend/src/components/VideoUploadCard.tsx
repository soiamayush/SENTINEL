import { useEffect, useRef, useState } from "react";
import { api, type VideoJobStatus } from "../api";

interface JobState extends Partial<VideoJobStatus> {
  job_id: string;
  status: VideoJobStatus["status"];
}

export default function VideoUploadCard() {
  const [cameraId, setCameraId] = useState("CAM-VIDEO");
  const [sampleEvery, setSampleEvery] = useState(1.0);
  const [maxFrames, setMaxFrames] = useState(30);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<JobState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, []);

  const handleFile = async (file: File | null) => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    setJob(null);
    if (pollRef.current) window.clearInterval(pollRef.current);

    try {
      const ack = await api.uploadVideo(
        file,
        cameraId.trim() || "CAM-VIDEO",
        Math.max(0.1, Math.min(10, sampleEvery)),
        Math.max(1, Math.min(500, Math.round(maxFrames)))
      );
      setJob({ job_id: ack.job_id, status: "running" });

      pollRef.current = window.setInterval(async () => {
        try {
          const status = await api.videoJob(ack.job_id);
          setJob(status);
          if (status.status === "completed" || status.status === "failed") {
            if (pollRef.current) window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
        } catch {
          // transient — keep polling
        }
      }, 1500);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const progressPct =
    job?.total_frames && job?.processed_frames
      ? Math.min(100, Math.round((job.processed_frames / Math.max(1, job.total_frames)) * 100))
      : null;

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

      <div className="row">
        <label className="field">
          <span>Sample every (s)</span>
          <input
            type="number"
            min={0.1}
            max={10}
            step={0.1}
            value={sampleEvery}
            onChange={(e) => setSampleEvery(Number(e.target.value))}
          />
        </label>
        <label className="field">
          <span>Max frames</span>
          <input
            type="number"
            min={1}
            max={500}
            value={maxFrames}
            onChange={(e) => setMaxFrames(Number(e.target.value))}
          />
        </label>
      </div>

      <label className={`dropzone ${busy ? "busy" : ""}`}>
        <input
          type="file"
          accept="video/*"
          disabled={busy}
          onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
        />
        <div className="dropzone-inner">
          <div className="dz-icon" aria-hidden>▶</div>
          <div className="dz-title">{busy ? "Uploading…" : "Choose .mp4 / .webm video"}</div>
          <div className="dz-sub">
            Backend samples frames; each becomes a live incident on the dashboard
          </div>
        </div>
      </label>

      {job && (
        <div className="job-card">
          <div className="job-head">
            <span className={`job-pill job-${job.status}`}>{job.status.toUpperCase()}</span>
            <span className="mono job-id">{job.job_id}</span>
          </div>
          {progressPct !== null && (
            <div className="progress">
              <div className="progress-bar" style={{ width: `${progressPct}%` }} />
            </div>
          )}
          <div className="job-meta">
            {job.processed_frames ?? 0} / {job.total_frames ?? "?"} frames sampled
            {job.duration_seconds ? ` · ${job.duration_seconds}s clip` : ""}
            {job.fps ? ` · ${job.fps} fps source` : ""}
          </div>
          {job.error && <p className="error">{job.error}</p>}
        </div>
      )}

      {err && <p className="error">{err}</p>}
    </div>
  );
}
