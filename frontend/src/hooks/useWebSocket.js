import { useEffect, useRef } from "react";
import { useTaskStore } from "../store/taskStore";

const WS_PROTO = window.location.protocol === "https:" ? "wss:" : "ws:";
const WS_BASE = `${WS_PROTO}//${window.location.host}`;

export function useTaskWebSocket(taskId) {
  const updateTask = useTaskStore((s) => s.updateTask);
  const wsRef = useRef(null);
  const reconnectRef = useRef(null);

  useEffect(() => {
    if (!taskId) return;
    let closed = false;

    const connect = () => {
      if (closed) return;
      // The router is mounted at /api, so WebSocket is at /api/ws/{task_id}
      const ws = new WebSocket(`${WS_BASE}/api/ws/${taskId}`);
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
              progress: Math.max(0, evt.pct ?? evt.progress ?? 0),
              status: "running",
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
      ws.onclose = () => {
        console.log(`[WS] closed for ${taskId}`);
        // Auto-reconnect after 2s if not intentionally closed
        if (!closed) {
          reconnectRef.current = setTimeout(connect, 2000);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(reconnectRef.current);
      wsRef.current?.close();
    };
  }, [taskId]);
}
