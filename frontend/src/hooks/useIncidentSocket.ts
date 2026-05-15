import { useEffect, useRef, useState } from "react";
import { buildWsUrl } from "../api";
import type { Incident } from "../types";

type WsStatus = "connecting" | "open" | "closed";

export function useIncidentSocket(onIncident: (i: Incident) => void) {
  const [status, setStatus] = useState<WsStatus>("connecting");
  const cbRef = useRef(onIncident);
  cbRef.current = onIncident;

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: number | null = null;
    let cancelled = false;

    const connect = () => {
      setStatus("connecting");
      ws = new WebSocket(buildWsUrl());
      ws.onopen = () => setStatus("open");
      ws.onclose = () => {
        if (cancelled) return;
        setStatus("closed");
        retry = window.setTimeout(connect, 2500);
      };
      ws.onerror = () => ws?.close();
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "incident" && msg.payload) cbRef.current(msg.payload as Incident);
        } catch {
          // ignore non-JSON / ping frames
        }
      };
    };

    connect();
    return () => {
      cancelled = true;
      if (retry) window.clearTimeout(retry);
      ws?.close();
    };
  }, []);

  return status;
}
