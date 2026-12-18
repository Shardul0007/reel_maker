"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { jobErrorText, type Job } from "@/lib/client";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-brand text-white active:bg-brand-dark disabled:bg-brand/40",
  secondary: "bg-surface-2 text-ink border border-line active:bg-line disabled:opacity-50",
  ghost: "text-brand-dark underline-offset-4 active:underline disabled:opacity-40",
  danger: "bg-danger/10 text-danger border border-danger/30 active:bg-danger/20 disabled:opacity-50",
};

export function Button({ children, onClick, variant = "primary", disabled, busy, className = "", type = "button", big }: {
  children: ReactNode; onClick?: () => void; variant?: Variant; disabled?: boolean; busy?: boolean;
  className?: string; type?: "button" | "submit"; big?: boolean;
}) {
  return (
    <button type={type} onClick={onClick} disabled={disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-2xl font-semibold transition-colors ${big ? "min-h-14 px-5 text-lg" : "min-h-11 px-4 text-base"} ${VARIANTS[variant]} ${className}`}>
      {busy && <Spinner small />}
      {children}
    </button>
  );
}

export function LinkButton({ href, children, variant = "primary", className = "", big }: {
  href: string; children: ReactNode; variant?: Variant; className?: string; big?: boolean;
}) {
  return (
    <Link href={href} className={`inline-flex items-center justify-center gap-2 rounded-2xl font-semibold ${big ? "min-h-14 px-5 text-lg" : "min-h-11 px-4"} ${VARIANTS[variant]} ${className}`}>
      {children}
    </Link>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-3xl border border-line bg-surface p-4 shadow-sm ${className}`}>{children}</div>;
}

export function Spinner({ small }: { small?: boolean }) {
  return <span aria-hidden className={`inline-block animate-spin rounded-full border-2 border-current border-t-transparent ${small ? "h-4 w-4" : "h-6 w-6"}`} />;
}

export function Page({ title, back, children, action }: { title: string; back?: string; children: ReactNode; action?: ReactNode }) {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-4 px-4 pb-24 pt-3">
      <header className="sticky top-0 z-10 -mx-4 flex items-center gap-2 bg-bg/95 px-4 py-2 backdrop-blur">
        {back && (
          <Link href={back} aria-label="Peeche" className="grid h-11 w-11 place-items-center rounded-full text-2xl active:bg-surface-2">←</Link>
        )}
        <h1 className="flex-1 truncate text-xl font-bold">{title}</h1>
        {action}
      </header>
      {children}
    </main>
  );
}

export function ErrorBox({ error, onClose }: { error?: string | null; onClose?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-2xl border border-danger/30 bg-danger/10 p-3 text-danger">
      <span className="flex-1">{error}</span>
      {onClose && <button onClick={onClose} aria-label="Band karein" className="px-2 text-lg">×</button>}
    </div>
  );
}

const JOB_LABEL: Record<string, string> = {
  shop_memory: "Dukaan ko samajh rahe hain",
  ideas_generate: "Is hafte ke ideas bana rahe hain",
  post_generate: "Post bana rahe hain",
  reel_plan: "Reel ke scenes soch rahe hain",
  scene_ai_still: "AI photo bana rahe hain",
  scene_render: "Scene bana rahe hain",
  reel_render: "Reel bana rahe hain",
};

export function JobStatus({ job, hint }: { job: Job | null; hint?: string }) {
  if (!job) return null;
  if (job.status === "failed") return <ErrorBox error={jobErrorText(job.error)} />;
  if (job.status === "done") return null;
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-brand/10 p-3 text-brand-dark" aria-live="polite">
      <Spinner />
      <div>
        <div className="font-semibold">{JOB_LABEL[job.type] ?? "Kaam chal raha hai"}…</div>
        <div className="text-sm opacity-80">{job.status === "queued" ? "Line mein hai" : hint ?? "Thoda samay lagega"}</div>
      </div>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-3xl border border-dashed border-line p-6 text-center text-muted">{children}</div>;
}

export function Chip({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "good" | "warn" | "brand" }) {
  const t = { neutral: "bg-surface-2 text-muted", good: "bg-good/15 text-good", warn: "bg-warn/15 text-warn", brand: "bg-brand/15 text-brand-dark" }[tone];
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${t}`}>{children}</span>;
}
