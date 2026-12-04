// Typed calls to hivebookd. Every failure becomes a HivebookError the
// screens can show without knowing which route it came from.

export interface YardRow {
  hiveTag: string;
  inspectedAt: string;
  mitesPer100: number;
  swarmRisk: number;
  queenRight: boolean;
  winterReady: boolean;
  advice: string;
}

export type QueenStatus = "seen" | "eggs_only" | "absent" | "supersedure_cells";

export interface NewInspection {
  inspectedAt: string;
  queen: QueenStatus;
  broodFrames: number;
  honeyFrames: number;
  totalFrames: number;
  mitesCounted: number;
  beesInSample: number;
  swarmCells: number;
  syrupLitres: number;
  inspectorCall: string;
}

export interface FeedOrder {
  apiary: string;
  fedSinceAugust: number;
  lightHives: number;
  orderLitres: number;
}

export interface YdxResult {
  hives: number;
  visits: number;
}

export class HivebookError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    detail: string,
    public readonly line?: number,
  ) {
    super(detail);
    this.name = "HivebookError";
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new HivebookError(0, "offline", "No signal at the yard. Your entry is kept on this tablet.");
  }
  if (res.status === 204) {
    return undefined as T;
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new HivebookError(res.status, body.code ?? "unknown", body.detail ?? `HTTP ${res.status}`, body.line);
  }
  return body as T;
}

const yard = (apiaryCode: string) => `/apiaries/${encodeURIComponent(apiaryCode)}`;
const hive = (hiveTag: string) => `/hives/${encodeURIComponent(hiveTag)}`;

export async function getYardSheet(apiaryCode: string): Promise<YardRow[]> {
  const body = await call<{ hives: YardRow[] }>(`${yard(apiaryCode)}/yard-sheet`);
  return body.hives;
}

export function getFeedOrder(apiaryCode: string): Promise<FeedOrder> {
  return call<FeedOrder>(`${yard(apiaryCode)}/feed-order`);
}

export function recordInspection(hiveTag: string, visit: NewInspection): Promise<{ inspectionId: number }> {
  return call(`${hive(hiveTag)}/inspections`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(visit),
  });
}

export function retireHive(hiveTag: string): Promise<void> {
  return call<void>(`${hive(hiveTag)}/retire`, { method: "POST" });
}

export function uploadYardFile(apiaryCode: string, file: File): Promise<YdxResult> {
  return call<YdxResult>(`${yard(apiaryCode)}/ydx`, {
    method: "POST",
    headers: { "Content-Type": "text/plain" },
    body: file,
  });
}
