import { useCallback, useEffect, useMemo, useState } from "react";
import type { Job, JobStatus, StaffMember } from "../../server/src/types";
import { ApiError, fetchJobs, fetchStaff, updateJobStatus } from "./api";

const JOB_LABELS: Record<Job["type"], string> = {
  mow: "Mow", roll: "Roll", top_dressing: "Top-dressing", hollow_tining: "Hollow-tining", verti_cut: "Verti-cut",
  change_pin_positions: "Change pin positions", divot_repair: "Divot repair", irrigation_check: "Irrigation check", spray: "Spray",
};

const NEXT_STATUS: Partial<Record<JobStatus, JobStatus>> = { planned: "in_progress", in_progress: "done" };

function describeJob(job: Job): string {
  const where = job.holeNumber ? `${job.area} ${job.holeNumber}` : job.area;
  const height = job.type === "mow" && job.cuttingHeightMm !== null ? ` at ${job.cuttingHeightMm} mm` : "";
  return `${JOB_LABELS[job.type]} - ${where}${height}`;
}

export function JobBoard() {
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [jobs, setJobs] = useState<Job[]>([]);
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [j, s] = await Promise.all([fetchJobs(date), fetchStaff()]);
      setJobs(j);
      setStaff(s);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the planner server");
    } finally {
      setLoading(false);
    }
  }, [date]);

  useEffect(() => { void load(); }, [load]);

  // Group the morning's jobs under each greenkeeper; unassigned work goes in its own column.
  const columns = useMemo(() => {
    const byStaff = new Map<number | null, Job[]>();
    for (const job of jobs) byStaff.set(job.staffId, [...(byStaff.get(job.staffId) ?? []), job]);
    return [...byStaff.entries()].map(([id, list]) => ({ id, name: staff.find((s) => s.id === id)?.name ?? "Unassigned", jobs: list }));
  }, [jobs, staff]);

  async function advance(job: Job, status: JobStatus) {
    try {
      const updated = await updateJobStatus(job.id, status);
      setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status change failed");
    }
  }

  return (
    <section aria-labelledby="board-title">
      <h2 id="board-title">Job board</h2>
      <label>Date <input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
      {error && <p role="alert" className="error">{error}</p>}
      {loading && <p>Loading jobs...</p>}
      {!loading && !error && jobs.length === 0 && <p>Nothing planned for this day.</p>}
      <div className="board">
        {columns.map((col) => (
          <div key={col.id ?? "none"} className="board-column">
            <h3>{col.name}</h3>
            <ul>
              {col.jobs.map((job) => {
                const next = NEXT_STATUS[job.status];
                return (
                  <li key={job.id} className={`job job-${job.status}`}>
                    <strong>{describeJob(job)}</strong> <span className="status">{job.status.replace("_", " ")}</span>
                    {job.notes && <em>{job.notes}</em>}
                    {next && <button type="button" onClick={() => advance(job, next)}>{next === "done" ? "Mark done" : "Start"}</button>}
                    {job.status === "planned" && <button type="button" onClick={() => advance(job, "rained_off")}>Rained off</button>}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
