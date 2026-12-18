// Reel text styles from data/styles.json (Shardul's catalogue; ids match worker/render/captions.py). Server only.
import { readFileSync } from "node:fs";
import path from "node:path";
import { REPO_ROOT } from "./env";

export interface TextStyle {
  id: string;
  name: string;
  name_hi: string;
  looks_like: string;
  best_for: string;
  spoken_captions?: boolean;
}

export function loadStyles(): { default: string; styles: TextStyle[] } {
  try {
    const data = JSON.parse(readFileSync(path.join(REPO_ROOT, "data", "styles.json"), "utf8"));
    return { default: data.default || "pop", styles: data.styles || [] };
  } catch {
    return { default: "pop", styles: [] };
  }
}
