import React from "react";
import { useSettingsStore } from "../store/taskStore";
import { Cpu, Palette, Sliders, Dice6 } from "lucide-react";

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
    { v: "normal", label: "Normal", desc: "Balanced · 12s" },
    { v: "high",   label: "High",   desc: "Detail · 20s" },
    { v: "ultra",  label: "Ultra",  desc: "Best · 30s" },
    { v: "expert", label: "Expert", desc: "Custom Config" },
  ];
  return (
    <div style={{ padding: "8px 0", borderBottom: "1px solid #1a1a2e" }}>
      <p style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500, marginBottom: 8 }}>Quality preset</p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {opts.map((o) => (
          <button key={o.v} onClick={() => onChange(o.v)} style={{
            flex: "1 1 30%", padding: "8px 4px", borderRadius: 8,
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

function SliderRow({ label, min, max, step, value, onChange }) {
  return (
    <div style={{ padding: "4px 0" }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
        <span style={{ fontSize: 11, color: "#94a3b8" }}>{label}</span>
        <span style={{ fontSize: 11, color: "#6366f1" }}>{value}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(parseFloat(e.target.value))} style={{ width: "100%", accentColor: "#6366f1" }} />
    </div>
  );
}

export default function SettingsPanel() {
  const { 
    lowVramMode, quality, seed, texturePrompt, textureResolution, 
    ssSteps, ssCfg, slatSteps, slatCfg, multiImageMode,
    setSettings 
  } = useSettingsStore();

  // Load backend settings once on mount
  React.useEffect(() => {
    fetch("/api/settings")
      .then((r) => r.json())
      .then((data) => {
        setSettings({
          lowVramMode: data.low_vram_mode ?? false,
        });
      })
      .catch(() => {});
  }, []);

  // Push VRAM mode changes to backend
  const handleVramToggle = (v) => {
    setSettings({ lowVramMode: v });
    fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ low_vram_mode: v }),
    }).catch(() => {});
  };

  React.useEffect(() => {
    if (quality === "expert") {
      // no-op: just ensures expert params are visible
    }
  }, [quality]);

  const randomizeSeed = () => {
    setSettings({ seed: Math.floor(Math.random() * 2147483647) });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 0, paddingBottom: 16 }}>
      <QualityPicker value={quality} onChange={(v) => setSettings({ quality: v })} />
      
      {quality === "expert" && (
        <div style={{ padding: "12px 12px", borderBottom: "1px solid #1a1a2e", background: "#0f0f13", borderRadius: 8, marginTop: 8 }}>
          <p style={{ fontSize: 13, color: "#818cf8", fontWeight: 600, marginBottom: 8, display: "flex", alignItems: "center", gap: 6 }}>
            <Sliders size={14} /> Expert Parameters
          </p>
          <SliderRow label="Sparse Structure Steps" min={1} max={50} step={1} value={ssSteps} onChange={v => setSettings({ ssSteps: v })} />
          <SliderRow label="Sparse Structure CFG" min={1} max={15} step={0.5} value={ssCfg} onChange={v => setSettings({ ssCfg: v })} />
          <SliderRow label="SLAT Steps" min={1} max={50} step={1} value={slatSteps} onChange={v => setSettings({ slatSteps: v })} />
          <SliderRow label="SLAT CFG" min={1} max={15} step={0.5} value={slatCfg} onChange={v => setSettings({ slatCfg: v })} />
          
          <div style={{ marginTop: 8 }}>
            <span style={{ fontSize: 11, color: "#94a3b8", display: "block", marginBottom: 4 }}>Multi-View Fusion Mode</span>
            <select value={multiImageMode} onChange={e => setSettings({ multiImageMode: e.target.value })} style={{ width: "100%", padding: "6px 8px", borderRadius: 6, background: "#111118", border: "1px solid #1e1e2e", color: "#e2e8f0", fontSize: 11 }}>
              <option value="stochastic">Stochastic (Fast)</option>
              <option value="multidiffusion">Multi-Diffusion (Best Detail)</option>
            </select>
          </div>
        </div>
      )}

      {/* Seed control */}
      <div style={{ padding: "8px 0", borderBottom: "1px solid #1a1a2e" }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8 }}>
          <Dice6 size={14} color="#818cf8" />
          <p style={{ fontSize: 13, color: "#e2e8f0", fontWeight: 500 }}>Seed</p>
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <input
            type="number"
            value={seed}
            onChange={(e) => setSettings({ seed: parseInt(e.target.value) || 0 })}
            style={{ flex: 1, padding: "8px 12px", borderRadius: 8, background: "#111118", border: "1px solid #1e1e2e", color: "#e2e8f0", fontSize: 12 }}
          />
          <button onClick={randomizeSeed} title="Randomize seed" style={{
            padding: "8px 12px", borderRadius: 8, background: "#1e1a2e",
            border: "1px solid #4f46e5", color: "#818cf8", cursor: "pointer",
            fontSize: 12, fontWeight: 500,
          }}>🎲</button>
        </div>
      </div>

      <Toggle
        label="VRAM Efficiency Mode"
        value={lowVramMode}
        onChange={handleVramToggle}
        icon={<Cpu size={14} color="#818cf8" />}
        description="Sequential staging for < 7.5 GB GPUs"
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
