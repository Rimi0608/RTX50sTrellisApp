import React, { useCallback, useState } from "react";
import { Upload, ImageIcon, AlertCircle } from "lucide-react";
import { useSettingsStore, useTaskStore } from "../store/taskStore";

const ACCEPT = ["image/jpeg", "image/png", "image/webp"];
const MAX_MB  = 16;

export default function DropZone({ onTaskCreated }) {
  const [dragging, setDragging]   = useState(false);
  const [preview,  setPreview]    = useState(null);
  const [file,     setFile]       = useState(null);
  const [error,    setError]      = useState(null);
  const [loading,  setLoading]    = useState(false);

  const { quality, seed, lowVramMode, texturePrompt, textureResolution } = useSettingsStore();
  const addTask = useTaskStore((s) => s.addTask);
  const setActive = useTaskStore((s) => s.setActive);

  const validate = (f) => {
    if (!ACCEPT.includes(f.type))
      return `File type not allowed: ${f.type}`;
    if (f.size > MAX_MB * 1024 * 1024)
      return `File too large (max ${MAX_MB} MB)`;
    return null;
  };

  const loadFile = (f) => {
    const err = validate(f);
    if (err) { setError(err); return; }
    setError(null);
    setFile(f);
    const reader = new FileReader();
    reader.onload = (e) => setPreview(e.target.result);
    reader.readAsDataURL(f);
  };

  const onDrop = useCallback((e) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f) loadFile(f);
  }, []);

  const onInputChange = (e) => {
    const f = e.target.files[0];
    if (f) loadFile(f);
  };

  const submit = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);

    const fd = new FormData();
    fd.append("file", file);
    fd.append("quality", lowVramMode ? "draft" : quality);
    fd.append("seed", seed);
    if (texturePrompt) {
      fd.append("texture_prompt", texturePrompt);
      fd.append("texture_resolution", textureResolution);
    }

    try {
      const res = await fetch("/api/generate", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail?.message || data.detail || "Upload failed");

      const newTask = {
        id: data.task_id,
        status: data.cached ? "done" : "queued",
        progress: 0,
        stage: null,
        quality: lowVramMode ? "draft" : quality,
        cached: data.cached,
        fileName: file.name,
        previewUrl: preview,
      };
      addTask(newTask);
      setActive(data.task_id);
      onTaskCreated?.(data.task_id, data.cached);

      // Reset
      setFile(null);
      setPreview(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {/* Drop area */}
      <label
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        style={{
          border: `2px dashed ${dragging ? "#818cf8" : preview ? "#4f46e5" : "#2d2d3d"}`,
          borderRadius: 16,
          background: dragging ? "#1e1e2e" : preview ? "#13131a" : "#111118",
          cursor: "pointer",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          minHeight: 220,
          position: "relative",
          overflow: "hidden",
          transition: "all .2s",
        }}
      >
        <input
          type="file"
          accept={ACCEPT.join(",")}
          onChange={onInputChange}
          style={{ position: "absolute", inset: 0, opacity: 0, cursor: "pointer" }}
        />

        {preview ? (
          <>
            <img
              src={preview}
              alt="preview"
              style={{
                maxHeight: 180, maxWidth: "100%", borderRadius: 8,
                objectFit: "contain", filter: "drop-shadow(0 4px 24px #0008)"
              }}
            />
            <p style={{ marginTop: 10, fontSize: 12, color: "#6366f1" }}>
              {file?.name} — click to change
            </p>
          </>
        ) : (
          <>
            <div style={{
              width: 56, height: 56, borderRadius: 14,
              background: "#1e1e2e", display: "flex",
              alignItems: "center", justifyContent: "center", marginBottom: 12,
            }}>
              {dragging
                ? <ImageIcon size={26} color="#818cf8" />
                : <Upload size={26} color="#4f46e5" />}
            </div>
            <p style={{ fontWeight: 500, color: "#e2e8f0", fontSize: 15 }}>
              {dragging ? "Drop it!" : "Drop image here"}
            </p>
            <p style={{ fontSize: 12, color: "#64748b", marginTop: 4 }}>
              PNG · JPG · WEBP · max {MAX_MB} MB
            </p>
          </>
        )}
      </label>

      {/* Error */}
      {error && (
        <div style={{
          display: "flex", gap: 8, alignItems: "center",
          background: "#1f1215", border: "1px solid #7f1d1d",
          borderRadius: 8, padding: "10px 12px",
        }}>
          <AlertCircle size={14} color="#f87171" />
          <span style={{ fontSize: 13, color: "#f87171" }}>{error}</span>
        </div>
      )}

      {/* Submit */}
      {file && !loading && (
        <button onClick={submit} style={{
          background: "linear-gradient(135deg, #4f46e5, #6366f1)",
          border: "none", borderRadius: 10, padding: "12px 0",
          color: "#fff", fontWeight: 600, fontSize: 15, cursor: "pointer",
          transition: "opacity .15s",
        }}
          onMouseOver={(e) => e.target.style.opacity = ".85"}
          onMouseOut={(e) => e.target.style.opacity = "1"}
        >
          Generate 3D Model →
        </button>
      )}

      {loading && (
        <div style={{
          background: "#1e1e2e", borderRadius: 10, padding: "12px 0",
          color: "#818cf8", fontWeight: 500, fontSize: 14, textAlign: "center",
        }}>
          Uploading…
        </div>
      )}
    </div>
  );
}
