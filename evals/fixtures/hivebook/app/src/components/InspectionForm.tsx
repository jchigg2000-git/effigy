// The card an inspector fills in beside the open hive. Numbers only where
// the paper card has numbers; the wash is entered as two counts.
import { useState, type FormEvent } from "react";
import { recordInspection, HivebookError, type NewInspection, type QueenStatus } from "../api/client";

interface InspectionFormProps {
  hiveTag: string;
  inspectorCall: string;
  onSaved: () => void;
  onCancel: () => void;
}

const QUEEN_CHOICES: { value: QueenStatus; label: string }[] = [
  { value: "seen", label: "Queen seen" },
  { value: "eggs_only", label: "Eggs, no queen seen" },
  { value: "absent", label: "No queen, no eggs" },
  { value: "supersedure_cells", label: "Supersedure cells" },
];

const MIN_WASH = 200;
const BOX_FRAMES = 10;

function wholeNumber(text: string): number {
  const n = Number.parseInt(text, 10);
  return Number.isNaN(n) ? 0 : n;
}

export function InspectionForm({ hiveTag, inspectorCall, onSaved, onCancel }: InspectionFormProps) {
  const [queen, setQueen] = useState<QueenStatus>("seen");
  const [broodFrames, setBroodFrames] = useState("0");
  const [honeyFrames, setHoneyFrames] = useState("0");
  const [boxes, setBoxes] = useState("1");
  const [mitesCounted, setMitesCounted] = useState("");
  const [beesInSample, setBeesInSample] = useState("300");
  const [swarmCells, setSwarmCells] = useState("0");
  const [syrupLitres, setSyrupLitres] = useState("0");
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const totalFrames = wholeNumber(boxes) * BOX_FRAMES;
  const overfull = wholeNumber(broodFrames) + wholeNumber(honeyFrames) > totalFrames;
  const washTooSmall = wholeNumber(beesInSample) < MIN_WASH;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (overfull) {
      setProblem(`Brood and honey frames add up to more than the ${totalFrames} in the hive.`);
      return;
    }
    const visit: NewInspection = {
      inspectedAt: new Date().toISOString(),
      queen,
      broodFrames: wholeNumber(broodFrames),
      honeyFrames: wholeNumber(honeyFrames),
      totalFrames,
      mitesCounted: wholeNumber(mitesCounted),
      beesInSample: wholeNumber(beesInSample),
      swarmCells: wholeNumber(swarmCells),
      syrupLitres: Number.parseFloat(syrupLitres) || 0,
      inspectorCall,
    };
    setSaving(true);
    setProblem(null);
    try {
      await recordInspection(hiveTag, visit);
      onSaved();
    } catch (err) {
      setProblem(err instanceof HivebookError ? err.message : "The inspection was not saved.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="inspection-form" onSubmit={submit}>
      <h2>Inspect hive {hiveTag}</h2>
      {problem !== null && <p role="alert">{problem}</p>}

      <fieldset>
        <legend>Queen</legend>
        {QUEEN_CHOICES.map((choice) => (
          <label key={choice.value}>
            <input
              type="radio"
              name="queen"
              checked={queen === choice.value}
              onChange={() => setQueen(choice.value)}
            />
            {choice.label}
          </label>
        ))}
      </fieldset>

      <label>
        Boxes on the stand
        <input inputMode="numeric" value={boxes} onChange={(e) => setBoxes(e.target.value)} />
      </label>
      <label>
        Frames of brood
        <input inputMode="numeric" value={broodFrames} onChange={(e) => setBroodFrames(e.target.value)} />
      </label>
      <label>
        Frames of capped honey
        <input inputMode="numeric" value={honeyFrames} onChange={(e) => setHoneyFrames(e.target.value)} />
      </label>
      <label>
        Swarm cells
        <input inputMode="numeric" value={swarmCells} onChange={(e) => setSwarmCells(e.target.value)} />
      </label>

      <fieldset>
        <legend>Alcohol wash</legend>
        <label>
          Mites counted
          <input inputMode="numeric" value={mitesCounted} onChange={(e) => setMitesCounted(e.target.value)} />
        </label>
        <label>
          Bees in the sample
          <input inputMode="numeric" value={beesInSample} onChange={(e) => setBeesInSample(e.target.value)} />
        </label>
        {washTooSmall && <p className="hint">Under {MIN_WASH} bees: the sheet will ask for a re-sample.</p>}
      </fieldset>

      <label>
        Syrup fed, litres
        <input inputMode="decimal" value={syrupLitres} onChange={(e) => setSyrupLitres(e.target.value)} />
      </label>

      <div className="actions">
        <button type="submit" disabled={saving || overfull}>
          {saving ? "Saving" : "Save inspection"}
        </button>
        <button type="button" onClick={onCancel} disabled={saving}>
          Close the hive
        </button>
      </div>
    </form>
  );
}
