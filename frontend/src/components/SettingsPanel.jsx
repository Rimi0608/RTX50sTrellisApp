import React from "react";
import { useSettingsStore } from "../store/taskStore";
import { Cpu, Zap, Layers, Palette } from "lucide-react";

function Toggle({ label, value, onChange, icon, description }) {
  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid #1a1a2e" }}>
      <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
        <span style={{ marginTop: 1 }}>{icon}</span>
        <div>
          <p style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500 }}>{label}</p>
          {description && <p style={{ fontSize: 11, color: "#475569", marginTop: 2 }}>{description}</p>}
        </div>
      </div>
      <button onClick={() => onChange(!value)} style={{
        width: 40, height: 22, borderRadius: 11,
        background: value ? "#4f46e5" : "#1e1e2e",
        border: `1px solid ${value ? "#6366f1" : "#2d2d3d"}`,
        cursor: "pointer", position: "relative", transition: "all .2s",
        flexShrink: 0,
      }}>
        <span style={{
          position: "absolute", top: 2, left: value ? 20 : 2,
          width: 16, height: 16, borderRadius: "50%",
          background: value ? "#fff" : "#475569",
          transition: "left .2s",
        }} />
      </button>
    </div>
  );
}

function QualityPicker({ value, onChange }) {
  const opts = [
    { v: "draft",  label: "Draft",  desc: "Fast · 6 steps" },
    { v: "normal", label: "Normal", desc: "Balanced · 12 steps" },
    { v: "high",   label: "High",   desc: "Best · 20 steps" },
  ];
  return (
    <div style={{ padding: "8px 0", borderBottom: "1px solid #1a1a2e" }}>
      <p style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500, marginBottom: 8 }}>Quality preset</p>
      <div style={{ display: "flex", gap: 6 }}>
        {opts.map((o) => (
          <button key={o.v} onClick={() => onChange(o.v)} style={{
            flex: 1, padding: "8px 4px", borderRadius: 8,
            background: value === o.v ? "#1e1a2e" : "#111118",
            border: `1px solid ${value === o.v ? "#6366f1" : "#1e1e2e"}`,
            color: value === o.v ? "#818cf8" : "#475569",
            cursor: "pointer", fontSize: 12, fontWeight: value === o.v ? 600 : 400,
          }}>
            <div>{o.label}</div>
            <div style={{ fontSize: 10, marginTop: 2 }}>{o.desc}</div>
          </button>
        ))}
      </div>
    </div>
  );
}

export default function SettingsPanel() {
  const { lowVramMode, quality, texturePrompt, textureResolution, setSettings } = useSettingsStore();

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
      <QualityPicker value={quality} onChange={(v) => setSettings({ quality: v })} />
      <Toggle
        label="Low-VRAM mode"
        value={lowVramMode}
        onChange={(v) => setSettings({ lowVramMode: v })}
        icon={<Cpu size={14} color="#818cf8" />}
        description="Forces CPU offloading — slower but safer on <6 GB VRAM"
      />
      <div style={{ padding: "8px 0", borderBottom: "1px solid #1a1a2e" }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8 }}>
          <Palette size={14} color="#818cf8" />
          <p style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500 }}>AI Texture Generation</p>
        </div>
        <input 
          type="text" 
          placeholder="e.g. rusty industrial metal (optional)" 
          value={texturePrompt} 
          onChange={(e) => setSettings({ texturePrompt: e.target.value })}
          style={{ width: "100%", padding: "8px 12px", borderRadius: 8, background: "#111118", border: "1px solid #1e1e2e", color: "#e2e8f0", fontSize: 12, marginBottom: 8 }}
        />
        <select 
          value={textureResolution} 
          onChange={(e) => setSettings({ textureResolution: parseInt(e.target.value) })}
          style={{ width: "100%", padding: "8px 12px", borderRadius: 8, background: "#111118", border: "1px solid #1e1e2e", color: "#e2e8f0", fontSize: 12 }}
        >
          <option value={512}>512x512 (Fastest, Low VRAM)</option>
          <option value={1024}>1024x1024 (Standard)</option>
          <option value={2048}>2048x2048 (High Res)</option>
        </select>
      </div>
    </div>
  );
}
