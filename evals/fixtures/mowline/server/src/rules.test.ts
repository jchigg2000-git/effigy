import { describe, expect, it } from "vitest";
import { classifyMoisture, parseSondeLog, ProbeFileError } from "./probeImport";
import { checkCuttingHeight, reentryTime, seasonFor, validateApplicationInput, validateJobInput } from "./validation";

const HEADER = "SONDELOG;2;UTC\nprobe;timestamp;area;hole;vwc_pct;soil_temp_c;ec_ds_m\n";

const baseApplication = {
  appliedAt: "2026-05-12T06:30:00Z", area: "green", holeNumber: 4, category: "fungicide",
  productName: "Contact fungicide", ratePerHa: 3, areaHa: 0.12, windSpeedMs: 2, applicatorId: 1,
};

describe("cutting heights", () => {
  it("maps dates to seasons and checks green height of cut", () => {
    expect(seasonFor("2026-07-01")).toBe("summer");
    expect(checkCuttingHeight("green", "summer", 3.5)).toBeNull();
    expect(checkCuttingHeight("green", "summer", 6)).toMatch(/outside the summer range/);
  });

  it("rejects top-dressing on a fairway", () => {
    expect(validateJobInput({ date: "2026-09-02", area: "fairway", type: "top_dressing" }).ok).toBe(false);
  });
});

describe("application records", () => {
  it("accepts a rate inside the limit and sets the re-entry time", () => {
    const result = validateApplicationInput(baseApplication, 0);
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.value.reentryUntil).toBe(reentryTime("2026-05-12T06:30:00Z", 12));
  });

  it("rejects over-rate and windy spraying", () => {
    const result = validateApplicationInput({ ...baseApplication, ratePerHa: 9, windSpeedMs: 7 }, 0);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors).toHaveLength(2);
  });

  it("enforces the annual nitrogen budget", () => {
    const fert = { ...baseApplication, category: "fertiliser", ratePerHa: 200, nitrogenKgPerHa: 30 };
    expect(validateApplicationInput(fert, 160).ok).toBe(false);
    expect(validateApplicationInput(fert, 100).ok).toBe(true);
  });
});

describe("probe import", () => {
  it("parses decimal commas and rejects probe faults without failing the file", () => {
    const text = `${HEADER}P07;2026-06-14T05:42:10Z;green;7;24,6;14.2;0.31\nP08;2026-06-14T05:44:00Z;green;8;0;14.0;0.30\n`;
    const { readings, rejected } = parseSondeLog(text);
    expect(readings).toHaveLength(1);
    expect(readings[0].vwcPercent).toBe(24.6);
    expect(rejected[0].line).toBe(4);
  });

  it("refuses a file with the wrong header and classifies moisture", () => {
    expect(() => parseSondeLog("probe,timestamp\n")).toThrow(ProbeFileError);
    expect(classifyMoisture("green", 24)).toBe("target");
    expect(classifyMoisture("green", 41)).toBe("saturated");
  });
});
