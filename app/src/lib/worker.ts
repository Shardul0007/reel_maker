// Calls to the Python worker's quick endpoints (docs/contracts.md section 5). Server only.
import { env, HttpError } from "./env";

export async function callWorker<T = Record<string, unknown>>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${env.workerUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Worker-Secret": env.workerSecret },
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(120_000),
    });
  } catch {
    throw new HttpError(503, "Worker band hai. Laptop par worker chalu karein (uvicorn main:app).");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : `worker error ${res.status}`;
    throw new HttpError(res.status === 402 ? 402 : res.status >= 500 ? 502 : res.status, detail);
  }
  return data as T;
}
