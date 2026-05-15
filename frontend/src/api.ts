import type { Health, Incident, IncidentListResponse, Stats } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

const u = (path: string): string => `${API_BASE}${path}`;

const json = async <T,>(res: Response): Promise<T> => {
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}: ${await res.text()}`);
  return res.json() as Promise<T>;
};

export interface VideoJobAck {
  job_id: string;
  status: string;
  message: string;
}

export interface VideoJobStatus {
  job_id: string;
  status: "pending" | "running" | "completed" | "failed";
  camera_id: string;
  processed_frames: number;
  total_frames: number;
  fps: number;
  duration_seconds: number;
  sample_every_seconds: number;
  error: string | null;
}

export const api = {
  health: () => fetch(u("/health")).then((r) => json<Health>(r)),
  stats: () => fetch(u("/api/incidents/stats")).then((r) => json<Stats>(r)),
  list: (limit = 20) =>
    fetch(u(`/api/incidents?limit=${limit}`)).then((r) => json<IncidentListResponse>(r)),
  get: (id: number) => fetch(u(`/api/incidents/${id}`)).then((r) => json<Incident>(r)),

  ingest: (file: File, cameraId: string, source = "operator-upload") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("camera_id", cameraId);
    fd.append("source", source);
    fd.append("include_annotated", "true");
    return fetch(u("/api/incidents"), { method: "POST", body: fd }).then((r) => json<Incident>(r));
  },

  uploadVideo: (
    file: File,
    cameraId: string,
    sampleEverySeconds: number,
    maxFrames: number
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("camera_id", cameraId);
    fd.append("source", "video-upload");
    fd.append("sample_every_seconds", String(sampleEverySeconds));
    fd.append("max_frames", String(maxFrames));
    return fetch(u("/api/video"), { method: "POST", body: fd }).then((r) => json<VideoJobAck>(r));
  },

  videoJob: (jobId: string) =>
    fetch(u(`/api/video/${jobId}`)).then((r) => json<VideoJobStatus>(r)),

  clearAll: () =>
    fetch(u("/api/incidents"), { method: "DELETE" }).then((r) => json<{ deleted: number }>(r)),

  deleteOne: (id: number) =>
    fetch(u(`/api/incidents/${id}`), { method: "DELETE" }).then((r) =>
      json<{ deleted: number }>(r)
    ),
};

export const buildWsUrl = (): string => {
  if (API_BASE) {
    const httpUrl = new URL(API_BASE);
    const proto = httpUrl.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${httpUrl.host}/ws/incidents`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/incidents`;
};
