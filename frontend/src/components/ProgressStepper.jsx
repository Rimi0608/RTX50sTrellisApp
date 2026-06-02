import React from "react";
import { CheckCircle, Loader, Circle, AlertTriangle } from "lucide-react";

const STAGES = [
  { key: "queued",           label: "Queued",       icon: "⏳" },
  { key: "preprocessing",    label: "Preprocess",   icon: "🔍" },
  { key: "background_removal", label: "BG Remove",  icon: "✂️" },
  { key: "image_encoding",   label: "Encode",       icon: "🧬" },
  { key: "sparse_structure", label: "Structure",    icon: "🕸️" },
  { key: "slat_decode",      label: "Decode",       icon: "🔮" },
  { key: "mesh_export",      label: "Export",       icon: "📦" },
];

function stageIndex(key) {
  return STAGES.findIndex((s) => s.key === key);
}

function StageNode({ stage, currentStage, status, progress, oomDegraded, isLast }) {
  const ci = stageIndex(currentStage || "queued");
  const si = stageIndex(stage.key);
  const done    = status === "done" || si < ci;
  const active  = si === ci && status === "running";
  const failed  = status === "failed" && active;
  const pending = si > ci;

  let bg = "#1e1e2e", border = "#2d2d3d", color = "#475569";
  if (done)   { bg = "#1a2a1a"; border = "#16a34a"; color = "#4ade80"; }
  if (active) { bg = "#1e1a2e"; border = "#6366f1"; color = "#818cf8"; }
  if (failed) { bg = "#2a1a1a"; border = "#dc2626"; color = "#f87171"; }

  const pct = active ? Math.max(0, progress) : done ? 100 : 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", flex: 1 }}>
      {/* connector line before */}
      <div style={{ display: "flex", alignItems: "center", width: "100%" }}>
        {/* Node circle */}
        <div style={{
          width: 36, height: 36, borderRadius: "50%",
          background: bg, border: `2px solid ${border}`,
          display: "flex", alignItems: "center", justifyContent: "center",
          flexShrink: 0, position: "relative", transition: "all .3s",
        }}>
          {done   && <CheckCircle size={16} color="#4ade80" />}
          {active && !failed && <Loader size={16} color="#818cf8" style={{ animation: "spin 1s linear infinite" }} />}
          {failed && <AlertTriangle size={16} color="#f87171" />}
          {pending && <span style={{ fontSize: 13 }}>{stage.icon}</span>}

          {/* Progress ring for active */}
          {active && (
            <svg style={{ position: "absolute", inset: -2, width: 40, height: 40 }}>
              <circle cx="20" cy="20" r="17" fill="none" stroke="#312e81" strokeWidth="2" />
              <circle
                cx="20" cy="20" r="17" fill="none" stroke="#6366f1" strokeWidth="2"
                strokeDasharray={`${(pct / 100) * 106.8} 106.8`}
                strokeLinecap="round"
                transform="rotate(-90 20 20)"
                style={{ transition: "stroke-dasharray .4s" }}
              />
            </svg>
          )}
        </div>

        {/* Connector */}
        {!isLast && (
          <div style={{
            flex: 1, height: 2,
            background: done ? "#16a34a" : "#1e1e2e",
            transition: "background .4s",
          }} />
        )}
      </div>

      {/* Label */}
      <div style={{ marginTop: 6, textAlign: "center" }}>
        <p style={{ fontSize: 11, color, fontWeight: active ? 600 : 400 }}>
          {stage.label}
        </p>
        {active && (
          <p style={{ fontSize: 10, color: "#6366f1", marginTop: 1 }}>{pct}%</p>
        )}
        {active && oomDegraded && (
          <p style={{ fontSize: 9, color: "#f59e0b" }}>↓ quality</p>
        )}
      </div>
    </div>
  );
}

export default function ProgressStepper({ task }) {
  if (!task) return null;
  return (
    <div style={{ padding: "0 4px" }}>
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
      <div style={{ display: "flex", alignItems: "flex-start" }}>
        {STAGES.map((s, i) => (
          <StageNode
            key={s.key}
            stage={s}
            currentStage={task.stage || (task.status === "queued" ? "queued" : null)}
            status={task.status}
            progress={task.progress}
            oomDegraded={task.oomDegraded}
            isLast={i === STAGES.length - 1}
          />
        ))}
      </div>

      {/* Status bar */}
      {task.status === "running" && (
        <div style={{
          marginTop: 14, height: 4, borderRadius: 2,
          background: "#1e1e2e", overflow: "hidden",
        }}>
          <div style={{
            height: "100%", borderRadius: 2,
            background: "linear-gradient(90deg, #4f46e5, #818cf8)",
            width: `${task.progress}%`,
            transition: "width .5s",
          }} />
        </div>
      )}

      {task.status === "failed" && (
        <div style={{
          marginTop: 10, padding: "8px 12px",
          background: "#1f1215", border: "1px solid #7f1d1d",
          borderRadius: 8, fontSize: 12, color: "#f87171",
        }}>
          ✗ {task.errorMsg || "Generation failed"}
        </div>
      )}

      {task.oomDegraded && task.status !== "failed" && (
        <div style={{
          marginTop: 8, padding: "6px 10px",
          background: "#1f1a0d", border: "1px solid #78350f",
          borderRadius: 6, fontSize: 11, color: "#fbbf24",
        }}>
          ⚠ Output quality reduced due to VRAM limits — result still valid
        </div>
      )}
    </div>
  );
}
