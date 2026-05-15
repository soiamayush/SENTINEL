export type ThreatLevel = "info" | "low" | "medium" | "high" | "critical";

export interface Detection {
  label: string;
  confidence: number;
  box: [number, number, number, number];
}

export interface Incident {
  id: number;
  created_at: string;
  source: string;
  camera_id: string;
  width: number;
  height: number;
  faces_detected: number;
  motion_score: number;
  brightness: number;
  sharpness: number;
  edge_density: number;
  threat_level: ThreatLevel;
  summary: string;
  recommendation: string;
  llm_provider: string;
  detections: Detection[];
  annotated_image: string | null;
}

export interface IncidentListResponse {
  items: Incident[];
  total: number;
}

export interface Stats {
  total: number;
  by_level: Record<string, number>;
  last_24h: number;
  avg_motion: number;
  cameras: string[];
}

export interface Health {
  status: string;
  app: string;
  llm_enabled: boolean;
  llm_model: string;
}
