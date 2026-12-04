import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import type { Area, ApplicationCategory, ApplicationRecord, StaffMember } from "../../server/src/types";
import { ApiError, fetchStaff, postApplication } from "./api";

/** Mirrors the limits enforced by the server so the form can warn before submitting. */
const CATEGORY_HINTS: Record<ApplicationCategory, { maxRate: number; unit: string; reentryHours: number }> = {
  fertiliser: { maxRate: 400, unit: "kg", reentryHours: 4 },
  fungicide: { maxRate: 5, unit: "L", reentryHours: 12 },
  herbicide: { maxRate: 4, unit: "L", reentryHours: 24 },
  insecticide: { maxRate: 3, unit: "L", reentryHours: 24 },
  wetting_agent: { maxRate: 20, unit: "L", reentryHours: 2 },
  growth_regulator: { maxRate: 1.5, unit: "L", reentryHours: 12 },
};

const EMPTY = {
  area: "green" as Area, holeNumber: "", category: "fungicide" as ApplicationCategory, productName: "",
  ratePerHa: "", areaHa: "", nitrogenKgPerHa: "", windSpeedMs: "", applicatorId: "", notes: "",
};
type FormState = typeof EMPTY;

const toNumber = (v: string) => (v.trim() === "" ? null : Number(v));

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label>{label} {children}</label>;
}

export function ApplicationForm({ onSaved }: { onSaved?: (record: ApplicationRecord) => void }) {
  const [form, setForm] = useState<FormState>(EMPTY);
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [saved, setSaved] = useState<ApplicationRecord | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchStaff()
      .then((all) => setStaff(all.filter((s) => s.holdsSprayTicket)))
      .catch(() => setProblems(["Could not load the list of ticket holders"]));
  }, []);

  const hint = CATEGORY_HINTS[form.category];
  const rate = toNumber(form.ratePerHa);
  const overRate = rate !== null && rate > hint.maxRate;
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((prev) => ({ ...prev, [key]: value }));
  const text = (key: keyof FormState) => ({ value: form[key], onChange: (e: { target: { value: string } }) => set(key, e.target.value as never) });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setProblems([]);
    setSaved(null);
    try {
      const record = await postApplication({
        appliedAt: new Date().toISOString(), area: form.area, holeNumber: toNumber(form.holeNumber),
        category: form.category, productName: form.productName, ratePerHa: rate, areaHa: toNumber(form.areaHa),
        nitrogenKgPerHa: toNumber(form.nitrogenKgPerHa), windSpeedMs: toNumber(form.windSpeedMs),
        applicatorId: toNumber(form.applicatorId), notes: form.notes,
      });
      setSaved(record);
      setForm(EMPTY);
      onSaved?.(record);
    } catch (err) {
      if (err instanceof ApiError) setProblems(err.details.length > 0 ? err.details : [err.message]);
      else setProblems(["Could not reach the planner server"]);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="application-title">
      <h2 id="application-title">Record an application</h2>
      <Field label="Area">
        <select {...text("area")}>
          {(["green", "tee", "fairway", "rough"] as Area[]).map((a) => <option key={a}>{a}</option>)}
        </select>
      </Field>
      <Field label="Hole"><input type="number" min={1} max={18} {...text("holeNumber")} /></Field>
      <Field label="Product type">
        <select {...text("category")}>
          {Object.keys(CATEGORY_HINTS).map((c) => <option key={c} value={c}>{c.replace("_", " ")}</option>)}
        </select>
      </Field>
      <Field label="Product name"><input required {...text("productName")} /></Field>
      <Field label={`Rate (${hint.unit}/ha)`}><input type="number" step="0.01" min={0} required {...text("ratePerHa")} /></Field>
      {overRate && <p className="warning">Maximum rate for this product type is {hint.maxRate} {hint.unit}/ha.</p>}
      <Field label="Area treated (ha)"><input type="number" step="0.01" min={0} required {...text("areaHa")} /></Field>
      {form.category === "fertiliser" ? (
        <Field label="Nitrogen (kg N/ha)"><input type="number" step="0.1" min={0} required {...text("nitrogenKgPerHa")} /></Field>
      ) : (
        <Field label="Wind speed (m/s)"><input type="number" step="0.1" min={0} {...text("windSpeedMs")} /></Field>
      )}
      <Field label="Applied by">
        <select required {...text("applicatorId")}>
          <option value="">Choose...</option>
          {staff.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </Field>
      <Field label="Notes"><textarea {...text("notes")} /></Field>

      <p>Re-entry interval for this product type: {hint.reentryHours} hours.</p>
      {problems.length > 0 && <ul role="alert" className="error">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      {saved && <p role="status">Saved. Keep off the {saved.area} until {new Date(saved.reentryUntil).toLocaleString()}.</p>}
      <button type="submit" disabled={submitting || overRate}>{submitting ? "Saving..." : "Save application"}</button>
    </form>
  );
}
