// Reel and scene shapes (docs/contracts.md sections 1 to 3). Source of truth: worker/models.py.
// Safe to import from client components (no secrets here).

export type SceneType = "real_clip" | "photo_zoom" | "ai_shot";
export type Zoom = "in" | "out" | "pan_left" | "pan_right";

export interface Scene {
  id: string;
  type: SceneType;
  source: {
    asset_id?: string | null;
    start_s?: number | null;
    end_s?: number | null;
    zoom?: Zoom;
    ai_prompt?: string | null;
    ai_still_asset_id?: string | null;
    ai_clip_asset_id?: string | null;
    ai_use_still?: boolean;
  };
  text: { content: string; position: "top" | "center" | "bottom"; size: "s" | "m" | "l" };
  voice: { line?: string | null; audio_asset_id?: string | null; audio_duration_s?: number | null };
  duration_s: number;
  transition: "cut" | "fade";
  render: { asset_id?: string | null; hash?: string | null; status: "pending" | "rendering" | "ready" | "failed"; error?: string | null };
}

export interface ReelSpec {
  id?: string;
  shop_id?: string;
  title?: string;
  idea_id?: string | null;
  festival_id?: string | null;
  template_id?: string | null;
  language?: string;
  format?: { width: number; height: number; fps: number };
  voice?: { speaker?: string | null; pace: number };
  music?: { track?: string | null; volume: number };
  text_style?: string;
  version?: number;
  scenes: Scene[];
}

export interface SceneChange { field: string; value: string | number | boolean }
export interface SmartEditPatch {
  scene_id: string;
  changes: SceneChange[];
  needs_owner_confirmation: boolean;
  cost_estimate_inr: number;
  explanation: string;
}

export const DEMO_EDIT_FIELDS = new Set([
  "text.content", "text.size", "text.position", "voice.line", "duration_s", "source.ai_prompt", "source.ai_use_still",
]);

export const MAX_AI_SHOTS = 2;
export const MAX_SCENES = 8;

export const FIELD_LABEL: Record<string, string> = {
  "text.content": "Text",
  "text.size": "Text ka size",
  "text.position": "Text ki jagah",
  "voice.line": "Awaaz (voice line)",
  duration_s: "Lambai (seconds)",
  "source.ai_prompt": "AI scene ka description",
  "source.ai_use_still": "AI scene: sirf photo",
};

export const TYPE_LABEL: Record<SceneType, string> = {
  real_clip: "Video clip",
  photo_zoom: "Photo",
  ai_shot: "AI scene",
};

export function finalDuration(s: Scene): number {
  const v = s.voice?.audio_duration_s || 0;
  return Math.max(s.duration_s, v ? v + 0.4 : 0);
}

export function newScene(id: string, type: SceneType, assetId?: string): Scene {
  return {
    id, type,
    source: type === "ai_shot"
      ? { ai_prompt: "warm festive lights in a cosy shop corner, soft bokeh", zoom: "in", ai_use_still: false }
      : type === "real_clip" ? { asset_id: assetId, start_s: 0, end_s: 3, zoom: "in" } : { asset_id: assetId, zoom: "in" },
    text: { content: "", position: "center", size: "m" },
    voice: { line: null },
    duration_s: 3,
    transition: "cut",
    render: { status: "pending" },
  };
}

export function nextSceneId(spec: ReelSpec): string {
  let n = spec.scenes.length + 1;
  const ids = new Set(spec.scenes.map((s) => s.id));
  while (ids.has(`s${n}`)) n++;
  return `s${n}`;
}

/** Port of worker/models.py apply_patch: one scene, allowed fields only; clears voice/AI files that must be remade. */
export function applyPatch(spec: ReelSpec, patch: SmartEditPatch): ReelSpec {
  const next: ReelSpec = structuredClone(spec);
  const scene = next.scenes.find((s) => s.id === patch.scene_id);
  if (!scene) throw new Error(`scene ${patch.scene_id} not found`);
  for (const ch of patch.changes) {
    if (!DEMO_EDIT_FIELDS.has(ch.field)) throw new Error(`field not allowed: ${ch.field}`);
    const parts = ch.field.split(".");
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    let obj: any = scene;
    for (const p of parts.slice(0, -1)) obj = obj[p];
    obj[parts[parts.length - 1]] = ch.value;
    if (ch.field === "voice.line") {
      scene.voice.audio_asset_id = null;
      scene.voice.audio_duration_s = null;
    }
    if (ch.field === "source.ai_prompt") {
      scene.source.ai_still_asset_id = null;
      scene.source.ai_clip_asset_id = null;
    }
  }
  next.version = (next.version || 1) + 1;
  return next;
}

/** Light checks before saving an edited spec from the app. Returns an error message or null. */
export function validateSpec(spec: ReelSpec): string | null {
  if (!Array.isArray(spec.scenes)) return "scenes missing";
  if (spec.scenes.length > MAX_SCENES) return `Zyada se zyada ${MAX_SCENES} scenes`;
  if (spec.scenes.filter((s) => s.type === "ai_shot").length > MAX_AI_SHOTS) return "Ek reel mein zyada se zyada 2 AI scenes";
  const ids = new Set<string>();
  for (const s of spec.scenes) {
    if (ids.has(s.id)) return `duplicate scene id ${s.id}`;
    ids.add(s.id);
    if (!["real_clip", "photo_zoom", "ai_shot"].includes(s.type)) return `bad scene type ${s.type}`;
    if (s.type !== "ai_shot" && !s.source?.asset_id) return `Scene ${s.id}: photo ya video chunein`;
    if (s.type === "ai_shot" && !s.source?.ai_prompt) return `Scene ${s.id}: AI scene ka description likhein`;
    if (!(s.duration_s >= 1 && s.duration_s <= 15)) return `Scene ${s.id}: lambai 1 se 15 second`;
  }
  return null;
}
