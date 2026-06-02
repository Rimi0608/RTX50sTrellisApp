import React, { Suspense, useEffect, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls, useGLTF, Environment, Grid, Stats } from "@react-three/drei";
import * as THREE from "three";
import { RotateCw, Maximize2, Box, Eye, Download } from "lucide-react";
import { useViewerStore } from "../store/taskStore";

function Model({ url, wireframe, onStatsReady }) {
  const { scene } = useGLTF(url);
  const ref = useRef();

  useEffect(() => {
    if (!ref.current) return;
    // Auto-center and scale
    const box  = new THREE.Box3().setFromObject(ref.current);
    const size = box.getSize(new THREE.Vector3());
    const ctr  = box.getCenter(new THREE.Vector3());
    const maxS = Math.max(size.x, size.y, size.z);
    const scale = 2 / maxS;
    ref.current.scale.setScalar(scale);
    ref.current.position.sub(ctr.multiplyScalar(scale));

    // Collect stats
    let verts = 0, faces = 0;
    ref.current.traverse((child) => {
      if (child.isMesh && child.geometry) {
        const pos = child.geometry.attributes.position;
        if (pos) verts += pos.count;
        const idx = child.geometry.index;
        faces += idx ? idx.count / 3 : pos.count / 3;
      }
    });
    onStatsReady?.({ vertices: verts, faces: Math.round(faces) });
  }, [scene]);

  useEffect(() => {
    scene.traverse((child) => {
      if (child.isMesh) child.material.wireframe = wireframe;
    });
  }, [wireframe, scene]);

  return <primitive ref={ref} object={scene} />;
}

function CameraRig({ modelUrl }) {
  const { camera } = useThree();
  useEffect(() => {
    camera.position.set(0, 1.5, 3.5);
    camera.lookAt(0, 0, 0);
  }, [modelUrl]);
  return null;
}

function LoadFallback() {
  return (
    <mesh>
      <boxGeometry args={[0.8, 0.8, 0.8]} />
      <meshStandardMaterial color="#312e81" wireframe />
    </mesh>
  );
}

export default function ModelViewer({ taskId, glbUrl }) {
  const { wireframe, autoRotate, showStats, toggleWireframe, toggleAutoRotate, setStats, stats } =
    useViewerStore();
  const [fullscreen, setFullscreen] = useState(false);

  const handleStatsReady = (s) => setStats(s);

  const toolbar = [
    { icon: <RotateCw size={14} />, label: "Auto-rotate", action: toggleAutoRotate, active: autoRotate },
    { icon: <Box size={14} />,       label: "Wireframe",   action: toggleWireframe,   active: wireframe },
    { icon: <Maximize2 size={14} />, label: "Fullscreen",  action: () => setFullscreen((f) => !f) },
  ];

  const containerStyle = fullscreen
    ? { position: "fixed", inset: 0, zIndex: 999, background: "#0a0a0f", borderRadius: 0 }
    : { position: "relative", width: "100%", height: "100%", borderRadius: 16, overflow: "hidden" };

  return (
    <div style={containerStyle}>
      {/* Toolbar */}
      <div style={{
        position: "absolute", top: 12, right: 12, zIndex: 10,
        display: "flex", gap: 6,
      }}>
        {toolbar.map((btn) => (
          <button key={btn.label} onClick={btn.action} title={btn.label} style={{
            background: btn.active ? "#312e81" : "#1e1e2e",
            border: `1px solid ${btn.active ? "#6366f1" : "#2d2d3d"}`,
            borderRadius: 8, padding: "6px 8px", color: btn.active ? "#818cf8" : "#94a3b8",
            cursor: "pointer", display: "flex", alignItems: "center", gap: 4, fontSize: 12,
          }}>
            {btn.icon}
          </button>
        ))}
        <a
          href={glbUrl} download title="Download GLB"
          style={{
            background: "#1e2a1e", border: "1px solid #16a34a",
            borderRadius: 8, padding: "6px 8px", color: "#4ade80",
            display: "flex", alignItems: "center", gap: 4,
            fontSize: 12, textDecoration: "none",
          }}
        >
          <Download size={14} /> GLB
        </a>
      </div>

      {/* Stats overlay */}
      {stats && showStats && (
        <div style={{
          position: "absolute", bottom: 12, left: 12, zIndex: 10,
          background: "#0d0d14cc", backdropFilter: "blur(8px)",
          border: "1px solid #1e1e2e", borderRadius: 8,
          padding: "6px 10px", fontSize: 11, color: "#64748b",
          lineHeight: 1.7,
        }}>
          <p style={{ color: "#94a3b8" }}>▲ {stats.faces?.toLocaleString()} faces</p>
          <p>● {stats.vertices?.toLocaleString()} vertices</p>
        </div>
      )}

      {/* Three.js canvas */}
      <Canvas
        camera={{ position: [0, 1.5, 3.5], fov: 45 }}
        gl={{ antialias: true, preserveDrawingBuffer: true }}
        style={{ background: "linear-gradient(180deg, #0d0d18 0%, #111120 100%)" }}
      >
        <CameraRig modelUrl={glbUrl} />
        <ambientLight intensity={0.4} />
        <directionalLight position={[3, 5, 3]} intensity={1.2} castShadow />
        <directionalLight position={[-3, 2, -3]} intensity={0.4} />

        <Suspense fallback={<LoadFallback />}>
          <Model url={glbUrl} wireframe={wireframe} onStatsReady={handleStatsReady} />
          <Environment preset="city" />
        </Suspense>

        <OrbitControls
          autoRotate={autoRotate}
          autoRotateSpeed={1.5}
          enableDamping
          dampingFactor={0.05}
          minDistance={0.5}
          maxDistance={20}
        />

        <Grid
          position={[0, -1.05, 0]}
          cellSize={0.4}
          cellThickness={0.6}
          sectionSize={1.6}
          sectionThickness={1}
          fadeDistance={8}
          cellColor="#1e1e2e"
          sectionColor="#2d2d3d"
        />
      </Canvas>
    </div>
  );
}
