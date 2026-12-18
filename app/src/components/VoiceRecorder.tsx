"use client";
import { useEffect, useRef, useState } from "react";
import { uploadFile } from "@/lib/client";
import { Button, ErrorBox } from "./ui";

const MAX_SECONDS = 28; // Sarvam's quick speech-to-text takes clips under 30 s

function pickMime(): { mime: string; ext: string } {
  const options = [
    { mime: "audio/webm;codecs=opus", ext: "webm" },
    { mime: "audio/webm", ext: "webm" },
    { mime: "audio/mp4", ext: "m4a" },
    { mime: "audio/ogg;codecs=opus", ext: "ogg" },
  ];
  for (const o of options) if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(o.mime)) return o;
  return { mime: "", ext: "webm" };
}

/** Tap to record, tap to stop (auto-stops at 28 s). Uploads the clip as a voice_note asset. */
export function VoiceRecorder({ onRecorded, disabled }: { onRecorded: (assetId: string) => void; disabled?: boolean }) {
  const [state, setState] = useState<"idle" | "recording" | "uploading">("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const rec = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | undefined>(undefined);

  useEffect(() => () => {
    clearInterval(timer.current);
    rec.current?.stream.getTracks().forEach((t) => t.stop());
  }, []);

  async function start() {
    setError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Mic ki permission chahiye. Browser settings mein mic allow karein.");
      return;
    }
    const { mime, ext } = pickMime();
    const r = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks: Blob[] = [];
    r.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    r.onstop = async () => {
      clearInterval(timer.current);
      stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(chunks, { type: r.mimeType || mime || "audio/webm" });
      if (blob.size < 2000) {
        setState("idle");
        setError("Bahut chhota tha. Thoda lamba bolein.");
        return;
      }
      setState("uploading");
      try {
        const asset = await uploadFile(blob, "voice_note", ext);
        onRecorded(asset.id);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Upload nahi hua");
      }
      setState("idle");
    };
    rec.current = r;
    r.start();
    setSeconds(0);
    setState("recording");
    const t0 = Date.now();
    timer.current = setInterval(() => {
      const s = Math.floor((Date.now() - t0) / 1000);
      setSeconds(s);
      if (s >= MAX_SECONDS && r.state === "recording") r.stop();
    }, 250);
  }

  return (
    <div className="flex flex-col gap-2">
      {state === "recording" ? (
        <Button big variant="danger" onClick={() => rec.current?.stop()}>
          <span className="inline-block h-3 w-3 animate-pulse rounded-full bg-danger" /> Ruko ({MAX_SECONDS - seconds}s)
        </Button>
      ) : (
        <Button big onClick={start} busy={state === "uploading"} disabled={disabled}>
          🎤 {state === "uploading" ? "Bhej rahe hain…" : "Bol kar batayein"}
        </Button>
      )}
      <ErrorBox error={error} onClose={() => setError(null)} />
    </div>
  );
}
