"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, jobErrorText, media, shareMedia, useJob, type Job } from "@/lib/client";
import { finalDuration, MAX_AI_SHOTS, MAX_SCENES, newScene, nextSceneId, TYPE_LABEL, type ReelSpec, type Scene, type SceneType } from "@/lib/reel";
import { Button, Card, Chip, Empty, ErrorBox, JobStatus, Page, Spinner } from "@/components/ui";

interface Reel {
  id: string; title: string | null; status: string; final_asset_id: string | null; posted_at: string | null;
  redos_used: number; spec: ReelSpec;
}
interface ReelResponse { reel: Reel; jobs: Job[]; can_undo: boolean; last_failed: { error: string; type: string } | null; free_redos: number }

export default function ReelPage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<ReelResponse | null>(null);
  const [assets, setAssets] = useState<{ id: string; kind: "photo" | "video"; duration_s?: number | null }[]>([]);
  const [jobId, setJobId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<SceneType | null>(null);
  const [paidAsk, setPaidAsk] = useState<{ msg: string; sceneId: string } | null>(null);

  const load = useCallback(async () => {
    const [r, a] = await Promise.all([
      api<ReelResponse>(`/api/reels/${id}`),
      api<{ assets: { id: string; kind: "photo" | "video"; duration_s?: number | null }[] }>("/api/assets?kind=photo,video"),
    ]);
    setData(r);
    setAssets(a.assets);
    setJobId(r.jobs[0]?.id ?? null);
  }, [id]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);
  const job = useJob(jobId, () => load());
  const running = !!data?.jobs.length || job?.status === "queued" || job?.status === "running";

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

  async function saveScenes(scenes: Scene[]) {
    if (!data) return;
    const spec = { ...data.reel.spec, scenes };
    await api(`/api/reels/${id}`, { method: "PUT", body: { spec, base_version: data.reel.spec.version ?? 1 } });
    await load();
  }

  async function queue(url: string, body: Record<string, unknown>) {
    const r = await api<{ job?: Job }>(url, { body });
    if (r.job) {
      setJobId(r.job.id);
      setData((d) => (d ? { ...d, jobs: [r.job!] } : d));
    }
    await load();
  }

  if (!data) return <Page title="Reel" back="/"><ErrorBox error={error} />{!error && <Spinner />}</Page>;
  const { reel } = data;
  const scenes = reel.spec.scenes || [];
  const total = scenes.reduce((a, s) => a + finalDuration(s), 0);
  const aiCount = scenes.filter((s) => s.type === "ai_shot").length;
  const stale = scenes.some((s) => s.render?.status !== "ready") || !reel.final_asset_id;
  const move = (i: number, d: -1 | 1) => {
    const next = [...scenes];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    return run(`move${i}`, () => saveScenes(next));
  };

  return (
    <Page title={reel.title || reel.spec.title || "Reel"} back="/">
      <JobStatus job={job} hint={job?.type === "reel_render" ? "Scenes jod rahe hain. AI video ho to 1 se 2 minute" : undefined} />
      {!running && data.last_failed && reel.status === "failed" && <ErrorBox error={jobErrorText(data.last_failed.error)} />}
      <ErrorBox error={error} onClose={() => setError(null)} />

      {reel.final_asset_id && (
        <Card className="flex flex-col gap-3">
          <video key={reel.final_asset_id} src={media(reel.final_asset_id)} controls playsInline className="mx-auto max-h-[70vh] rounded-2xl bg-black" />
          {stale && <p className="text-sm text-warn">Kuch scenes badle hain. Nayi reel ke liye “Reel banao” dabayein.</p>}
          <Button big busy={busy === "share"} onClick={() => run("share", () => shareMedia(reel.final_asset_id!, "reel.mp4"))}>📤 Share karein</Button>
          <div className="grid grid-cols-2 gap-2">
            <a className="inline-flex min-h-11 items-center justify-center rounded-2xl border border-line bg-surface-2 font-semibold" href={`${media(reel.final_asset_id)}?download=reel.mp4`}>Download</a>
            <Button variant={reel.posted_at ? "secondary" : "primary"} onClick={() => run("posted", () => api(`/api/reels/${id}`, { method: "PATCH", body: { posted: !reel.posted_at } }).then(load))}>
              {reel.posted_at ? "✓ Post ho gayi" : "Post kar di?"}
            </Button>
          </div>
        </Card>
      )}

      <div className="flex items-center justify-between">
        <h2 className="text-lg font-bold">Scenes ({scenes.length}) · {total.toFixed(0)}s</h2>
        {data.can_undo && <Button variant="ghost" disabled={running} busy={busy === "undo"} onClick={() => run("undo", () => api(`/api/reels/${id}/undo`, { body: {} }).then(load))}>↶ Undo</Button>}
      </div>

      {!scenes.length && !running && <Empty>Abhi koi scene nahi. Neeche se jodein.</Empty>}
      {scenes.map((s, i) => (
        <SceneCard key={s.id} reelId={id} scene={s} index={i} count={scenes.length} disabled={running} busy={busy}
          onMove={(d) => move(i, d)}
          onDelete={() => run(`del${s.id}`, () => saveScenes(scenes.filter((x) => x.id !== s.id)))}
          onStill={(redo) => run(`still${s.id}`, async () => {
            try {
              await queue(`/api/reels/${id}/ai-still`, { scene_id: s.id, redo });
            } catch (e) {
              if (e instanceof ApiError && e.status === 402) setPaidAsk({ msg: e.message, sceneId: s.id });
              else throw e;
            }
          })}
          onRenderScene={(useStill) => run(`r${s.id}`, () => queue(`/api/reels/${id}/render`, { scene_id: s.id, ai_use_still: useStill }))}
        />
      ))}
      {paidAsk && (
        <Card className="flex flex-col gap-2">
          <p>{paidAsk.msg}</p>
          <div className="grid grid-cols-2 gap-2">
            <Button onClick={() => { const sid = paidAsk.sceneId; setPaidAsk(null); run(`still${sid}`, () => queue(`/api/reels/${id}/ai-still`, { scene_id: sid, redo: true, pay_ok: true })); }}>Haan, banao</Button>
            <Button variant="secondary" onClick={() => setPaidAsk(null)}>Rehne do</Button>
          </div>
        </Card>
      )}

      {scenes.length < MAX_SCENES && !running && (
        <Card className="flex flex-col gap-2">
          <div className="font-semibold">Scene jodein</div>
          <div className="grid grid-cols-3 gap-2">
            <Button variant="secondary" onClick={() => setAdding("photo_zoom")} disabled={!assets.some((a) => a.kind === "photo")}>📷 Photo</Button>
            <Button variant="secondary" onClick={() => setAdding("real_clip")} disabled={!assets.some((a) => a.kind === "video")}>🎥 Video</Button>
            <Button variant="secondary" disabled={aiCount >= MAX_AI_SHOTS} busy={busy === "addai"}
              onClick={() => run("addai", () => saveScenes([...scenes, newScene(nextSceneId(reel.spec), "ai_shot")]))}>✨ AI</Button>
          </div>
          {adding && (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {assets.filter((a) => a.kind === (adding === "photo_zoom" ? "photo" : "video")).map((a) => (
                <button key={a.id} className="h-28 w-20 shrink-0 overflow-hidden rounded-xl border border-line"
                  onClick={() => { const t = adding; setAdding(null); run("add", () => saveScenes([...scenes, newScene(nextSceneId(reel.spec), t, a.id)])); }}>
                  {a.kind === "photo"
                    // eslint-disable-next-line @next/next/no-img-element
                    ? <img src={media(a.id)} alt="" className="h-full w-full object-cover" loading="lazy" />
                    : <video src={`${media(a.id)}#t=0.5`} muted playsInline preload="metadata" className="h-full w-full object-cover" />}
                </button>
              ))}
            </div>
          )}
        </Card>
      )}

      <div className="sticky bottom-3 z-10">
        <Button big className="w-full shadow-lg" disabled={running || !scenes.length} busy={busy === "render"}
          onClick={() => run("render", () => queue(`/api/reels/${id}/render`, {}))}>
          🎬 {reel.final_asset_id ? "Reel phir se banao" : "Reel banao"}
        </Button>
      </div>
    </Page>
  );
}

function SceneCard({ reelId, scene, index, count, disabled, busy, onMove, onDelete, onStill, onRenderScene }: {
  reelId: string; scene: Scene; index: number; count: number; disabled: boolean; busy: string | null;
  onMove: (d: -1 | 1) => void; onDelete: () => void; onStill: (redo: boolean) => void; onRenderScene: (useStill?: boolean) => void;
}) {
  const r = scene.render || { status: "pending" };
  const src = scene.source || {};
  const preview = r.asset_id && r.status === "ready"
    ? <video src={media(r.asset_id)} muted playsInline loop controls preload="metadata" className="h-full w-full object-cover" />
    : scene.type === "ai_shot"
      ? (src.ai_still_asset_id
        // eslint-disable-next-line @next/next/no-img-element
        ? <img src={media(src.ai_still_asset_id)} alt="" className="h-full w-full object-cover" />
        : <div className="grid h-full place-items-center p-2 text-center text-sm text-muted">✨ AI scene</div>)
      : scene.type === "photo_zoom"
        // eslint-disable-next-line @next/next/no-img-element
        ? <img src={media(src.asset_id)} alt="" className="h-full w-full object-cover" loading="lazy" />
        : <video src={`${media(src.asset_id)}#t=${src.start_s ?? 0}`} muted playsInline preload="metadata" className="h-full w-full object-cover" />;

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex gap-3">
        <div className="relative aspect-[9/16] w-28 shrink-0 overflow-hidden rounded-xl bg-surface-2">{preview}</div>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-bold">{index + 1}.</span>
            <Chip tone={scene.type === "ai_shot" ? "brand" : "neutral"}>{TYPE_LABEL[scene.type]}</Chip>
            <Chip>{finalDuration(scene).toFixed(1)}s</Chip>
            {r.status === "ready" && <Chip tone="good">✓ Bana</Chip>}
            {r.status === "failed" && <Chip tone="warn">Dikkat</Chip>}
          </div>
          {scene.text?.content && <p className="truncate font-semibold">“{scene.text.content}”</p>}
          {scene.voice?.line && <p className="line-clamp-2 text-sm text-muted">🔊 {scene.voice.line}</p>}
          {r.error && <p className="text-xs text-warn">{r.error}</p>}
          <div className="mt-auto flex gap-1">
            <Link href={`/reels/${reelId}/scene/${scene.id}`} aria-disabled={disabled}
              className={`inline-flex min-h-10 flex-1 items-center justify-center rounded-xl bg-brand/10 font-semibold text-brand-dark ${disabled ? "pointer-events-none opacity-50" : ""}`}>✏️ Badlo</Link>
            <IconBtn label="Upar" disabled={disabled || index === 0} onClick={() => onMove(-1)}>↑</IconBtn>
            <IconBtn label="Neeche" disabled={disabled || index === count - 1} onClick={() => onMove(1)}>↓</IconBtn>
            <IconBtn label="Hatayein" disabled={disabled || count <= 1} onClick={onDelete} busy={busy === `del${scene.id}`}>🗑</IconBtn>
          </div>
        </div>
      </div>

      {scene.type === "ai_shot" && (
        <div className="flex flex-col gap-2 rounded-2xl bg-surface-2 p-3">
          {!src.ai_still_asset_id ? (
            <>
              <p className="text-sm text-muted">{src.ai_prompt}</p>
              <Button disabled={disabled} busy={busy === `still${scene.id}`} onClick={() => onStill(false)}>✨ AI photo banao (~₹3)</Button>
            </>
          ) : (
            <>
              <p className="text-sm">
                {src.ai_use_still ? "Abhi: photo, halka zoom (free)" : src.ai_clip_asset_id ? "Abhi: AI video" : "Photo dekh li? Ab chunein:"}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <Button disabled={disabled} busy={busy === `r${scene.id}`} onClick={() => onRenderScene(false)}
                  variant={!src.ai_use_still && src.ai_clip_asset_id ? "secondary" : "primary"}>🎞️ Video banao (~₹19, ~30s)</Button>
                <Button variant="secondary" disabled={disabled} busy={busy === `r${scene.id}`} onClick={() => onRenderScene(true)}>🖼️ Photo hi theek hai (free)</Button>
              </div>
              <Button variant="ghost" disabled={disabled} busy={busy === `still${scene.id}`} onClick={() => onStill(true)}>🔄 Naya AI photo</Button>
            </>
          )}
        </div>
      )}
    </Card>
  );
}

function IconBtn({ children, label, onClick, disabled, busy }: { children: React.ReactNode; label: string; onClick: () => void; disabled?: boolean; busy?: boolean }) {
  return (
    <button aria-label={label} onClick={onClick} disabled={disabled || busy}
      className="grid h-10 w-10 place-items-center rounded-xl border border-line text-lg active:bg-surface-2 disabled:opacity-40">
      {busy ? <Spinner small /> : children}
    </button>
  );
}
