import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import App from "./App";

beforeEach(() => {
  vi.stubGlobal("WebSocket", class {
    onopen?: () => void;
    onclose?: () => void;
    onerror?: () => void;
    onmessage?: () => void;
    constructor() {}
    close() {}
  });

  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/health") {
        return new Response(
          JSON.stringify({ status: "ok", app: "Sentinel Vision", llm_enabled: false, llm_model: "rules" }),
          { status: 200, headers: { "content-type": "application/json" } }
        );
      }
      if (url.startsWith("/api/incidents/stats")) {
        return new Response(
          JSON.stringify({ total: 0, by_level: {}, last_24h: 0, avg_motion: 0, cameras: [] }),
          { status: 200, headers: { "content-type": "application/json" } }
        );
      }
      if (url.startsWith("/api/incidents")) {
        return new Response(JSON.stringify({ items: [], total: 0 }), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response("", { status: 404 });
    })
  );
});

describe("App", () => {
  it("renders header and key panels", async () => {
    render(<App />);
    expect(screen.getByText("SENTINEL VISION")).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText(/Sentinel Vision/i)).toBeTruthy();
    });
    expect(screen.getByText(/Frame Sources/i)).toBeTruthy();
    expect(screen.getByText(/Incident Log/i)).toBeTruthy();
    expect(screen.getAllByText(/Threat Assessment/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/No incidents yet/i)).toBeTruthy();
    // Tabs render
    expect(screen.getByRole("button", { name: /^Image$/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^Video$/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^Webcam$/ })).toBeTruthy();
  });
});
