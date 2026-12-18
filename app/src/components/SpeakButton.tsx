"use client";
import { useEffect, useRef, useState } from "react";

// The browser's own speech recognition (free, no key). Chrome on Android supports hi-IN; others may not.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Recognition = any;

function getRecognition(): Recognition | null {
  if (typeof window === "undefined") return null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const w = window as any;
  const C = w.SpeechRecognition || w.webkitSpeechRecognition;
  return C ? new C() : null;
}

/** Hold to speak: fills the smart-edit box with what the owner says. Hidden when the browser can't do it. */
export function SpeakButton({ onText }: { onText: (text: string) => void }) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const rec = useRef<Recognition | null>(null);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- feature detection must run in the browser
    setSupported(!!getRecognition());
  }, []);

  function start() {
    const r = getRecognition();
    if (!r) return;
    r.lang = "hi-IN";
    r.interimResults = true;
    r.continuous = true;
    let finalText = "";
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    r.onresult = (e: any) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t + " ";
        else interim += t;
      }
      onText((finalText + interim).trim());
    };
    r.onend = () => setListening(false);
    r.onerror = () => setListening(false);
    rec.current = r;
    r.start();
    setListening(true);
  }

  function stop() {
    rec.current?.stop();
  }

  if (!supported) return null;
  return (
    <button type="button" aria-label="Dabaa kar bolein"
      onPointerDown={(e) => { e.preventDefault(); start(); }} onPointerUp={stop} onPointerLeave={() => listening && stop()}
      onContextMenu={(e) => e.preventDefault()}
      className={`grid h-14 w-14 shrink-0 select-none place-items-center rounded-2xl text-2xl ${listening ? "bg-danger text-white" : "bg-surface-2 border border-line"}`}>
      🎤
    </button>
  );
}
