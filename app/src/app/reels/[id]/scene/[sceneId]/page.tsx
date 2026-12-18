"use client";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, media } from "@/lib/client";
import { FIELD_LABEL, TYPE_LABEL, type ReelSpec, type Scene, type SmartEditPatch } from "@/lib/reel";
import { SpeakButton } from "@/components/SpeakButton";
import { Button, Card, ErrorBox, Page, Spinner } from "@/components/ui";

const SIZE = { s: "Chhota", m: "Beech ka", l: "Bada" } as const;
const POS = { top: "Upar", center: "Beech", bottom: "Neeche" } as const;

export default function SceneEditor() {
  const { id, sceneId } = useParams<{ id: string; sceneId: string }>();
  const router = useRouter();
  const [spec, setSpec] = useState<ReelSpec | null>(null);
  const [scene, setScene] = useState<Scene | null>(null);
  const [instruction, setInstruction] = useState("");
  const [patch, setPatch] = useState<SmartEditPatch | null>(null);
  const [confirmPrice, setConfirmPrice] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await api<{ reel: { spec: ReelSpec }; jobs: unknown[] }>(`/api/reels/${id}`);
    setSpec(r.reel.spec);
    setScene(r.reel.spec.scenes.find((s) => s.id === sceneId) ?? null);
    setLocked(r.jobs.length > 0);
  }, [id, sceneId]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);

  async function run(label: string, fn: () => Promise<unknown>) {
    setBusy(label);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
    setBusy(null);
  }

  if (!spec || !scene) {
    return <Page title="Scene" back={`/reels/${id}`}><ErrorBox error={error} />{!error && <Spinner />}</Page>;
  }
  const original = spec.scenes.find((s) => s.id === sceneId)!;
  const dirty = JSON.stringify(original) !== JSON.stringify(scene);
  const set = (fn: (s: Scene) => void) => {
    const next = structuredClone(scene);
    fn(next);
    setScene(next);
  };

  async function saveFields(render: boolean) {
    const next = structuredClone(scene!);
    if (next.voice.line !== original.voice.line) { next.voice.audio_asset_id = null; next.voice.audio_duration_s = null; }
    if (next.source.ai_prompt !== original.source.ai_prompt) { next.source.ai_still_asset_id = null; next.source.ai_clip_asset_id = null; }
    const scenes = spec!.scenes.map((s) => (s.id === sceneId ? next : s));
    await api(`/api/reels/${id}`, { method: "PUT", body: { spec: { ...spec, scenes }, base_version: spec!.version ?? 1 } });
    if (render) await api(`/api/reels/${id}/render`, { body: {} });
    router.push(`/reels/${id}`);
  }

  async function ask() {
    setPatch(null);
    setConfirmPrice(false);
    const r = await api<{ patch: SmartEditPatch }>(`/api/reels/${id}/smart-edit`, { body: { scene_id: sceneId, instruction } });
    setPatch(r.patch);
  }

  async function apply() {
    await api(`/api/reels/${id}/apply`, { body: { patch, confirmed: confirmPrice, render: true } });
    router.push(`/reels/${id}`);
  }

  const showValue = (field: string, v: unknown) =>
    field === "text.size" ? SIZE[v as keyof typeof SIZE] ?? v : field === "text.position" ? POS[v as keyof typeof POS] ?? v
      : field === "source.ai_use_still" ? (v ? "Haan" : "Nahi") : String(v);

  return (
    <Page title={`Scene ${spec.scenes.indexOf(original) + 1}: ${TYPE_LABEL[scene.type]}`} back={`/reels/${id}`}>
      {locked && <ErrorBox error="Reel par kaam chal raha hai. Khatam hone ke baad badlein." />}

      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">✨ Bol kar ya likh kar badlein</div>
        <div className="flex gap-2">
          <textarea className="field min-h-14 flex-1" rows={2} value={instruction} onChange={(e) => setInstruction(e.target.value)}
            placeholder="Jaise: text bada karo, ya: bolo 'aaj hi aaiye'" />
          <SpeakButton onText={setInstruction} />
        </div>
        <Button big disabled={!instruction.trim() || locked} busy={busy === "ask"} onClick={() => run("ask", ask)}>Kya badlega? Dikhao</Button>
        {patch && (
          <div className="flex flex-col gap-2 rounded-2xl bg-surface-2 p-3">
            <p className="font-semibold">{patch.explanation}</p>
            {patch.changes.map((c) => (
              <div key={c.field} className="flex flex-col rounded-xl bg-surface p-2">
                <span className="text-sm text-muted">{FIELD_LABEL[c.field] ?? c.field}</span>
                <span>{showValue(c.field, c.value)}</span>
              </div>
            ))}
            {!!patch.changes.length && (
              <>
                <p className="text-sm">{patch.cost_estimate_inr > 0 ? `Kharcha: lagbhag ₹${patch.cost_estimate_inr}` : "Kharcha: ₹0 (sirf ye scene dobara banega)"}</p>
                {patch.needs_owner_confirmation && (
                  <label className="flex items-start gap-2 rounded-xl bg-warn/10 p-2 text-warn">
                    <input type="checkbox" className="mt-1 h-5 w-5" checked={confirmPrice} onChange={(e) => setConfirmPrice(e.target.checked)} />
                    Isme price ya offer hai. Haan, ye sahi hai aur main confirm karti hoon.
                  </label>
                )}
                <Button big disabled={locked || (patch.needs_owner_confirmation && !confirmPrice)} busy={busy === "apply"} onClick={() => run("apply", apply)}>
                  ✅ Haan, badlo
                </Button>
              </>
            )}
          </div>
        )}
      </Card>

      <Card className="flex flex-col gap-4">
        <div className="text-lg font-bold">Khud badlein</div>
        <label className="flex flex-col gap-1">Screen par text
          <input className="field" maxLength={60} value={scene.text.content} onChange={(e) => set((s) => { s.text.content = e.target.value; })} />
        </label>
        <Segmented label="Text ka size" value={scene.text.size} options={SIZE} onChange={(v) => set((s) => { s.text.size = v; })} />
        <Segmented label="Text ki jagah" value={scene.text.position} options={POS} onChange={(v) => set((s) => { s.text.position = v; })} />
        <label className="flex flex-col gap-1">Awaaz (voice line), khaali = bina awaaz
          <textarea className="field" rows={2} maxLength={150} value={scene.voice.line ?? ""} onChange={(e) => set((s) => { s.voice.line = e.target.value || null; })} />
        </label>
        {!!scene.voice.line && (
          <div className="flex items-center gap-2">
            <Button variant="secondary" busy={busy === "tts"} onClick={() => run("tts", async () => {
              const r = await api<{ audio_asset_id: string }>("/api/tts", { body: { text: scene.voice.line } });
              setPreview(r.audio_asset_id);
            })}>🔊 Suno</Button>
            {preview && <audio src={media(preview)} autoPlay controls className="h-10 flex-1" />}
          </div>
        )}
        <label className="flex flex-col gap-1">Lambai: {scene.duration_s}s
          <input type="range" min={2} max={8} step={0.5} value={scene.duration_s} onChange={(e) => set((s) => { s.duration_s = Number(e.target.value); })} />
        </label>
        {scene.type === "real_clip" && (
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1">Shuru (s)
              <input className="field" type="number" min={0} step={0.5} value={scene.source.start_s ?? 0} onChange={(e) => set((s) => { s.source.start_s = Number(e.target.value); })} />
            </label>
            <label className="flex flex-col gap-1">Khatam (s)
              <input className="field" type="number" min={0} step={0.5} value={scene.source.end_s ?? 3} onChange={(e) => set((s) => { s.source.end_s = Number(e.target.value); })} />
            </label>
          </div>
        )}
        {scene.type === "photo_zoom" && (
          <Segmented label="Camera" value={scene.source.zoom ?? "in"} options={{ in: "Paas", out: "Door", pan_left: "← Left", pan_right: "Right →" }}
            onChange={(v) => set((s) => { s.source.zoom = v; })} />
        )}
        {scene.type === "ai_shot" && (
          <label className="flex flex-col gap-1">AI scene mein kya dikhe (product nahi)
            <textarea className="field" rows={3} maxLength={300} value={scene.source.ai_prompt ?? ""} onChange={(e) => set((s) => { s.source.ai_prompt = e.target.value; })} />
            {scene.source.ai_prompt !== original.source.ai_prompt && <span className="text-sm text-warn">Naya AI photo aur video banega (~₹21)</span>}
          </label>
        )}
        <Segmented label="Pichle scene se" value={scene.transition} options={{ cut: "Seedha", fade: "Fade" }} onChange={(v) => set((s) => { s.transition = v; })} />
        <div className="grid grid-cols-2 gap-2">
          <Button big disabled={!dirty || locked} busy={busy === "saveR"} onClick={() => run("saveR", () => saveFields(true))}>Save + reel banao</Button>
          <Button big variant="secondary" disabled={!dirty || locked} busy={busy === "save"} onClick={() => run("save", () => saveFields(false))}>Sirf save</Button>
        </div>
      </Card>
      <ErrorBox error={error} onClose={() => setError(null)} />
    </Page>
  );
}

function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: Record<T, string>; onChange: (v: T) => void }) {
  return (
    <div className="flex flex-col gap-1">
      <span>{label}</span>
      <div className="flex rounded-2xl border border-line p-1">
        {(Object.keys(options) as T[]).map((k) => (
          <button key={k} type="button" onClick={() => onChange(k)}
            className={`min-h-10 flex-1 rounded-xl px-2 text-sm font-semibold ${value === k ? "bg-brand text-white" : "text-ink"}`}>{options[k]}</button>
        ))}
      </div>
    </div>
  );
}
