import { useState } from "react";
import { useApp } from "../../context/AppContext";
import { api, items } from "../../api/client";
import { Play, Send, TriangleAlert } from "lucide-react";
import { ErrorMessage } from "../../components/ErrorMessage";

const FAULTS = [
  ["bad_rssi", "Bad signal strength (RSSI 999)"],
  ["unknown_tag", "Unregistered tag"],
  ["unknown_reader", "Unregistered reader"],
  ["topic_mismatch", "Reader differs from MQTT topic"],
  ["future_ts", "Timestamp in the future"],
  ["old_ts", "Timestamp two days old"],
  ["no_timezone", "Timestamp without timezone"],
  ["malformed_json", "Malformed JSON"],
];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* Stands in for a physical reader: publishes a real MQTT scan, which the normal pipeline then processes. */
export function SimulatorPanel({ readers, zones, tags, focus, setFocus }) {
  const { toast } = useApp();
  const [reader, setReader] = useState(""),
    [rssi, setRssi] = useState(-50),
    [fault, setFault] = useState(FAULTS[0][0]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const list = items(readers),
    // Readers in zone order (Stores, Shop Floor, Dispatch) so "walk" follows the physical route.
    route = items(zones)
      .map((z) => list.find((r) => r.zone === z.id))
      .filter(Boolean),
    chosen = reader || list[0]?.reader_id || "";
  async function send(body, done) {
    setError("");
    setBusy(true);
    try {
      await api("simulator/scan/", { method: "POST", body });
      if (done) toast(done);
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
    return true;
  }
  const scan = (e) => {
    e.preventDefault();
    send(
      { reader_id: chosen, tag_id: focus, rssi: Number(rssi) },
      `${focus} scanned at ${chosen}`,
    );
  };
  async function walk() {
    setBusy(true);
    for (const r of route) {
      const ok = await send(
        { reader_id: r.reader_id, tag_id: focus, rssi: -48 },
        `${focus} → ${r.zone_name}`,
      );
      if (!ok) break;
      setBusy(true);
      if (r !== route[route.length - 1]) await sleep(3500);
    }
    setBusy(false);
  }
  return (
    <section className="panel sim-panel" aria-label="Reader simulator">
      <div className="panel-heading">
        <div>
          <h2>Reader simulator</h2>
          <p>
            Acts as the RFID reader: sends tag ID, signal strength and place
          </p>
        </div>
        <Play size={20} />
      </div>
      <ErrorMessage error={error} />
      <form className="sim-form" onSubmit={scan}>
        <label>
          Tag ID
          <input
            list="sim-tags"
            value={focus}
            onChange={(e) => setFocus(e.target.value.trim())}
            required
            maxLength={80}
          />
          <datalist id="sim-tags">
            {tags.map((t) => (
              <option key={t} value={t} />
            ))}
          </datalist>
        </label>
        <label>
          Reader (location)
          <select value={chosen} onChange={(e) => setReader(e.target.value)}>
            {list.map((r) => (
              <option key={r.id} value={r.reader_id}>
                {r.reader_id} · {r.zone_name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Signal (RSSI dBm)
          <input
            type="number"
            min="-150"
            max="0"
            value={rssi}
            onChange={(e) => setRssi(e.target.value)}
          />
        </label>
        <div className="sim-actions">
          <button className="button primary" disabled={busy || !focus}>
            <Send size={16} />
            Send scan
          </button>
          <button
            type="button"
            className="button"
            disabled={busy || !focus || route.length < 2}
            onClick={walk}
          >
            <Play size={16} />
            Walk through zones
          </button>
        </div>
      </form>
      <div className="sim-fault">
        <label>
          Test invalid data
          <select value={fault} onChange={(e) => setFault(e.target.value)}>
            {FAULTS.map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button"
          disabled={busy}
          onClick={() =>
            send(
              { fault, reader_id: chosen, tag_id: focus || "TAG-0001" },
              "Invalid scan sent",
            )
          }
        >
          <TriangleAlert size={16} />
          Send invalid scan
        </button>
      </div>
    </section>
  );
}
