import React from "react";
import { Clock, CheckCircle, XCircle, Loader, Trash2 } from "lucide-react";
import { useTaskStore } from "../store/taskStore";

const STATUS_COLORS = {
  queued:    { bg: "#1a1a2e", border: "#2d2d3d",  icon: <Clock size={12} color="#64748b" /> },
  running:   { bg: "#1e1a2e", border: "#4f46e5",  icon: <Loader size={12} color="#818cf8" style={{ animation: "spin 1s linear infinite" }} /> },
  done:      { bg: "#1a2a1a", border: "#16a34a",  icon: <CheckCircle size={12} color="#4ade80" /> },
  failed:    { bg: "#2a1a1a", border: "#dc2626",  icon: <XCircle size={12} color="#f87171" /> },
  cancelled: { bg: "#1a1a1a", border: "#475569",  icon: <XCircle size={12} color="#475569" /> },
};

export default function TaskCard({ task, isActive, onClick }) {
  const setActive  = useTaskStore((s) => s.setActive);
  const updateTask = useTaskStore((s) => s.updateTask);
  const colors = STATUS_COLORS[task.status] || STATUS_COLORS.queued;

  const handleDelete = async (e) => {
    e.stopPropagation();
    if (!confirm("Delete this task and its files?")) return;
    await fetch(`/api/tasks/${task.id}`, { method: "DELETE" });
    updateTask(task.id, { _deleted: true });
  };

  if (task._deleted) return null;

  return (
    <div
      onClick={() => { setActive(task.id); onClick?.(task); }}
      style={{
        border: `1.5px solid ${isActive ? "#6366f1" : colors.border}`,
        background: isActive ? "#1a1a2e" : colors.bg,
        borderRadius: 12, padding: "10px 12px",
        cursor: "pointer", transition: "all .15s",
        display: "flex", gap: 10, alignItems: "center",
      }}
    >
      {/* Thumbnail or placeholder */}
      <div style={{
        width: 48, height: 48, borderRadius: 8, flexShrink: 0,
        background: "#111118", overflow: "hidden",
        display: "flex", alignItems: "center", justifyContent: "center",
      }}>
        {task.thumbUrl ? (
          <img src={task.thumbUrl} alt="" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        ) : task.previewUrl ? (
          <img src={task.previewUrl} alt="" style={{ width: "100%", height: "100%", objectFit: "contain" }} />
        ) : (
          <span style={{ fontSize: 20 }}>🧊</span>
        )}
      </div>

      {/* Info */}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {colors.icon}
          <span style={{ fontSize: 12, fontWeight: 500, color: "#e2e8f0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {task.fileName || task.id.slice(0, 8)}
          </span>
        </div>
        <p style={{ fontSize: 11, color: "#475569", marginTop: 2 }}>
          {task.status === "running" ? `${task.stage || "…"} ${task.progress}%` : task.status}
          {task.faceCount ? ` · ${(task.faceCount / 1000).toFixed(0)}k faces` : ""}
          {task.genTime ? ` · ${task.genTime.toFixed(0)}s` : ""}
        </p>

        {/* Progress bar for running */}
        {task.status === "running" && (
          <div style={{ marginTop: 5, height: 2, borderRadius: 1, background: "#1e1e2e" }}>
            <div style={{
              height: "100%", borderRadius: 1,
              background: "linear-gradient(90deg, #4f46e5, #818cf8)",
              width: `${task.progress}%`, transition: "width .4s",
            }} />
          </div>
        )}
      </div>

      {/* Delete */}
      <button onClick={handleDelete} style={{
        background: "none", border: "none", cursor: "pointer",
        color: "#334155", padding: 4, borderRadius: 6,
        flexShrink: 0, transition: "color .15s",
      }}
        onMouseOver={(e) => e.currentTarget.style.color = "#f87171"}
        onMouseOut={(e) => e.currentTarget.style.color = "#334155"}
      >
        <Trash2 size={13} />
      </button>
    </div>
  );
}
