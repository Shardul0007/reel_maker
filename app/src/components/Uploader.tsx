"use client";
import { useRef, useState } from "react";
import { extOf, mediaInfo, uploadFile } from "@/lib/client";
import { Button, ErrorBox } from "./ui";

/** Pick many photos or videos and upload them one by one with a progress line. */
export function Uploader({ kind, left, onUploaded, label }: {
  kind: "photo" | "video"; left: number; onUploaded: () => void; label: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onFiles(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    const list = Array.from(files).slice(0, Math.max(0, left));
    if (files.length > list.length) setError(`Sirf ${left} aur ${kind === "photo" ? "photos" : "videos"} daal sakte hain`);
    let done = 0;
    for (const file of list) {
      setProgress(`${done + 1}/${list.length} upload ho raha hai…`);
      try {
        await uploadFile(file, kind, extOf(file), await mediaInfo(file));
        done++;
        onUploaded();
      } catch (e) {
        setError(`${file.name}: ${e instanceof Error ? e.message : "upload nahi hua"}`);
      }
    }
    setProgress(null);
    if (input.current) input.current.value = "";
  }

  return (
    <div className="flex flex-col gap-2">
      <input ref={input} type="file" multiple hidden accept={kind === "photo" ? "image/jpeg,image/png,image/webp" : "video/mp4,video/quicktime,video/webm"}
        onChange={(e) => onFiles(e.target.files)} />
      <Button big variant="secondary" disabled={left <= 0} busy={!!progress} onClick={() => input.current?.click()}>
        {progress ?? (left > 0 ? label : "Poore ho gaye")}
      </Button>
      <ErrorBox error={error} onClose={() => setError(null)} />
    </div>
  );
}
