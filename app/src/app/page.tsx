"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/client";
import { Button, Card, ErrorBox, LinkButton, Page, Spinner } from "@/components/ui";

interface ShopInfo {
  shop: { id: string; name: string; area: string; memory?: { summary_line?: string } | null };
  spend: { spent_inr: number; limit_inr: number };
  counts: { photos: number; videos: number; posts: number; reels: number; confirmed_notes: number };
}

export default function Home() {
  const [info, setInfo] = useState<ShopInfo | null>(null);
  const [needShop, setNeedShop] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setInfo(await api<ShopInfo>("/api/shop"));
      setNeedShop(false);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setNeedShop(true);
      else setError(e instanceof Error ? e.message : "Error");
    }
  }, []);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- load once on mount
  useEffect(() => { load(); }, [load]);

  if (needShop) return <ShopPicker onPicked={load} />;
  if (!info) {
    return (
      <Page title="Reel Maker">
        <ErrorBox error={error} />
        {!error && <div className="grid place-items-center py-20"><Spinner /></div>}
      </Page>
    );
  }

  const { shop, counts, spend } = info;
  const setupDone = counts.photos > 0 && !!shop.memory?.summary_line;
  const pct = Math.min(100, Math.round((spend.spent_inr / Math.max(1, spend.limit_inr)) * 100));

  return (
    <Page title={shop.name} action={
      <button className="rounded-full px-3 py-2 text-sm text-muted active:bg-surface-2"
        onClick={async () => { await api("/api/shops/select", { method: "DELETE" }); setInfo(null); setNeedShop(true); }}>
        Dukaan badlein
      </button>
    }>
      <Card className="flex flex-col gap-3">
        <div className="text-sm font-semibold uppercase tracking-wide text-muted">Step 1</div>
        <div className="text-lg font-bold">Apni dukaan dikhayein</div>
        <div className="text-muted">{counts.photos}/15 photos · {counts.videos}/4 videos · {counts.confirmed_notes} voice note{counts.confirmed_notes === 1 ? "" : "s"}</div>
        {shop.memory?.summary_line && <p className="rounded-2xl bg-surface-2 p-3">“{shop.memory.summary_line}”</p>}
        <LinkButton href="/setup" big variant={setupDone ? "secondary" : "primary"}>
          {setupDone ? "Photos / awaaz badlein" : "Shuru karein"}
        </LinkButton>
      </Card>

      <Card className="flex flex-col gap-3">
        <div className="text-sm font-semibold uppercase tracking-wide text-muted">Step 2</div>
        <div className="text-lg font-bold">Is hafte kya post karein?</div>
        <div className="text-muted">Tyohaar aur trend ke hisaab se 5 post aur 2 reel ideas</div>
        <LinkButton href="/ideas" big variant={setupDone ? "primary" : "secondary"}>Ideas dekhein</LinkButton>
      </Card>

      <div className="grid grid-cols-2 gap-3">
        <NewThing kind="post" disabled={!counts.photos} />
        <NewThing kind="reel" disabled={!counts.photos && !counts.videos} />
      </div>

      <LinkButton href="/content" big variant="secondary">📁 Mera content ({counts.posts} posts, {counts.reels} reels)</LinkButton>

      <Card>
        <div className="flex items-baseline justify-between">
          <span className="font-semibold">Is mahine ka AI kharcha</span>
          <span className="tabular-nums">₹{spend.spent_inr.toFixed(0)} / ₹{spend.limit_inr}</span>
        </div>
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className={`h-full rounded-full ${pct > 85 ? "bg-danger" : "bg-accent"}`} style={{ width: `${pct}%` }} />
        </div>
      </Card>
      <ErrorBox error={error} onClose={() => setError(null)} />
    </Page>
  );
}

function NewThing({ kind, disabled }: { kind: "post" | "reel"; disabled: boolean }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function go() {
    setBusy(true);
    try {
      const r = await api<{ post_id?: string; reel_id?: string }>(`/api/${kind}s`, { body: {} });
      router.push(kind === "post" ? `/posts/${r.post_id}` : `/reels/${r.reel_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-2">
      <Button big variant="secondary" disabled={disabled} busy={busy} onClick={go} className="h-24 flex-col">
        <span className="text-2xl">{kind === "post" ? "🖼️" : "🎬"}</span>
        {kind === "post" ? "Naya post" : "Nayi reel"}
      </Button>
      <ErrorBox error={error} onClose={() => setError(null)} />
    </div>
  );
}

function ShopPicker({ onPicked }: { onPicked: () => void }) {
  const [shops, setShops] = useState<{ id: string; name: string; area: string }[] | null>(null);
  const [form, setForm] = useState({ name: "", owner_name: "", category: "boutique", area: "Paschim Vihar", language: "hinglish" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ shops: { id: string; name: string; area: string }[] }>("/api/shops")
      .then((r) => setShops(r.shops)).catch((e) => setError(e.message));
  }, []);

  async function pick(id: string) {
    await api("/api/shops/select", { body: { shop_id: id } });
    onPicked();
  }
  async function create() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/shops", { body: form });
      onPicked();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
      setBusy(false);
    }
  }

  return (
    <Page title="Reel Maker">
      <p className="text-lg">Apni dukaan ke liye Instagram posts aur reels, bas photos aur awaaz se.</p>
      {shops === null && !error && <Spinner />}
      {!!shops?.length && (
        <Card className="flex flex-col gap-2">
          <div className="font-semibold">Apni dukaan chunein</div>
          {shops.map((s) => (
            <button key={s.id} onClick={() => pick(s.id)} className="flex min-h-14 items-center justify-between rounded-2xl border border-line px-4 text-left active:bg-surface-2">
              <span className="font-semibold">{s.name}</span><span className="text-sm text-muted">{s.area}</span>
            </button>
          ))}
        </Card>
      )}
      <Card className="flex flex-col gap-3">
        <div className="font-semibold">Nayi dukaan jodein</div>
        <label className="flex flex-col gap-1">Dukaan ka naam
          <input className="field" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Jaise: Meera Boutique" />
        </label>
        <label className="flex flex-col gap-1">Aapka naam
          <input className="field" value={form.owner_name} onChange={(e) => setForm({ ...form, owner_name: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Dukaan kis cheez ki hai
          <select className="field" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
            <option value="boutique">Boutique / kapde</option>
            <option value="jeweller">Jewellery</option>
            <option value="sweets">Mithai</option>
            <option value="cafe">Cafe</option>
            <option value="salon">Salon</option>
            <option value="other">Kuch aur</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">Area
          <input className="field" value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">Bhasha
          <select className="field" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
            <option value="hinglish">Hinglish (Roman)</option>
            <option value="hindi">हिंदी (Devanagari)</option>
          </select>
        </label>
        <Button big busy={busy} onClick={create} disabled={!form.name.trim()}>Dukaan banayein</Button>
      </Card>
      <ErrorBox error={error} onClose={() => setError(null)} />
      <p className="text-center text-xs text-muted"><Link href="/content">Mera content</Link></p>
    </Page>
  );
}
