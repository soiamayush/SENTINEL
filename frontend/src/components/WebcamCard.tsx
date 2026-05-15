import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Incident } from "../types";

interface Props {
  onIngested: (incident: Incident) => void;
}

const DEFAULT_INTERVAL_MS = 1500;

export default function WebcamCard({ onIngested }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const busyRef = useRef(false);

  const [cameraId, setCameraId] = useState("CAM-LIVE");
  const [intervalMs, setIntervalMs] = useState(DEFAULT_INTERVAL_MS);
  const [active, setActive] = useState(false);
  const [count, setCount] = useState(0);
  const [err, setErr] = useState<string | null>(null);

  const stop = useCallback(() => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setActive(false);
  }, []);

  const captureFrame = useCallback(async () => {
    if (busyRef.current) return; // skip if previous send still in flight
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !streamRef.current) return;
    if (video.readyState < 2 || !video.videoWidth) return;

    const w = video.videoWidth;
    const h = video.videoHeight;
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, w, h);

    busyRef.current = true;
    try {
      const blob: Blob | null = await new Promise((resolve) =>
        canvas.toBlob((b) => resolve(b), "image/jpeg", 0.85)
      );
      if (!blob) return;
      const file = new File([blob], `frame-${Date.now()}.jpg`, { type: "image/jpeg" });
      const incident = await api.ingest(file, cameraId.trim() || "CAM-LIVE", "webcam");
      onIngested(incident);
      setCount((c) => c + 1);
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Frame send failed");
    } finally {
      busyRef.current = false;
    }
  }, [cameraId, onIngested]);

  const start = useCallback(async () => {
    setErr(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setErr("This browser does not expose a webcam API.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setActive(true);
      setCount(0);
      timerRef.current = window.setInterval(captureFrame, Math.max(500, intervalMs));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Webcam access denied");
    }
  }, [captureFrame, intervalMs]);

  useEffect(() => () => stop(), [stop]);

  // If the interval changes while running, restart the timer.
  useEffect(() => {
    if (!active) return;
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = window.setInterval(captureFrame, Math.max(500, intervalMs));
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
    };
  }, [intervalMs, active, captureFrame]);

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

      <label className="field">
        <span>Sample every (ms)</span>
        <input
          type="number"
          min={500}
          max={10000}
          step={100}
          value={intervalMs}
          onChange={(e) => setIntervalMs(Number(e.target.value))}
        />
      </label>

      <div className="webcam-preview">
        <video ref={videoRef} playsInline muted />
        <canvas ref={canvasRef} hidden />
        {!active && <div className="webcam-placeholder">Camera off</div>}
        {active && <div className="webcam-live">● LIVE · {count}</div>}
      </div>

      <div className="webcam-controls">
        {active ? (
          <button type="button" className="danger" onClick={stop}>
            Stop camera
          </button>
        ) : (
          <button type="button" className="primary" onClick={start}>
            Start camera
          </button>
        )}
      </div>

      {err && <p className="error">{err}</p>}
    </div>
  );
}
