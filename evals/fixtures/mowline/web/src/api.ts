import type { ApplicationRecord, Job, JobStatus, StaffMember } from "../../server/src/types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly details: string[] = [],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.error ?? res.statusText, body.details ?? []);
  }
  return (await res.json()) as T;
}

export const fetchJobs = (date: string) => request<Job[]>(`/jobs?date=${encodeURIComponent(date)}`);
export const fetchStaff = () => request<StaffMember[]>("/staff");

export const updateJobStatus = (id: number, status: JobStatus) =>
  request<Job>(`/jobs/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });

export const postApplication = (payload: Record<string, unknown>) =>
  request<ApplicationRecord>("/applications", { method: "POST", body: JSON.stringify(payload) });
