import { create } from "zustand";

export const useTaskStore = create((set, get) => ({
  tasks: [],
  activeTaskId: null,

  setTasks: (tasks) => set({ tasks }),

  addTask: (task) =>
    set((s) => ({
      tasks: [task, ...s.tasks.filter((t) => t.id !== task.id)],
    })),

  updateTask: (id, patch) =>
    set((s) => ({
      tasks: s.tasks.map((t) => (t.id === id ? { ...t, ...patch } : t)),
    })),

  setActive: (id) => set({ activeTaskId: id }),

  getActive: () => {
    const { tasks, activeTaskId } = get();
    return tasks.find((t) => t.id === activeTaskId) || null;
  },
}));

export const useSettingsStore = create((set) => ({
  lowVramMode: false,
  quality: "normal",      // draft | normal | high | ultra | expert
  exportGlb: true,
  exportObj: true,
  seed: 42,
  texturePrompt: "",
  textureResolution: 1024,
  ssSteps: 12,
  ssCfg: 7.5,
  slatSteps: 12,
  slatCfg: 3.0,
  multiImageMode: "stochastic",

  setSettings: (patch) => set((s) => ({ ...s, ...patch })),
}));

export const useViewerStore = create((set) => ({
  modelUrl: null,
  wireframe: false,
  autoRotate: false,
  showStats: true,
  stats: null,

  setModelUrl: (url) => set({ modelUrl: url }),
  toggleWireframe: () => set((s) => ({ wireframe: !s.wireframe })),
  toggleAutoRotate: () => set((s) => ({ autoRotate: !s.autoRotate })),
  setStats: (stats) => set({ stats }),
}));
