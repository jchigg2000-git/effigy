// The yard sheet an inspector reads at the hive stand, one row per colony.
import { useEffect, useState } from "react";
import { getYardSheet, retireHive, HivebookError, type YardRow } from "../api/client";

interface YardSheetProps {
  apiaryCode: string;
  refreshKey: number;
  onPickHive: (hiveTag: string) => void;
}

const SWARM_WARN = 6;

function riskClass(row: YardRow): string {
  if (!row.queenRight) return "row row-queenless";
  if (row.swarmRisk >= SWARM_WARN) return "row row-swarm";
  return "row";
}

export function YardSheet({ apiaryCode, refreshKey, onPickHive }: YardSheetProps) {
  const [rows, setRows] = useState<YardRow[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [onlyActionable, setOnlyActionable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getYardSheet(apiaryCode)
      .then((hives) => {
        if (!cancelled) {
          setRows(hives);
          setProblem(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) setProblem(err instanceof HivebookError ? err.message : "The yard sheet could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [apiaryCode, refreshKey]);

  async function retire(hiveTag: string) {
    if (!window.confirm(`Retire hive ${hiveTag}? Its history is kept.`)) return;
    try {
      await retireHive(hiveTag);
      setRows((current) => current.filter((row) => row.hiveTag !== hiveTag));
    } catch (err) {
      setProblem(err instanceof HivebookError ? err.message : "The hive could not be retired.");
    }
  }

  if (problem !== null) {
    return <p role="alert">{problem}</p>;
  }

  const shown = onlyActionable ? rows.filter((row) => !row.advice.endsWith("no action")) : rows;
  const queenless = rows.filter((row) => !row.queenRight).length;

  return (
    <section className="yard-sheet">
      <header>
        <h2>Yard sheet: {apiaryCode}</h2>
        <p>
          {rows.length} colonies, {queenless} queenless
        </p>
        <label>
          <input
            type="checkbox"
            checked={onlyActionable}
            onChange={(e) => setOnlyActionable(e.target.checked)}
          />
          Only hives that need work
        </label>
      </header>
      <table>
        <thead>
          <tr>
            <th>Hive</th>
            <th>Inspected</th>
            <th>Mites per 100</th>
            <th>Swarm risk</th>
            <th>Winter stores</th>
            <th>Advice</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {shown.map((row) => (
            <tr key={row.hiveTag} className={riskClass(row)}>
              <td>
                <button type="button" className="link" onClick={() => onPickHive(row.hiveTag)}>
                  {row.hiveTag}
                </button>
              </td>
              <td>{row.inspectedAt}</td>
              <td>{row.mitesPer100.toFixed(1)}</td>
              <td>{row.swarmRisk}</td>
              <td>{row.winterReady ? "ready" : "feed"}</td>
              <td>{row.advice}</td>
              <td>
                <button type="button" onClick={() => retire(row.hiveTag)}>
                  Retire
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
