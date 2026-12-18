"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/client";
import { Button, Card, ErrorBox, Page } from "@/components/ui";

export default function Unlock() {
  const router = useRouter();
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function go() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/unlock", { body: { passcode } });
      router.replace("/");
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Error");
      setBusy(false);
    }
  }
  return (
    <Page title="Reel Maker">
      <Card className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 font-semibold">Passcode
          <input className="field" type="password" inputMode="numeric" value={passcode} onChange={(e) => setPasscode(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && go()} autoFocus />
        </label>
        <Button big busy={busy} onClick={go} disabled={!passcode}>Kholein</Button>
      </Card>
      <ErrorBox error={error} />
    </Page>
  );
}
