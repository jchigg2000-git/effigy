/** Shared domain types for the mowline planner. Imported by the web UI as well. */

export type Area = "green" | "tee" | "fairway" | "rough";
export type Season = "spring" | "summer" | "autumn" | "winter";
export type JobType =
  | "mow" | "roll" | "top_dressing" | "hollow_tining" | "verti_cut"
  | "change_pin_positions" | "divot_repair" | "irrigation_check" | "spray";
export type JobStatus = "planned" | "in_progress" | "done" | "rained_off" | "cancelled";
export type ApplicationCategory =
  | "fertiliser" | "fungicide" | "herbicide" | "insecticide" | "wetting_agent" | "growth_regulator";

export interface Job {
  id: number;
  /** Calendar day the job is planned for, YYYY-MM-DD. */
  date: string;
  area: Area;
  /** 1-18, or null for course-wide work such as rough or practice ground. */
  holeNumber: number | null;
  type: JobType;
  /** Only meaningful for mow jobs. */
  cuttingHeightMm: number | null;
  staffId: number | null;
  machineId: number | null;
  status: JobStatus;
  notes: string | null;
}

export type NewJob = Omit<Job, "id" | "status"> & { status?: JobStatus };

export interface StaffMember {
  id: number;
  name: string;
  /** A spray ticket is required to apply any chemical product. */
  holdsSprayTicket: boolean;
}

export interface Machine {
  id: number;
  label: string;
  kind: "triple_mower" | "pedestrian_mower" | "rotary_deck" | "verti_cutter" | "top_dresser" | "sprayer";
}

export interface StimpReading {
  id: number;
  takenAt: string;
  holeNumber: number;
  /** Average of the three-ball roll in each direction, in feet. */
  stimpFeet: number;
  pinPosition: string | null;
}

export interface MoistureReading {
  probeId: string;
  takenAt: string;
  area: Area;
  holeNumber: number | null;
  vwcPercent: number;
  soilTempC: number | null;
  ecDsPerM: number | null;
}

export interface NewApplication {
  appliedAt: string;
  area: Area;
  holeNumber: number | null;
  category: ApplicationCategory;
  productName: string;
  ratePerHa: number;
  areaHa: number;
  nitrogenKgPerHa: number | null;
  windSpeedMs: number | null;
  applicatorId: number;
  /** ISO timestamp before which staff and players must stay off the treated turf. */
  reentryUntil: string;
  notes: string | null;
}

export interface ApplicationRecord extends NewApplication {
  id: number;
  totalProduct: number;
  unit: "kg" | "L";
}

export type Validated<T> = { ok: true; value: T } | { ok: false; errors: string[] };
