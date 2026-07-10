import React, { useCallback, useState } from "react";
import { Upload, ImageIcon, AlertCircle, X } from "lucide-react";
import { useSettingsStore, useTaskStore } from "../store/taskStore";

const ACCEPT = ["image/jpeg", "image/png", "image/webp"];
const MAX_MB  = 16;
const MAX_FILES = 4;

export default function DropZone({ onTaskCreated }) {
  const [dragging, setDragging]   = useState(false);
  const [files,    setFiles]      = useState([]);
  const [previews, setPreviews]   = useState([]);
  const [error,    setError]      = useState(null);
  const [loading,  setLoading]    = useState(false);

  const { quality, seed, texturePrompt, textureResolution, ssSteps, ssCfg, slatSteps, slatCfg, multiImageMode } = useSettingsStore();
  const addTask = useTaskStore((s) => s.addTask);
  const setActive = useTaskStore((s) => s.setActive);

  const validate = (f) => {
    if (!ACCEPT.includes(f.type)) return `File type not allowed: ${f.type}`;
    if (f.size > MAX_MB * 1024 * 1024) return `File too large (max ${MAX_MB} MB)`;
    return null;
  };

  const loadFiles = (newFiles) => {
    const validFiles = [];
    const validPreviews = [];
    let err = null;

    if (files.length + newFiles.length > MAX_FILES) {
      setError(`Maximum ${MAX_FILES} reference images allowed.`);
      return;
    }

    for (let f of newFiles) {
      err = validate(f);
      if (err) break;
      validFiles.push(f);
    }
    
    if (err) { setError(err); return; }
    setError(null);

    Promise.all(validFiles.map(f => new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = (e) => resolve(e.target.result);
      reader.readAsDataURL(f);
    }))).then(res => {
      setFiles(prev => [...prev, ...validFiles]);
      setPreviews(prev => [...prev, ...res]);
    });
  };

  const onDrop = useCallback((e) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) {
      loadFiles(Array.from(e.dataTransfer.files));
    }
  }, [files]);

  const onInputChange = (e) => {
    if (e.target.files?.length) {
      loadFiles(Array.from(e.target.files));
    }
    e.target.value = '';
  };

  const removeFile = (idx) => {
    setFiles(prev => prev.filter((_, i) => i !== idx));
    setPreviews(prev => prev.filter((_, i) => i !== idx));
  };

  const submit = async () => {
    if (files.length === 0) return;
    setLoading(true);
    setError(null);

    const fd = new FormData();
    files.forEach(f => fd.append("files", f));
    fd.append("quality", quality || "normal");
    fd.append("seed", String(seed ?? 42));
    
    // Always send texture_resolution (backend has default but be explicit)
    fd.append("texture_resolution", String(textureResolution ?? 1024));
    if (texturePrompt) {
      fd.append("texture_prompt", texturePrompt);
    }

    fd.append("ss_steps", String(ssSteps ?? 12));
    fd.append("ss_cfg", String(ssCfg ?? 7.5));
    fd.append("slat_steps", String(slatSteps ?? 12));
    fd.append("slat_cfg", String(slatCfg ?? 3.0));
    fd.append("multi_image_mode", multiImageMode || "stochastic");

    try {
      const res = await fetch("/api/generate", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail?.message || data.detail || "Upload failed");

      const newTask = {
        id: data.task_id,
        status: data.cached ? "done" : "queued",
        progress: 0,
        stage: null,
        quality: quality,
        cached: data.cached,
        fileName: files[0].name + (files.length > 1 ? ` (+${files.length-1})` : ''),
        previewUrl: previews[0],
      };
      addTask(newTask);
      setActive(data.task_id);
      onTaskCreated?.(data.task_id, data.cached);

      setFiles([]);
      setPreviews([]);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {/* Thumbnails Row */}
      {previews.length > 0 && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
          {previews.map((p, i) => (
            <div key={i} style={{ position: "relative", width: 80, height: 80, borderRadius: 8, background: "#1a1a2e", border: i === 0 ? "2px solid #6366f1" : "1px solid #2d2d3d", overflow: "hidden" }}>
              <img src={p} alt={`preview ${i}`} style={{ width: "100%", height: "100%", objectFit: "contain" }} />
              <button onClick={() => removeFile(i)} style={{ position: "absolute", top: 2, right: 2, background: "rgba(0,0,0,0.6)", border: "none", color: "#fff", borderRadius: "50%", padding: 2, cursor: "pointer" }}>
                <X size={12} />
              </button>
              {i === 0 && <span style={{ position: "absolute", bottom: 0, left: 0, width: "100%", background: "rgba(99,102,241,0.9)", color: "#fff", fontSize: 9, textAlign: "center", padding: "2px 0" }}>Front</span>}
            </div>
          ))}
          {previews.length < MAX_FILES && (
            <label style={{ width: 80, height: 80, borderRadius: 8, border: "1px dashed #4f46e5", display: "flex", alignItems: "center", justifyContent: "center", cursor: "pointer", background: "#13131a", color: "#818cf8" }}>
              <Upload size={20} />
              <input type="file" multiple accept={ACCEPT.join(",")} onChange={onInputChange} style={{ display: "none" }} />
            </label>
          )}
        </div>
      )}

      {/* Main Drop Area */}
      {previews.length === 0 && (
        <label
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          style={{
            border: `2px dashed ${dragging ? "#818cf8" : "#2d2d3d"}`,
            borderRadius: 16,
            background: dragging ? "#1e1e2e" : "#111118",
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
            multiple
            accept={ACCEPT.join(",")}
            onChange={onInputChange}
            style={{ position: "absolute", inset: 0, opacity: 0, cursor: "pointer" }}
          />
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
            {dragging ? "Drop it!" : "Drop Front/Side images"}
          </p>
          <p style={{ fontSize: 12, color: "#64748b", marginTop: 4 }}>
            Up to {MAX_FILES} views (PNG, JPG, WEBP)
          </p>
        </label>
      )}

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
      {files.length > 0 && !loading && (
        <button onClick={submit} style={{
          background: "linear-gradient(135deg, #4f46e5, #6366f1)",
          border: "none", borderRadius: 10, padding: "12px 0",
          color: "#fff", fontWeight: 600, fontSize: 15, cursor: "pointer",
          transition: "opacity .15s",
        }}
          onMouseOver={(e) => e.target.style.opacity = ".85"}
          onMouseOut={(e) => e.target.style.opacity = "1"}
        >
          Generate 3D Model ({files.length} views) →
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
