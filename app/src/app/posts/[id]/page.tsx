"use client";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, media, shareMedia, useJob, type Job } from "@/lib/client";
import { Button, Card, Chip, ErrorBox, JobStatus, Page, Spinner } from "@/components/ui";

interface Post {
  id: string; product_asset_id: string | null; final_asset_id: string | null; status: string;
  text: { headline?: string; offer?: string | null; owner_confirmed_offer?: boolean };
  caption: string | null; hashtags: string[] | null; redos_used: number; posted_at: string | null;
}
interface Idea { title: string; offer_suggestion: string | null }

export default function PostPage() {
  const { id } = useParams<{ id: string }>();
  const [post, setPost] = useState<Post | null>(null);
  const [idea, setIdea] = useState<Idea | null>(null);
  const [photos, setPhotos] = useState<{ id: string }[]>([]);
  const [freeRedos, setFreeRedos] = useState(3);
  const [headline, setHeadline] = useState("");
  const [offer, setOffer] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [paidAsk, setPaidAsk] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [p, a] = await Promise.all([
      api<{ post: Post; idea: Idea | null; job: Job | null; free_redos: number }>(`/api/posts/${id}`),
      api<{ assets: { id: string }[] }>("/api/assets?kind=photo"),
    ]);
    setPost(p.post);
    setIdea(p.idea);
    setFreeRedos(p.free_redos);
    setHeadline(p.post.text?.headline ?? "");
    setOffer(p.post.text?.offer ?? "");
    setPhotos(a.assets);
    if (p.job) setJobId(p.job.id);
  }, [id]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);
  const job = useJob(jobId, () => load());
  const running = job?.status === "queued" || job?.status === "running";

  async function save(body: Record<string, unknown>) {
    const r = await api<{ post: Post }>(`/api/posts/${id}`, { method: "PATCH", body });
    setPost(r.post);
    return r.post;
  }

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setError(null);
    try {
      await fn();
    } catch (e) {
      if (e instanceof ApiError && e.status === 402) setPaidAsk(e.message);
      else setError(e instanceof Error ? e.message : "Error");
    }
    setBusy(null);
  }

  const generate = (payOk = false) => run("gen", async () => {
    setPaidAsk(null);
    if (headline !== (post?.text?.headline ?? "")) await save({ headline });
    const r = await api<{ job: Job }>(`/api/posts/${id}/generate`, { body: { pay_ok: payOk } });
    setJobId(r.job.id);
  });

  if (!post) {
    return <Page title="Post" back="/"><ErrorBox error={error} />{!error && <Spinner />}</Page>;
  }
  const offerDirty = offer.trim() !== (post.text?.offer ?? "");
  const offerOk = !post.text?.offer || post.text?.owner_confirmed_offer;
  const redosLeft = Math.max(0, freeRedos - (post.redos_used || 0));

  return (
    <Page title={idea?.title || "Naya post"} back="/">
      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">1. Product ki photo</div>
        {!photos.length && <p className="text-muted">Pehle Setup mein photos daalein.</p>}
        <div className="flex gap-2 overflow-x-auto pb-1">
          {photos.map((p) => (
            <button key={p.id} disabled={running} onClick={() => run("photo", async () => { await save({ product_asset_id: p.id }); })}
              className={`h-24 w-20 shrink-0 overflow-hidden rounded-xl border-4 ${post.product_asset_id === p.id ? "border-brand" : "border-transparent"}`}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={media(p.id)} alt="" className="h-full w-full object-cover" loading="lazy" />
            </button>
          ))}
        </div>
      </Card>

      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">2. Headline</div>
        <input className="field text-lg" maxLength={60} value={headline} onChange={(e) => setHeadline(e.target.value)}
          onBlur={() => headline !== (post.text?.headline ?? "") && run("h", async () => { await save({ headline }); })}
          placeholder="Jaise: Christmas Special" />
      </Card>

      <Card className="flex flex-col gap-3">
        <div className="text-lg font-bold">3. Offer (agar dena hai)</div>
        {idea?.offer_suggestion && !post.text?.offer && (
          <button className="rounded-xl bg-warn/10 p-2 text-left text-sm text-warn" onClick={() => setOffer(idea.offer_suggestion!)}>
            Sujhav: {idea.offer_suggestion} (tap karke use karein)
          </button>
        )}
        <input className="field" maxLength={60} value={offer} onChange={(e) => setOffer(e.target.value)} placeholder="Jaise: Flat 10% off, 31 Dec tak" />
        {offerDirty && (
          <Button variant="secondary" busy={busy === "offer"} onClick={() => run("offer", async () => { await save({ offer }); })}>
            {offer.trim() ? "Offer save karein" : "Offer hatayein"}
          </Button>
        )}
        {!offerDirty && post.text?.offer && (
          post.text.owner_confirmed_offer ? (
            <div className="flex items-center justify-between">
              <Chip tone="good">✓ Aapne confirm kiya</Chip>
              <Button variant="ghost" onClick={() => run("offer", async () => { await save({ owner_confirmed_offer: false }); })}>Wapas lein</Button>
            </div>
          ) : (
            <Button big variant="secondary" busy={busy === "offer"} onClick={() => run("offer", async () => { await save({ owner_confirmed_offer: true }); })}>
              ✅ Haan, “{post.text.offer}” sahi hai
            </Button>
          )
        )}
        <p className="text-sm text-muted">Price ya offer tabhi post mein jayega jab aap confirm karengi.</p>
      </Card>

      <JobStatus job={job} hint="Background bana rahe hain, product wahi rahega. 20 to 40 seconds" />
      <ErrorBox error={error} onClose={() => setError(null)} />
      {paidAsk && (
        <Card className="flex flex-col gap-2 border-warn/40">
          <p>{paidAsk}</p>
          <div className="grid grid-cols-2 gap-2">
            <Button onClick={() => generate(true)}>Haan, banao</Button>
            <Button variant="secondary" onClick={() => setPaidAsk(null)}>Rehne do</Button>
          </div>
        </Card>
      )}

      {post.final_asset_id ? (
        <Card className="flex flex-col gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`${media(post.final_asset_id)}?v=${post.final_asset_id}`} alt="Post" className="w-full rounded-2xl" />
          {post.caption && (
            <div className="rounded-2xl bg-surface-2 p-3">
              <p className="whitespace-pre-line">{post.caption}</p>
              <p className="mt-2 text-sm text-accent">{post.hashtags?.join(" ")}</p>
              <div className="mt-2 flex gap-2">
                <Button variant="ghost" onClick={() => navigator.clipboard.writeText(`${post.caption}\n\n${post.hashtags?.join(" ") ?? ""}`)}>Caption copy karein</Button>
                <Button variant="ghost" busy={busy === "cap"} onClick={() => run("cap", async () => {
                  const c = await api<{ caption: string; hashtags: string[] }>(`/api/posts/${id}/caption`, { body: {} });
                  setPost({ ...post, caption: c.caption, hashtags: c.hashtags });
                })}>Naya caption</Button>
              </div>
            </div>
          )}
          <Button big onClick={() => run("share", async () => {
            if (post.caption) await navigator.clipboard?.writeText(`${post.caption}\n\n${post.hashtags?.join(" ") ?? ""}`).catch(() => {});
            await shareMedia(post.final_asset_id!, "post.png", post.caption ?? undefined);
          })} busy={busy === "share"}>📤 Share karein (Instagram / WhatsApp)</Button>
          <div className="grid grid-cols-2 gap-2">
            <Button variant="secondary" disabled={running || !offerOk} onClick={() => generate(false)} busy={busy === "gen"}>
              🔄 Naya background {redosLeft > 0 ? `(${redosLeft} free)` : "(~₹3)"}
            </Button>
            <Button variant={post.posted_at ? "secondary" : "primary"} onClick={() => run("posted", async () => { await save({ posted: !post.posted_at }); })}>
              {post.posted_at ? "✓ Post ho gaya" : "Post kar diya?"}
            </Button>
          </div>
          <a className="text-center text-sm text-muted underline" href={`${media(post.final_asset_id)}?download=post.png`}>Download</a>
        </Card>
      ) : (
        <Button big disabled={running || !post.product_asset_id || !headline.trim() || !offerOk} busy={busy === "gen"} onClick={() => generate(false)}>
          ✨ Post banao (~₹3)
        </Button>
      )}
      {!offerOk && <p className="text-center text-sm text-warn">Offer confirm karein ya hata dein, phir post banega.</p>}
    </Page>
  );
}
