import { MOISTURE_BANDS, SONDELOG_MAGIC, VWC_PLAUSIBLE_RANGE } from "./constants";
import type { Area, MoistureReading } from "./types";

/**
 * Parser for the SONDELOG export written by the soil probe loggers.
 *
 * Layout (semicolon separated, decimal comma tolerated):
 *   SONDELOG;2;UTC
 *   probe;timestamp;area;hole;vwc_pct;soil_temp_c;ec_ds_m
 *   P07;2026-06-14T05:42:10Z;green;7;24,6;14.2;0.31
 *
 * `hole` may be empty for readings taken off the greens complex (rough, practice ground).
 */
export const SONDELOG_COLUMNS = ["probe", "timestamp", "area", "hole", "vwc_pct", "soil_temp_c", "ec_ds_m"];

export interface RejectedRow {
  line: number;
  reason: string;
}

export interface ProbeImportResult {
  readings: MoistureReading[];
  rejected: RejectedRow[];
}

export class ProbeFileError extends Error {}

export type MoistureClass = "wilt_risk" | "dry" | "target" | "wet" | "saturated";

/** Classifies a reading against the area's moisture bands. */
export function classifyMoisture(area: Area, vwcPercent: number): MoistureClass {
  const band = MOISTURE_BANDS[area];
  if (vwcPercent < band.wiltBelow) return "wilt_risk";
  if (vwcPercent < band.targetMin) return "dry";
  if (vwcPercent <= band.targetMax) return "target";
  if (vwcPercent <= band.saturatedAbove) return "wet";
  return "saturated";
}

function parseDecimal(raw: string): number | null {
  if (raw.trim() === "") return null;
  const value = Number(raw.trim().replace(",", "."));
  return Number.isFinite(value) ? value : null;
}

/**
 * Parses a whole export file. A bad header throws `ProbeFileError`; bad data rows are
 * collected in `rejected` so one faulty probe does not discard the morning's readings.
 */
export function parseSondeLog(text: string): ProbeImportResult {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  if ((lines[0] ?? "").trim() !== SONDELOG_MAGIC) {
    throw new ProbeFileError(`not a SONDELOG v2 UTC export (expected first line "${SONDELOG_MAGIC}")`);
  }
  const header = (lines[1] ?? "").trim().split(";");
  if (header.join(";") !== SONDELOG_COLUMNS.join(";")) {
    throw new ProbeFileError(`unexpected column header: ${header.join(";")}`);
  }

  const readings: MoistureReading[] = [];
  const rejected: RejectedRow[] = [];

  for (let i = 2; i < lines.length; i++) {
    const line = lines[i].trim();
    if (line === "" || line.startsWith("#")) continue;
    const row = parseRow(line.split(";"));
    if (typeof row === "string") rejected.push({ line: i + 1, reason: row });
    else readings.push(row);
  }
  return { readings, rejected };
}

/** Converts one data row, or returns the reason it was refused. */
function parseRow(cols: string[]): MoistureReading | string {
  if (cols.length !== SONDELOG_COLUMNS.length) return `expected ${SONDELOG_COLUMNS.length} columns, found ${cols.length}`;
  const [probeId, timestamp, area, hole, vwcRaw, tempRaw, ecRaw] = cols;

  if (!/^[A-Z]\d{2,3}$/.test(probeId)) return `bad probe id "${probeId}"`;
  if (Number.isNaN(Date.parse(timestamp))) return `bad timestamp "${timestamp}"`;
  if (!Object.hasOwn(MOISTURE_BANDS, area)) return `unknown area "${area}"`;
  const holeNumber = hole === "" ? null : Number(hole);
  if (holeNumber !== null && (!Number.isInteger(holeNumber) || holeNumber < 1 || holeNumber > 18)) return `bad hole "${hole}"`;
  const vwc = parseDecimal(vwcRaw);
  if (vwc === null || vwc < VWC_PLAUSIBLE_RANGE.min || vwc > VWC_PLAUSIBLE_RANGE.max) {
    return `implausible vwc "${vwcRaw}" (probe fault?)`;
  }
  return {
    probeId, takenAt: new Date(timestamp).toISOString(), area: area as Area, holeNumber,
    vwcPercent: vwc, soilTempC: parseDecimal(tempRaw), ecDsPerM: parseDecimal(ecRaw),
  };
}
