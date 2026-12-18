"use client";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, useJob, type Job } from "@/lib/client";
import { Button, Card, Chip, Empty, ErrorBox, JobStatus, Page, Spinner } from "@/components/ui";

interface Idea {
  id: string; kind: "post" | "reel"; title: string; brief: string | null; festival_id: string | null;
  template_id: string | null; offer_suggestion: string | null; status: string;
  payload: { headline?: string; scenes?: { type: string; text: string }[] };
}

export default function Ideas() {
  const router = useRouter();
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [festivals, setFestivals] = useState<Record<string, string>>({});
  const [jobId, setJobId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const r = await api<{ ideas: Idea[]; job: Job | null; festivals: Record<string, string> }>("/api/ideas");
    setIdeas(r.ideas);
    setFestivals(r.festivals);
    if (r.job) setJobId(r.job.id);
  }, []);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);
  const job = useJob(jobId, (j) => { if (j.status === "done") load(); });
  const running = job?.status === "queued" || job?.status === "running";

  async function generate() {
    setError(null);
    try {
      const r = await api<{ job: Job }>("/api/jobs", { body: { type: "ideas_generate" } });
      setJobId(r.job.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
  }

  async function act(idea: Idea, action: "approve" | "reject") {
    setBusy(idea.id + action);
    setError(null);
    try {
      const r = await api<{ post_id?: string; reel_id?: string }>(`/api/ideas/${idea.id}`, { body: { action } });
      if (action === "reject") setIdeas((x) => x?.filter((i) => i.id !== idea.id) ?? null);
      else router.push(r.post_id ? `/posts/${r.post_id}` : `/reels/${r.reel_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
    }
    setBusy(null);
  }

  const posts = ideas?.filter((i) => i.kind === "post") ?? [];
  const reels = ideas?.filter((i) => i.kind === "reel") ?? [];

  return (
    <Page title="Is hafte ke ideas" back="/">
      <JobStatus job={job} hint="Tyohaar aur trends dekh rahe hain" />
      <ErrorBox error={error} onClose={() => setError(null)} />
      {ideas === null && !error && <div className="grid place-items-center py-10"><Spinner /></div>}
      {ideas !== null && !ideas.length && !running && (
        <Empty>
          <p className="mb-3">Is hafte ke liye abhi koi idea nahi.</p>
          <Button big onClick={generate}>✨ Ideas banao</Button>
        </Empty>
      )}
      {!!reels.length && <h2 className="mt-2 text-lg font-bold">🎬 Reels</h2>}
      {reels.map((i) => <IdeaCard key={i.id} idea={i} busy={busy} onAct={act} festivals={festivals} />)}
      {!!posts.length && <h2 className="mt-2 text-lg font-bold">🖼️ Posts</h2>}
      {posts.map((i) => <IdeaCard key={i.id} idea={i} busy={busy} onAct={act} festivals={festivals} />)}
      {!!ideas?.length && !running && <Button variant="ghost" onClick={generate}>Aur ideas banao</Button>}
    </Page>
  );
}

function IdeaCard({ idea, busy, onAct, festivals }: { idea: Idea; busy: string | null; onAct: (i: Idea, a: "approve" | "reject") => void; festivals: Record<string, string> }) {
  const approved = idea.status === "approved";
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        {idea.festival_id && <Chip tone="brand">🎉 {festivals[idea.festival_id] ?? idea.festival_id}</Chip>}
        {idea.template_id && <Chip>{idea.template_id.replace(/-/g, " ")}</Chip>}
        {approved && <Chip tone="good">✓ Chuna gaya</Chip>}
      </div>
      <div className="text-lg font-bold">{idea.title}</div>
      {idea.brief && <p className="text-muted">{idea.brief}</p>}
      {idea.payload?.headline && <p className="font-semibold">“{idea.payload.headline}”</p>}
      {!!idea.payload?.scenes?.length && (
        <ol className="flex flex-col gap-1 text-sm text-muted">
          {idea.payload.scenes.map((s, n) => <li key={n}>{n + 1}. {s.type === "ai_shot" ? "✨" : s.type === "real_clip" ? "🎥" : "📷"} {s.text}</li>)}
        </ol>
      )}
      {idea.offer_suggestion && (
        <p className="rounded-xl bg-warn/10 p-2 text-sm text-warn">Offer ka sujhav: {idea.offer_suggestion}. Ye aap tay karengi; bina aapke confirm kiye kuch nahi jayega.</p>
      )}
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <Button big busy={busy === idea.id + "approve"} onClick={() => onAct(idea, "approve")}>
          {approved ? "Kholein →" : idea.kind === "reel" ? "Ye reel banao" : "Ye post banao"}
        </Button>
        {!approved && <Button big variant="secondary" busy={busy === idea.id + "reject"} onClick={() => onAct(idea, "reject")}>Skip</Button>}
      </div>
    </Card>
  );
}
