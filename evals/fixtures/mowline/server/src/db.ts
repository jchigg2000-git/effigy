import Database from "better-sqlite3";
import { APPLICATION_LIMITS } from "./constants";
import type {
  Area, ApplicationRecord, Job, JobStatus, Machine, MoistureReading, NewApplication, NewJob, StaffMember, StimpReading,
} from "./types";

export type Db = Database.Database;

const SCHEMA = `
CREATE TABLE IF NOT EXISTS staff (id INTEGER PRIMARY KEY, name TEXT NOT NULL, holds_spray_ticket INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS machines (id INTEGER PRIMARY KEY, label TEXT NOT NULL UNIQUE, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY, job_date TEXT NOT NULL,
  area TEXT NOT NULL CHECK (area IN ('green','tee','fairway','rough')),
  hole_number INTEGER CHECK (hole_number BETWEEN 1 AND 18), type TEXT NOT NULL, cutting_height_mm REAL,
  staff_id INTEGER REFERENCES staff(id), machine_id INTEGER REFERENCES machines(id),
  status TEXT NOT NULL DEFAULT 'planned', notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_date ON jobs(job_date);
CREATE TABLE IF NOT EXISTS stimp_readings (
  id INTEGER PRIMARY KEY, taken_at TEXT NOT NULL, hole_number INTEGER NOT NULL, stimp_feet REAL NOT NULL, pin_position TEXT
);
CREATE TABLE IF NOT EXISTS moisture_readings (
  probe_id TEXT NOT NULL, taken_at TEXT NOT NULL, area TEXT NOT NULL, hole_number INTEGER,
  vwc_percent REAL NOT NULL, soil_temp_c REAL, ec_ds_per_m REAL,
  PRIMARY KEY (probe_id, taken_at)
);
CREATE TABLE IF NOT EXISTS applications (
  id INTEGER PRIMARY KEY, applied_at TEXT NOT NULL, area TEXT NOT NULL, hole_number INTEGER,
  category TEXT NOT NULL, product_name TEXT NOT NULL, rate_per_ha REAL NOT NULL, area_ha REAL NOT NULL,
  nitrogen_kg_per_ha REAL, wind_speed_ms REAL, applicator_id INTEGER NOT NULL REFERENCES staff(id),
  reentry_until TEXT NOT NULL, notes TEXT
);
`;

export function openDatabase(file: string): Db {
  const db = new Database(file);
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  db.exec(SCHEMA);
  return db;
}

/* eslint-disable @typescript-eslint/no-explicit-any */
const toJob = (r: any): Job => ({
  id: r.id, date: r.job_date, area: r.area, holeNumber: r.hole_number, type: r.type, cuttingHeightMm: r.cutting_height_mm,
  staffId: r.staff_id, machineId: r.machine_id, status: r.status, notes: r.notes,
});

function toApplication(r: any): ApplicationRecord {
  return {
    id: r.id, appliedAt: r.applied_at, area: r.area, holeNumber: r.hole_number, category: r.category,
    productName: r.product_name, ratePerHa: r.rate_per_ha, areaHa: r.area_ha, nitrogenKgPerHa: r.nitrogen_kg_per_ha,
    windSpeedMs: r.wind_speed_ms, applicatorId: r.applicator_id, reentryUntil: r.reentry_until, notes: r.notes,
    totalProduct: Math.round(r.rate_per_ha * r.area_ha * 100) / 100,
    unit: APPLICATION_LIMITS[r.category as keyof typeof APPLICATION_LIMITS].unit,
  };
}

export const listStaff = (db: Db): StaffMember[] =>
  db.prepare("SELECT id, name, holds_spray_ticket FROM staff ORDER BY name").all()
    .map((r: any) => ({ id: r.id, name: r.name, holdsSprayTicket: r.holds_spray_ticket === 1 }));

export const getStaff = (db: Db, id: number) => listStaff(db).find((s) => s.id === id);

export const listMachines = (db: Db) => db.prepare("SELECT id, label, kind FROM machines ORDER BY label").all() as Machine[];

export function insertJob(db: Db, job: NewJob): Job {
  const info = db
    .prepare(
      `INSERT INTO jobs (job_date, area, hole_number, type, cutting_height_mm, staff_id, machine_id, status, notes)
       VALUES (@date, @area, @holeNumber, @type, @cuttingHeightMm, @staffId, @machineId, @status, @notes)`,
    )
    .run({ ...job, status: job.status ?? "planned" });
  return toJob(db.prepare("SELECT * FROM jobs WHERE id = ?").get(info.lastInsertRowid));
}

export const listJobsForDate = (db: Db, date: string): Job[] =>
  db.prepare("SELECT * FROM jobs WHERE job_date = ? ORDER BY staff_id IS NULL, staff_id, id").all(date).map(toJob);

export function setJobStatus(db: Db, id: number, status: JobStatus): Job | undefined {
  const info = db.prepare("UPDATE jobs SET status = ? WHERE id = ?").run(status, id);
  return info.changes === 0 ? undefined : toJob(db.prepare("SELECT * FROM jobs WHERE id = ?").get(id));
}

/** Date of the most recent live (not cancelled or rained-off) job of this type on the same area and hole. */
export function lastBookedJobDate(db: Db, type: string, area: Area, hole: number | null): string | undefined {
  const row = db
    .prepare(
      `SELECT MAX(job_date) AS d FROM jobs
       WHERE type = ? AND area = ? AND hole_number IS ? AND status IN ('planned','in_progress','done')`,
    )
    .get(type, area, hole) as { d: string | null };
  return row.d ?? undefined;
}

export function nitrogenAppliedThisYear(db: Db, area: Area, hole: number | null, year: number): number {
  const row = db
    .prepare(
      `SELECT COALESCE(SUM(nitrogen_kg_per_ha), 0) AS n FROM applications
       WHERE area = ? AND hole_number IS ? AND category = 'fertiliser' AND substr(applied_at, 1, 4) = ?`,
    )
    .get(area, hole, String(year)) as { n: number };
  return row.n;
}

export function insertApplication(db: Db, app: NewApplication): ApplicationRecord {
  const info = db
    .prepare(
      `INSERT INTO applications (applied_at, area, hole_number, category, product_name, rate_per_ha, area_ha,
         nitrogen_kg_per_ha, wind_speed_ms, applicator_id, reentry_until, notes)
       VALUES (@appliedAt, @area, @holeNumber, @category, @productName, @ratePerHa, @areaHa,
         @nitrogenKgPerHa, @windSpeedMs, @applicatorId, @reentryUntil, @notes)`,
    )
    .run(app);
  return toApplication(db.prepare("SELECT * FROM applications WHERE id = ?").get(info.lastInsertRowid));
}

export function listApplications(db: Db, area?: Area): ApplicationRecord[] {
  const where = area ? "WHERE area = ?" : "";
  return db.prepare(`SELECT * FROM applications ${where} ORDER BY applied_at DESC LIMIT 200`).all(...(area ? [area] : [])).map(toApplication);
}

export function insertStimp(db: Db, r: Omit<StimpReading, "id">): StimpReading {
  const sql = "INSERT INTO stimp_readings (taken_at, hole_number, stimp_feet, pin_position) VALUES (?, ?, ?, ?)";
  const info = db.prepare(sql).run(r.takenAt, r.holeNumber, r.stimpFeet, r.pinPosition);
  return { id: Number(info.lastInsertRowid), ...r };
}

/** Inserts probe readings in one transaction; rows already stored for that probe and time are skipped. */
export function insertMoistureBatch(db: Db, readings: MoistureReading[]): number {
  const stmt = db.prepare(
    `INSERT OR IGNORE INTO moisture_readings (probe_id, taken_at, area, hole_number, vwc_percent, soil_temp_c, ec_ds_per_m)
     VALUES (@probeId, @takenAt, @area, @holeNumber, @vwcPercent, @soilTempC, @ecDsPerM)`,
  );
  return db.transaction((rows: MoistureReading[]) => rows.reduce((n, row) => n + stmt.run(row).changes, 0))(readings);
}

/** Latest reading per probe, for the moisture map. */
export const latestMoisture = (db: Db) =>
  db
    .prepare(
      `SELECT probe_id AS probeId, MAX(taken_at) AS takenAt, area, hole_number AS holeNumber,
              vwc_percent AS vwcPercent, soil_temp_c AS soilTempC, ec_ds_per_m AS ecDsPerM
       FROM moisture_readings GROUP BY probe_id ORDER BY probe_id`,
    )
    .all() as MoistureReading[];
