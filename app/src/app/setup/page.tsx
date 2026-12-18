"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, media, useJob, type Job } from "@/lib/client";
import { Uploader } from "@/components/Uploader";
import { VoiceRecorder } from "@/components/VoiceRecorder";
import { Button, Card, ErrorBox, JobStatus, LinkButton, Page } from "@/components/ui";

interface Asset { id: string; kind: "photo" | "video"; duration_s?: number | null }
interface Summary { voice_note_id: string; transcript: string; summary: string; summary_audio_asset_id: string; questions: string[] }

export default function Setup() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [memory, setMemory] = useState<{ summary_line?: string } | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [a, s] = await Promise.all([
      api<{ assets: Asset[] }>("/api/assets?kind=photo,video"),
      api<{ shop: { memory: { summary_line?: string } | null }; jobs: Job[] }>("/api/shop"),
    ]);
    setAssets(a.assets);
    setMemory(s.shop.memory);
    const running = s.jobs.find((j) => j.type === "shop_memory");
    if (running) setJobId(running.id);
  }, []);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);

  const job = useJob(jobId, (j) => { if (j.status === "done") load(); });

  const photos = assets.filter((a) => a.kind === "photo");
  const videos = assets.filter((a) => a.kind === "video");

  async function remove(id: string) {
    try {
      await api(`/api/assets?id=${id}`, { method: "DELETE" });
      setAssets((x) => x.filter((a) => a.id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
  }

  async function understand() {
    setError(null);
    try {
      const r = await api<{ job: Job }>("/api/jobs", { body: { type: "shop_memory" } });
      setJobId(r.job.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
  }

  return (
    <Page title="Apni dukaan dikhayein" back="/">
      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">1. Photos ({photos.length}/15)</div>
        <p className="text-muted">Apne best products ki saaf photos. Ek photo mein ek product.</p>
        <Grid items={photos} onRemove={remove} />
        <Uploader kind="photo" left={15 - photos.length} onUploaded={load} label="📷 Photos chunein" />
      </Card>

      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">2. Videos ({videos.length}/4)</div>
        <p className="text-muted">Dukaan ke andar ki chhoti videos (10 se 30 second, 50 MB tak).</p>
        <Grid items={videos} onRemove={remove} />
        <Uploader kind="video" left={4 - videos.length} onUploaded={load} label="🎥 Videos chunein" />
      </Card>

      <VoiceCard />

      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">4. AI aapki dukaan samjhe</div>
        {memory?.summary_line && <p className="rounded-2xl bg-surface-2 p-3">“{memory.summary_line}”</p>}
        <JobStatus job={job} hint="Photos aur videos dekh rahe hain, 1 minute tak" />
        <Button big onClick={understand} disabled={!assets.length || job?.status === "queued" || job?.status === "running"}>
          {memory?.summary_line ? "Phir se samjho" : "Samjho"}
        </Button>
        {memory?.summary_line && <LinkButton href="/ideas" big variant="secondary">Aage: ideas dekhein →</LinkButton>}
      </Card>
      <ErrorBox error={error} onClose={() => setError(null)} />
    </Page>
  );
}

function Grid({ items, onRemove }: { items: Asset[]; onRemove: (id: string) => void }) {
  if (!items.length) return null;
  return (
    <div className="grid grid-cols-3 gap-2">
      {items.map((a) => (
        <div key={a.id} className="relative aspect-square overflow-hidden rounded-xl bg-surface-2">
          {a.kind === "photo"
            // eslint-disable-next-line @next/next/no-img-element
            ? <img src={media(a.id)} alt="" loading="lazy" className="h-full w-full object-cover" />
            : <video src={`${media(a.id)}#t=0.5`} muted playsInline preload="metadata" className="h-full w-full object-cover" />}
          <button aria-label="Hatayein" onClick={() => onRemove(a.id)}
            className="absolute right-1 top-1 grid h-8 w-8 place-items-center rounded-full bg-black/60 text-white">×</button>
        </div>
      ))}
    </div>
  );
}

function VoiceCard() {
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement>(null);

  async function onRecorded(assetId: string) {
    setBusy(true);
    setError(null);
    setConfirmed(false);
    try {
      const s = await api<Summary>("/api/voice-note", { body: { audio_asset_id: assetId, context: "setup" } });
      setSummary(s);
      setTimeout(() => audio.current?.play().catch(() => {}), 100);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
    setBusy(false);
  }

  async function answer(ok: boolean) {
    if (!summary) return;
    await api(`/api/voice-notes/${summary.voice_note_id}`, { method: "PATCH", body: { confirmed: ok } });
    if (ok) setConfirmed(true);
    else setSummary(null);
  }

  return (
    <Card className="flex flex-col gap-3">
      <div className="text-lg font-bold">3. Bol kar batayein</div>
      <p className="text-muted">Aap kya bechti hain, kya khaas hai, is hafte kya dikhana hai. Typing ki zaroorat nahi.</p>
      {!summary && <VoiceRecorder onRecorded={onRecorded} disabled={busy} />}
      {busy && <p className="text-muted">Sun rahe hain…</p>}
      {summary && (
        <div className="flex flex-col gap-3 rounded-2xl bg-surface-2 p-3">
          <p className="text-lg">{summary.summary}</p>
          <audio ref={audio} src={media(summary.summary_audio_asset_id)} controls className="w-full" />
          {!!summary.questions?.length && (
            <ul className="list-disc pl-5 text-sm text-muted">{summary.questions.map((q) => <li key={q}>{q}</li>)}</ul>
          )}
          {confirmed ? (
            <div className="flex items-center justify-between">
              <span className="font-semibold text-good">✓ Yaad rakh liya</span>
              <Button variant="ghost" onClick={() => { setSummary(null); setConfirmed(false); }}>Aur bolein</Button>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <Button big onClick={() => answer(true)}>👍 Sahi hai</Button>
              <Button big variant="secondary" onClick={() => answer(false)}>✏️ Badlo</Button>
            </div>
          )}
        </div>
      )}
      <ErrorBox error={error} onClose={() => setError(null)} />
    </Card>
  );
}
