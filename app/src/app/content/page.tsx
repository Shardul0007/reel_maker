"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, media } from "@/lib/client";
import { Chip, Empty, ErrorBox, Page, Spinner } from "@/components/ui";

interface Post { id: string; final_asset_id: string | null; text: { headline?: string }; status: string; posted_at: string | null; created_at: string }
interface Reel { id: string; title: string | null; final_asset_id: string | null; status: string; posted_at: string | null; created_at: string }

const date = (s: string) => new Date(s).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export default function Content() {
  const [posts, setPosts] = useState<Post[] | null>(null);
  const [reels, setReels] = useState<Reel[] | null>(null);
  const [tab, setTab] = useState<"posts" | "reels">("posts");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api<{ posts: Post[] }>("/api/posts"), api<{ reels: Reel[] }>("/api/reels")])
      .then(([p, r]) => { setPosts(p.posts); setReels(r.reels); })
      .catch((e) => setError(e.message));
  }, []);

  const items = tab === "posts" ? posts : reels;
  return (
    <Page title="Mera content" back="/">
      <div className="flex rounded-2xl border border-line p-1">
        {(["posts", "reels"] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`min-h-11 flex-1 rounded-xl font-semibold ${tab === t ? "bg-brand text-white" : ""}`}>
            {t === "posts" ? `🖼️ Posts (${posts?.length ?? 0})` : `🎬 Reels (${reels?.length ?? 0})`}
          </button>
        ))}
      </div>
      <ErrorBox error={error} />
      {items === null && !error && <div className="grid place-items-center py-10"><Spinner /></div>}
      {items?.length === 0 && <Empty>Abhi kuch nahi bana. Ideas se shuru karein.</Empty>}
      <div className="grid grid-cols-2 gap-3">
        {tab === "posts" && posts?.map((p) => (
          <Link key={p.id} href={`/posts/${p.id}`} className="flex flex-col gap-1">
            <div className="aspect-[4/5] overflow-hidden rounded-2xl bg-surface-2">
              {p.final_asset_id
                // eslint-disable-next-line @next/next/no-img-element
                ? <img src={media(p.final_asset_id)} alt="" className="h-full w-full object-cover" loading="lazy" />
                : <div className="grid h-full place-items-center text-muted">Draft</div>}
            </div>
            <span className="truncate font-semibold">{p.text?.headline || "Post"}</span>
            <span>{p.posted_at ? <Chip tone="good">✓ Post kiya {date(p.posted_at)}</Chip> : <Chip>{date(p.created_at)}</Chip>}</span>
          </Link>
        ))}
        {tab === "reels" && reels?.map((r) => (
          <Link key={r.id} href={`/reels/${r.id}`} className="flex flex-col gap-1">
            <div className="aspect-[9/16] overflow-hidden rounded-2xl bg-surface-2">
              {r.final_asset_id
                ? <video src={`${media(r.final_asset_id)}#t=1`} muted playsInline preload="metadata" className="h-full w-full object-cover" />
                : <div className="grid h-full place-items-center text-muted">{r.status === "planning" ? "Plan ho rahi hai" : "Draft"}</div>}
            </div>
            <span className="truncate font-semibold">{r.title || "Reel"}</span>
            <span>{r.posted_at ? <Chip tone="good">✓ Post ki {date(r.posted_at)}</Chip> : <Chip>{date(r.created_at)}</Chip>}</span>
          </Link>
        ))}
      </div>
    </Page>
  );
}
