import { useEffect, useRef } from "react";
import { useTaskStore } from "../store/taskStore";

const WS_BASE = `ws://${window.location.host}`;

export function useTaskWebSocket(taskId) {
  const updateTask = useTaskStore((s) => s.updateTask);
  const wsRef = useRef(null);

  useEffect(() => {
    if (!taskId) return;

    const connect = () => {
      const ws = new WebSocket(`${WS_BASE}/ws/${taskId}`);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log(`[WS] connected for task ${taskId}`);
      };

      ws.onmessage = ({ data }) => {
        let evt;
        try { evt = JSON.parse(data); } catch { return; }

        switch (evt.type) {
          case "state_snapshot":
          case "progress":
            updateTask(taskId, {
              stage: evt.stage,
              progress: Math.max(0, evt.pct ?? 0),
              oomDegraded: evt.oom_degraded ?? false,
            });
            break;

          case "stage_start":
            updateTask(taskId, { stage: evt.stage, status: "running" });
            break;

          case "complete":
            updateTask(taskId, {
              status: "done",
              progress: 100,
              glbUrl: evt.glb_url,
              objUrl: evt.obj_url,
              thumbUrl: evt.thumb_url,
              faceCount: evt.face_count,
              genTime: evt.gen_time,
              oomDegraded: evt.oom_degraded,
            });
            ws.close();
            break;

          case "error":
            updateTask(taskId, {
              oomDegraded: true,
              stage: evt.stage,
            });
            break;

          case "fatal":
            updateTask(taskId, {
              status: "failed",
              errorCode: evt.code,
              errorMsg: evt.message,
            });
            ws.close();
            break;

          default:
            break;
        }
      };

      ws.onerror = (e) => console.error("[WS] error", e);
      ws.onclose = () => console.log(`[WS] closed for ${taskId}`);
    };

    connect();
    return () => wsRef.current?.close();
  }, [taskId]);
}
