// hivebook: the inspector's tablet. One yard at a time, sheet on the left,
// the open hive's card on the right.
import { useEffect, useRef, useState } from "react";
import { getFeedOrder, uploadYardFile, HivebookError, type FeedOrder } from "./api/client";
import { InspectionForm } from "./components/InspectionForm";
import { YardSheet } from "./components/YardSheet";

const YARDS = [
  { code: "MV", name: "Marlowe Vale home yard" },
  { code: "TQ", name: "Tarn Quarry out-apiary" },
  { code: "OB", name: "Orchard Bank" },
];

const CALL_KEY = "hivebook.inspectorCall";

export function App() {
  const [apiaryCode, setApiaryCode] = useState(YARDS[0].code);
  const [inspectorCall, setInspectorCall] = useState(() => window.localStorage.getItem(CALL_KEY) ?? "");
  const [openHive, setOpenHive] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [feedOrder, setFeedOrder] = useState<FeedOrder | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const filePicker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    window.localStorage.setItem(CALL_KEY, inspectorCall);
  }, [inspectorCall]);

  useEffect(() => {
    setFeedOrder(null);
    setOpenHive(null);
  }, [apiaryCode]);

  async function showFeedOrder() {
    try {
      setFeedOrder(await getFeedOrder(apiaryCode));
    } catch (err) {
      setNotice(err instanceof HivebookError ? err.message : "The feed order could not be worked out.");
    }
  }

  async function importYardFile(file: File | undefined) {
    if (!file) return;
    try {
      const result = await uploadYardFile(apiaryCode, file);
      setNotice(`Imported ${result.hives} hives and ${result.visits} visits from ${file.name}.`);
      setRefreshKey((n) => n + 1);
    } catch (err) {
      if (err instanceof HivebookError && err.line !== undefined) {
        setNotice(`${file.name}, line ${err.line}: ${err.message}`);
      } else {
        setNotice(err instanceof HivebookError ? err.message : "The yard file could not be imported.");
      }
    } finally {
      if (filePicker.current) filePicker.current.value = "";
    }
  }

  return (
    <div className="hivebook">
      <header className="top-bar">
        <h1>hivebook</h1>
        <label>
          Yard
          <select value={apiaryCode} onChange={(e) => setApiaryCode(e.target.value)}>
            {YARDS.map((yard) => (
              <option key={yard.code} value={yard.code}>
                {yard.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Your call
          <input
            value={inspectorCall}
            maxLength={4}
            placeholder="initials"
            onChange={(e) => setInspectorCall(e.target.value.toUpperCase())}
          />
        </label>
        <button type="button" onClick={showFeedOrder}>
          Autumn feed order
        </button>
        <button type="button" onClick={() => filePicker.current?.click()}>
          Import YDX
        </button>
        <input
          ref={filePicker}
          type="file"
          accept=".ydx,text/plain"
          hidden
          onChange={(e) => importYardFile(e.target.files?.[0])}
        />
      </header>

      {notice !== null && (
        <p className="notice" onClick={() => setNotice(null)}>
          {notice}
        </p>
      )}

      {feedOrder !== null && (
        <aside className="feed-order">
          <strong>{feedOrder.orderLitres.toFixed(1)} litres of 2:1 syrup</strong> for {feedOrder.lightHives} light
          hives; {feedOrder.fedSinceAugust.toFixed(1)} litres fed since the first of August.
        </aside>
      )}

      <main>
        <YardSheet apiaryCode={apiaryCode} refreshKey={refreshKey} onPickHive={setOpenHive} />
        {openHive !== null &&
          (inspectorCall === "" ? (
            <p className="hint">Enter your call before opening a hive.</p>
          ) : (
            <InspectionForm
              hiveTag={openHive}
              inspectorCall={inspectorCall}
              onSaved={() => {
                setOpenHive(null);
                setRefreshKey((n) => n + 1);
              }}
              onCancel={() => setOpenHive(null)}
            />
          ))}
      </main>
    </div>
  );
}
