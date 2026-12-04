import {
  APPLICATION_LIMITS, CUTTING_HEIGHT_MM, HOLES_ON_COURSE, MAX_NITROGEN_KG_PER_HA_PER_APPLICATION,
  MAX_NITROGEN_KG_PER_HA_PER_YEAR, MAX_SPRAY_WIND_MS, STIMP_PLAUSIBLE_FEET, TOP_DRESSING_AREAS,
} from "./constants";
import type { Area, ApplicationCategory, JobType, NewApplication, NewJob, Season, Validated } from "./types";

const AREAS: ReadonlyArray<Area> = ["green", "tee", "fairway", "rough"];
const JOB_TYPES: ReadonlyArray<JobType> = [
  "mow", "roll", "top_dressing", "hollow_tining", "verti_cut",
  "change_pin_positions", "divot_repair", "irrigation_check", "spray",
];
const CATEGORIES = Object.keys(APPLICATION_LIMITS) as ApplicationCategory[];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Meteorological seasons for the northern hemisphere, which is what the cutting-height plan assumes. */
export function seasonFor(isoDate: string): Season {
  const month = Number(isoDate.slice(5, 7));
  if (month >= 3 && month <= 5) return "spring";
  if (month >= 6 && month <= 8) return "summer";
  return month >= 9 && month <= 11 ? "autumn" : "winter";
}

/** Returns a human-readable problem, or null when the height of cut is within the seasonal range. */
export function checkCuttingHeight(area: Area, season: Season, mm: number): string | null {
  const range = CUTTING_HEIGHT_MM[area][season];
  if (mm >= range.min && mm <= range.max) return null;
  return `cutting height ${mm} mm is outside the ${season} range for ${area} (${range.min}-${range.max} mm)`;
}

/** ISO timestamp at which the treated turf can be re-entered. */
export const reentryTime = (appliedAtIso: string, hours: number): string =>
  new Date(new Date(appliedAtIso).getTime() + hours * 3_600_000).toISOString();

const asRecord = (body: unknown): Record<string, unknown> | null =>
  typeof body === "object" && body !== null && !Array.isArray(body) ? (body as Record<string, unknown>) : null;
const optionalNumber = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const validHole = (v: unknown): boolean => Number.isInteger(v) && (v as number) >= 1 && (v as number) <= HOLES_ON_COURSE;
const cleanNote = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v.trim() : null);
const validTimestamp = (v: unknown): v is string => typeof v === "string" && !Number.isNaN(Date.parse(v));
const NOT_OBJECT = { ok: false as const, errors: ["request body must be a JSON object"] };

export function validateJobInput(body: unknown): Validated<NewJob> {
  const rec = asRecord(body);
  if (!rec) return NOT_OBJECT;
  const errors: string[] = [];
  const { date, area, type } = rec;

  if (typeof date !== "string" || !ISO_DATE.test(date) || Number.isNaN(Date.parse(date))) {
    errors.push("date must be a valid YYYY-MM-DD string");
  }
  if (!AREAS.includes(area as Area)) errors.push(`area must be one of ${AREAS.join(", ")}`);
  if (!JOB_TYPES.includes(type as JobType)) errors.push(`type must be one of ${JOB_TYPES.join(", ")}`);
  const hole = rec.holeNumber ?? null;
  if (hole !== null && !validHole(hole)) errors.push(`holeNumber must be an integer from 1 to ${HOLES_ON_COURSE}`);

  const height = optionalNumber(rec.cuttingHeightMm);
  if (type === "mow") {
    if (height === null) errors.push("mow jobs need a cuttingHeightMm");
    else if (errors.length === 0) {
      const problem = checkCuttingHeight(area as Area, seasonFor(date as string), height);
      if (problem) errors.push(problem);
    }
  }
  if (type === "top_dressing" && !TOP_DRESSING_AREAS.includes(area as Area)) {
    errors.push("top-dressing is only scheduled on greens and tees");
  }
  if (type === "change_pin_positions" && area !== "green") errors.push("pin positions can only be changed on greens");
  if (errors.length > 0) return { ok: false, errors };

  return {
    ok: true,
    value: {
      date: date as string, area: area as Area, holeNumber: hole as number | null, type: type as JobType,
      cuttingHeightMm: type === "mow" ? height : null,
      staffId: optionalNumber(rec.staffId), machineId: optionalNumber(rec.machineId), notes: cleanNote(rec.notes),
    },
  };
}

/**
 * Validates an application record against the label-rate, wind and nitrogen limits.
 * @param nitrogenAppliedThisYear kg N/ha already recorded for the same area and hole this calendar year
 */
export function validateApplicationInput(body: unknown, nitrogenAppliedThisYear: number): Validated<NewApplication> {
  const rec = asRecord(body);
  if (!rec) return NOT_OBJECT;
  const errors: string[] = [];

  const category = rec.category as ApplicationCategory;
  const product = typeof rec.productName === "string" ? rec.productName.trim() : "";
  const rate = optionalNumber(rec.ratePerHa);
  const areaHa = optionalNumber(rec.areaHa);
  const hole = rec.holeNumber ?? null;
  const applicatorId = optionalNumber(rec.applicatorId);

  if (!validTimestamp(rec.appliedAt)) errors.push("appliedAt must be an ISO timestamp");
  if (!AREAS.includes(rec.area as Area)) errors.push(`area must be one of ${AREAS.join(", ")}`);
  if (!CATEGORIES.includes(category)) errors.push(`category must be one of ${CATEGORIES.join(", ")}`);
  if (!product) errors.push("productName is required");
  if (rate === null || rate <= 0) errors.push("ratePerHa must be a positive number");
  if (areaHa === null || areaHa <= 0 || areaHa > 60) errors.push("areaHa must be between 0 and 60");
  if (hole !== null && !validHole(hole)) errors.push(`holeNumber must be an integer from 1 to ${HOLES_ON_COURSE}`);
  if (applicatorId === null) errors.push("applicatorId is required");
  // The limit checks below need a valid category and rate, so stop here if the basics are wrong.
  if (errors.length > 0) return { ok: false, errors };

  const limit = APPLICATION_LIMITS[category];
  if (rate! > limit.maxRatePerHa) {
    errors.push(`rate ${rate} ${limit.unit}/ha exceeds the ${limit.maxRatePerHa} ${limit.unit}/ha limit for ${category}`);
  }
  const wind = optionalNumber(rec.windSpeedMs);
  if (limit.windSensitive) {
    if (wind === null) errors.push(`windSpeedMs must be recorded for ${category} applications`);
    else if (wind > MAX_SPRAY_WIND_MS) errors.push(`wind ${wind} m/s is above the ${MAX_SPRAY_WIND_MS} m/s spraying limit`);
  }
  const nitrogen = optionalNumber(rec.nitrogenKgPerHa);
  if (category === "fertiliser") {
    if (nitrogen === null) errors.push("nitrogenKgPerHa is required for fertiliser applications");
    else if (nitrogen > MAX_NITROGEN_KG_PER_HA_PER_APPLICATION) {
      errors.push(`nitrogen ${nitrogen} kg/ha exceeds the ${MAX_NITROGEN_KG_PER_HA_PER_APPLICATION} kg/ha single-application limit`);
    } else if (nitrogenAppliedThisYear + nitrogen > MAX_NITROGEN_KG_PER_HA_PER_YEAR) {
      errors.push(`annual nitrogen would reach ${nitrogenAppliedThisYear + nitrogen} kg/ha (limit ${MAX_NITROGEN_KG_PER_HA_PER_YEAR})`);
    }
  }
  if (errors.length > 0) return { ok: false, errors };

  const appliedAt = new Date(rec.appliedAt as string).toISOString();
  return {
    ok: true,
    value: {
      appliedAt, area: rec.area as Area, holeNumber: hole as number | null, category, productName: product,
      ratePerHa: rate!, areaHa: areaHa!, nitrogenKgPerHa: category === "fertiliser" ? nitrogen : null,
      windSpeedMs: wind, applicatorId: applicatorId!, reentryUntil: reentryTime(appliedAt, limit.reentryHours),
      notes: cleanNote(rec.notes),
    },
  };
}

export function validateStimpInput(
  body: unknown,
): Validated<{ takenAt: string; holeNumber: number; stimpFeet: number; pinPosition: string | null }> {
  const rec = asRecord(body);
  if (!rec) return NOT_OBJECT;
  const errors: string[] = [];
  const feet = optionalNumber(rec.stimpFeet);
  if (!validTimestamp(rec.takenAt)) errors.push("takenAt must be an ISO timestamp");
  if (!validHole(rec.holeNumber)) errors.push(`holeNumber must be an integer from 1 to ${HOLES_ON_COURSE}`);
  if (feet === null || feet < STIMP_PLAUSIBLE_FEET.min || feet > STIMP_PLAUSIBLE_FEET.max) {
    errors.push(`stimpFeet must be between ${STIMP_PLAUSIBLE_FEET.min} and ${STIMP_PLAUSIBLE_FEET.max}`);
  }
  if (errors.length > 0) return { ok: false, errors };
  const pin = typeof rec.pinPosition === "string" ? rec.pinPosition.trim().slice(0, 40) : "";
  return {
    ok: true,
    value: { takenAt: new Date(rec.takenAt as string).toISOString(), holeNumber: rec.holeNumber as number, stimpFeet: feet!, pinPosition: pin || null },
  };
}
