import React from "react";
import { Activity, Cpu, Server, AlertCircle } from "lucide-react";
import { useHealth } from "../hooks/useHealth";

export default function StatusBar() {
  const health = useHealth();
  if (!health) return null;

  const ok = health.status === "ok";
  const vramPct = health.vram_total_gb
    ? Math.round(((health.vram_total_gb - health.vram_free_gb) / health.vram_total_gb) * 100)
    : null;

  return (
    <div style={{
      display: "flex", alignItems: "center", gap: 16,
      padding: "6px 14px",
      background: "#0d0d14", borderBottom: "1px solid #1a1a2e",
      fontSize: 11, color: "#475569",
    }}>
      {/* Status dot */}
      <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
        <span style={{
          width: 6, height: 6, borderRadius: "50%",
          background: ok ? "#22c55e" : "#ef4444",
          boxShadow: ok ? "0 0 6px #22c55e" : "0 0 6px #ef4444",
        }} />
        <span style={{ color: ok ? "#4ade80" : "#f87171" }}>
          {ok ? "TRELLIS Online" : "Worker offline"}
        </span>
      </div>

      {health.gpu_name && (
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <Activity size={11} />
          {health.gpu_name}
        </div>
      )}

      {health.vram_free_gb != null && (
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <Cpu size={11} />
          VRAM {health.vram_free_gb?.toFixed(1)} GB free
          {vramPct != null && ` (${100 - vramPct}% avail)`}
        </div>
      )}

      {health.queue_depth > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <Server size={11} />
          {health.queue_depth} queued
        </div>
      )}

      <div style={{ marginLeft: "auto" }}>
        TRELLIS 3D · v1.0
      </div>
    </div>
  );
}
