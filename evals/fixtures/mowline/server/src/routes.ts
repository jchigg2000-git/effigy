import { Router, type NextFunction, type Request, type Response } from "express";
import { MIN_DAYS_BETWEEN_HOLLOW_TINING } from "./constants";
import {
  getStaff, insertApplication, insertJob, insertMoistureBatch, insertStimp, lastBookedJobDate, latestMoisture,
  listApplications, listJobsForDate, listMachines, listStaff, nitrogenAppliedThisYear, setJobStatus, type Db,
} from "./db";
import { classifyMoisture, ProbeFileError, parseSondeLog } from "./probeImport";
import type { Area, JobStatus } from "./types";
import { validateApplicationInput, validateJobInput, validateStimpInput } from "./validation";

const JOB_STATUSES: ReadonlyArray<JobStatus> = ["planned", "in_progress", "done", "rained_off", "cancelled"];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Error that carries an HTTP status; the error middleware in index.ts turns it into a response. */
export class HttpError extends Error {
  constructor(readonly status: number, message: string, readonly details: string[] = []) {
    super(message);
  }
}

/** Wraps a handler so thrown errors reach the error middleware instead of crashing the process. */
const guard = (fn: (req: Request, res: Response) => void) => (req: Request, res: Response, next: NextFunction) => {
  try {
    fn(req, res);
  } catch (err) {
    next(err);
  }
};

const daysBetween = (fromIso: string, toIso: string) => Math.floor((Date.parse(toIso) - Date.parse(fromIso)) / 86_400_000);

export function createRouter(db: Db): Router {
  const router = Router();

  router.get("/health", (_req, res) => {
    db.prepare("SELECT 1").get();
    res.json({ status: "ok" });
  });
  router.get("/staff", (_req, res) => res.json(listStaff(db)));
  router.get("/machines", (_req, res) => res.json(listMachines(db)));

  // Daily job board: everything planned for one morning.
  router.get("/jobs", guard((req, res) => {
    const date = String(req.query.date ?? new Date().toISOString().slice(0, 10));
    if (!ISO_DATE.test(date)) throw new HttpError(400, "date must be YYYY-MM-DD");
    res.json(listJobsForDate(db, date));
  }));

  router.post("/jobs", guard((req, res) => {
    const result = validateJobInput(req.body);
    if (!result.ok) throw new HttpError(422, "invalid job", result.errors);
    const job = result.value;

    if (job.type === "hollow_tining") {
      const last = lastBookedJobDate(db, job.type, job.area, job.holeNumber);
      if (last && Math.abs(daysBetween(last, job.date)) < MIN_DAYS_BETWEEN_HOLLOW_TINING) {
        throw new HttpError(409, `hollow-tining already booked on ${last}; leave ${MIN_DAYS_BETWEEN_HOLLOW_TINING} days between passes`);
      }
    }
    if (job.type === "spray" && job.staffId !== null && !getStaff(db, job.staffId)?.holdsSprayTicket) {
      throw new HttpError(409, "only staff holding a spray ticket can be assigned spray jobs");
    }
    const created = insertJob(db, job);
    console.info(`[jobs] planned ${created.type} on ${created.area} hole=${created.holeNumber ?? "-"} for ${created.date}`);
    res.status(201).json(created);
  }));

  router.patch("/jobs/:id/status", guard((req, res) => {
    const id = Number(req.params.id);
    const status = req.body?.status as JobStatus;
    if (!Number.isInteger(id)) throw new HttpError(400, "job id must be an integer");
    if (!JOB_STATUSES.includes(status)) throw new HttpError(422, `status must be one of ${JOB_STATUSES.join(", ")}`);
    const job = setJobStatus(db, id, status);
    if (!job) throw new HttpError(404, `no job with id ${id}`);
    res.json(job);
  }));

  router.get("/applications", guard((req, res) => res.json(listApplications(db, req.query.area as Area | undefined))));

  router.post("/applications", guard((req, res) => {
    // Look up the nitrogen already spent on this area and hole before the full validation runs.
    const when = new Date(String(req.body?.appliedAt));
    const year = Number.isNaN(when.getTime()) ? new Date().getUTCFullYear() : when.getUTCFullYear();
    const spent = nitrogenAppliedThisYear(db, req.body?.area, req.body?.holeNumber ?? null, year);

    const result = validateApplicationInput(req.body, spent);
    if (!result.ok) throw new HttpError(422, "application rejected", result.errors);
    const applicator = getStaff(db, result.value.applicatorId);
    if (!applicator) throw new HttpError(404, `no staff member with id ${result.value.applicatorId}`);
    if (!applicator.holdsSprayTicket) throw new HttpError(403, `${applicator.name} does not hold a spray ticket`);

    const record = insertApplication(db, result.value);
    console.info(`[applications] ${record.category} on ${record.area}, re-entry ${record.reentryUntil}`);
    res.status(201).json(record);
  }));

  router.post("/stimp", guard((req, res) => {
    const result = validateStimpInput(req.body);
    if (!result.ok) throw new HttpError(422, "invalid stimp reading", result.errors);
    res.status(201).json(insertStimp(db, result.value));
  }));

  // Probe export upload: raw text/plain body in SONDELOG format.
  router.post("/moisture/import", guard((req, res) => {
    if (typeof req.body !== "string" || req.body.length === 0) throw new HttpError(415, "send the probe export as a text/plain body");
    try {
      const { readings, rejected } = parseSondeLog(req.body);
      const added = insertMoistureBatch(db, readings);
      console.info(`[moisture] import: ${added} stored, ${readings.length - added} duplicates, ${rejected.length} rejected`);
      res.status(rejected.length > 0 ? 207 : 201).json({ added, duplicates: readings.length - added, rejected });
    } catch (err) {
      throw err instanceof ProbeFileError ? new HttpError(400, err.message) : err;
    }
  }));

  router.get("/moisture/latest", (_req, res) => {
    res.json(latestMoisture(db).map((r) => ({ ...r, status: classifyMoisture(r.area, r.vwcPercent) })));
  });

  return router;
}
