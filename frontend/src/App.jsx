import React, { useEffect, useState } from "react";
import { Settings, ChevronLeft, ChevronRight } from "lucide-react";

import { useTaskStore, useViewerStore } from "./store/taskStore";
import { useTaskWebSocket } from "./hooks/useWebSocket";

import DropZone         from "./components/DropZone";
import ProgressStepper  from "./components/ProgressStepper";
import ModelViewer      from "./components/ModelViewer";
import TaskCard         from "./components/TaskCard";
import SettingsPanel    from "./components/SettingsPanel";
import StatusBar        from "./components/StatusBar";

// ── Active task WebSocket bridge ───────────────────────────────────────────────
function ActiveTaskWatcher({ taskId }) {
  useTaskWebSocket(taskId);
  return null;
}

// ── Main layout ────────────────────────────────────────────────────────────────
export default function App() {
  const { tasks, activeTaskId, setTasks, setActive, getActive } = useTaskStore();
  const setModelUrl = useViewerStore((s) => s.setModelUrl);
  const [showSettings, setShowSettings] = useState(false);
  const [sidebarOpen,  setSidebarOpen]  = useState(true);

  const activeTask = getActive();

  // Load task history on mount
  useEffect(() => {
    fetch("/api/tasks?page=1&page_size=50")
      .then((r) => r.json())
      .then((data) => {
        if (data.tasks) setTasks(data.tasks.map(toFrontendTask));
      })
      .catch(() => {});
  }, []);

  // Update viewer when active task becomes done
  useEffect(() => {
    if (activeTask?.status === "done" && activeTask?.glbUrl) {
      setModelUrl(activeTask.glbUrl);
    }
  }, [activeTask?.status, activeTask?.glbUrl]);

  const handleTaskCreated = (taskId, cached) => {
    if (cached) {
      // Already done — load immediately
      const t = tasks.find((x) => x.id === taskId);
      if (t?.glbUrl) setModelUrl(t.glbUrl);
    }
  };

  const modelUrl = useViewerStore((s) => s.modelUrl);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
      <style>{`
        * { box-sizing: border-box; }
        @keyframes spin { to { transform: rotate(360deg) } }
      `}</style>

      {/* Top bar */}
      <StatusBar />

      <div style={{ flex: 1, display: "flex", overflow: "hidden" }}>
        {/* ── Left sidebar ──────────────────────────────────────────────── */}
        <aside style={{
          width: sidebarOpen ? 300 : 0, flexShrink: 0,
          background: "#0d0d14", borderRight: "1px solid #1a1a2e",
          overflow: "hidden", transition: "width .25s", display: "flex", flexDirection: "column",
        }}>
          <div style={{ padding: "16px 14px", overflowY: "auto", flex: 1, display: "flex", flexDirection: "column", gap: 16 }}>

            {/* Header */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div>
                <h1 style={{ fontSize: 15, fontWeight: 700, color: "#e2e8f0", letterSpacing: "-.3px" }}>
                  🧊 TRELLIS 3D
                </h1>
                <p style={{ fontSize: 11, color: "#475569", marginTop: 1 }}>Image → 3D model</p>
              </div>
              <button
                onClick={() => setShowSettings((v) => !v)}
                style={{
                  background: showSettings ? "#1e1a2e" : "none",
                  border: `1px solid ${showSettings ? "#4f46e5" : "#1a1a2e"}`,
                  borderRadius: 7, padding: 6, cursor: "pointer",
                  color: showSettings ? "#818cf8" : "#475569",
                }}
              >
                <Settings size={14} />
              </button>
            </div>

            {/* Settings or Upload */}
            {showSettings
              ? <SettingsPanel />
              : <DropZone onTaskCreated={handleTaskCreated} />
            }

            {/* Task history */}
            {tasks.length > 0 && (
              <div>
                <p style={{ fontSize: 11, color: "#334155", fontWeight: 500, marginBottom: 8, textTransform: "uppercase", letterSpacing: ".06em" }}>
                  History
                </p>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {tasks.map((t) => (
                    <TaskCard
                      key={t.id}
                      task={t}
                      isActive={t.id === activeTaskId}
                      onClick={() => {
                        if (t.glbUrl) setModelUrl(t.glbUrl);
                      }}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        </aside>

        {/* Sidebar toggle */}
        <button onClick={() => setSidebarOpen((v) => !v)} style={{
          position: "absolute", left: sidebarOpen ? 300 : 0, top: "50%",
          transform: "translateY(-50%)", zIndex: 20,
          background: "#0d0d14", border: "1px solid #1a1a2e",
          borderRadius: "0 6px 6px 0", padding: "8px 4px",
          cursor: "pointer", color: "#475569", transition: "left .25s",
        }}>
          {sidebarOpen ? <ChevronLeft size={13} /> : <ChevronRight size={13} />}
        </button>

        {/* ── Main area ─────────────────────────────────────────────────── */}
        <main style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", background: "#0a0a0f" }}>

          {/* Progress for active task */}
          {activeTask && activeTask.status !== "done" && (
            <div style={{ padding: "14px 20px", borderBottom: "1px solid #1a1a2e", background: "#0d0d14" }}>
              <ProgressStepper task={activeTask} />
            </div>
          )}

          {/* 3D Viewer */}
          <div style={{ flex: 1, padding: modelUrl ? 0 : 20, position: "relative" }}>
            {modelUrl ? (
              <ModelViewer taskId={activeTaskId} glbUrl={modelUrl} />
            ) : (
              <div style={{
                height: "100%", display: "flex", flexDirection: "column",
                alignItems: "center", justifyContent: "center", gap: 16,
              }}>
                <div style={{
                  width: 80, height: 80, borderRadius: 20,
                  background: "#111118", border: "1px solid #1e1e2e",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 36,
                }}>🧊</div>
                <p style={{ color: "#334155", fontSize: 14 }}>
                  Upload an image to generate a 3D model
                </p>
                <p style={{ color: "#1e2a3a", fontSize: 12 }}>
                  Supports JPG · PNG · WEBP — max 16 MB
                </p>
              </div>
            )}
          </div>
        </main>
      </div>

      {/* WebSocket listener for active task */}
      {activeTaskId && tasks.find((t) => t.id === activeTaskId && t.status !== "done" && t.status !== "failed") && (
        <ActiveTaskWatcher taskId={activeTaskId} />
      )}
    </div>
  );
}

function toFrontendTask(t) {
  return {
    id: t.id,
    status: t.status,
    stage: t.stage,
    progress: t.progress || 0,
    quality: t.quality,
    oomDegraded: t.oom_degraded,
    glbUrl: t.has_glb ? `/api/download/${t.id}/glb` : null,
    objUrl: t.has_obj ? `/api/download/${t.id}/obj` : null,
    thumbUrl: t.has_thumb ? `/api/download/${t.id}/thumbnail` : null,
    faceCount: t.face_count,
    genTime: t.gen_time,
    errorCode: t.error_code,
    errorMsg: t.error_msg,
  };
}
