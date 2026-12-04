/**
 * Course-wide maintenance rules for Skerrow Tarn Golf Club.
 * The figures follow the club's turf management plan; change them there first.
 */
import type { Area, ApplicationCategory, Season } from "./types";

export const CLUB_NAME = "Skerrow Tarn Golf Club";
export const HOLES_ON_COURSE = 18;

export interface HeightRange {
  min: number;
  max: number;
}

/** Permitted height of cut in mm, by area and season. */
export const CUTTING_HEIGHT_MM: Record<Area, Record<Season, HeightRange>> = {
  green: {
    spring: { min: 3.5, max: 4.5 }, summer: { min: 3.0, max: 4.0 },
    autumn: { min: 4.0, max: 5.0 }, winter: { min: 5.0, max: 6.5 },
  },
  tee: {
    spring: { min: 9, max: 13 }, summer: { min: 8, max: 12 }, autumn: { min: 10, max: 14 }, winter: { min: 13, max: 20 },
  },
  fairway: {
    spring: { min: 12, max: 16 }, summer: { min: 10, max: 14 }, autumn: { min: 12, max: 18 }, winter: { min: 18, max: 25 },
  },
  rough: {
    spring: { min: 40, max: 60 }, summer: { min: 45, max: 75 }, autumn: { min: 45, max: 70 }, winter: { min: 50, max: 80 },
  },
};

/**
 * Volumetric water content (percent) bands used to colour the moisture map.
 * Greens are kept drier than the surrounds to encourage deep rooting.
 */
export const MOISTURE_BANDS: Record<Area, { wiltBelow: number; targetMin: number; targetMax: number; saturatedAbove: number }> = {
  green: { wiltBelow: 16, targetMin: 20, targetMax: 30, saturatedAbove: 38 },
  tee: { wiltBelow: 15, targetMin: 20, targetMax: 32, saturatedAbove: 40 },
  fairway: { wiltBelow: 14, targetMin: 20, targetMax: 34, saturatedAbove: 42 },
  rough: { wiltBelow: 12, targetMin: 18, targetMax: 36, saturatedAbove: 45 },
};

/** Anything outside this range is a probe fault rather than a real soil reading. */
export const VWC_PLAUSIBLE_RANGE = { min: 2, max: 60 };

/** Stimpmeter readings outside this range are treated as a data entry slip. */
export const STIMP_PLAUSIBLE_FEET = { min: 6, max: 14 };

export interface ApplicationLimit {
  /** Highest single-application rate per hectare, in `unit`. */
  maxRatePerHa: number;
  unit: "kg" | "L";
  /** Hours after application before anyone may re-enter the treated area. */
  reentryHours: number;
  /** Sprayed products must not be applied in strong wind. */
  windSensitive: boolean;
}

export const APPLICATION_LIMITS: Record<ApplicationCategory, ApplicationLimit> = {
  fertiliser: { maxRatePerHa: 400, unit: "kg", reentryHours: 4, windSensitive: false },
  fungicide: { maxRatePerHa: 5, unit: "L", reentryHours: 12, windSensitive: true },
  herbicide: { maxRatePerHa: 4, unit: "L", reentryHours: 24, windSensitive: true },
  insecticide: { maxRatePerHa: 3, unit: "L", reentryHours: 24, windSensitive: true },
  wetting_agent: { maxRatePerHa: 20, unit: "L", reentryHours: 2, windSensitive: false },
  growth_regulator: { maxRatePerHa: 1.5, unit: "L", reentryHours: 12, windSensitive: true },
};

export const MAX_NITROGEN_KG_PER_HA_PER_APPLICATION = 40;
export const MAX_NITROGEN_KG_PER_HA_PER_YEAR = 180;
/** Do not spray above this wind speed (m/s, roughly Beaufort 3). */
export const MAX_SPRAY_WIND_MS = 4.5;

/** Top-dressing is only booked on greens and tees; sand depth is limited per pass. */
export const TOP_DRESSING_AREAS: ReadonlyArray<Area> = ["green", "tee"];
export const MIN_DAYS_BETWEEN_HOLLOW_TINING = 28;

/** Probe export header line expected from the soil probe logger (see probeImport.ts). */
export const SONDELOG_MAGIC = "SONDELOG;2;UTC";
