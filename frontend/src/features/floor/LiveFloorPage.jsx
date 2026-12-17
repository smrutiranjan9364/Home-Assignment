import { useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { useData } from "../../hooks";
import { items, timeAgo } from "../../api/client";
import { can } from "../../lib/utils";
import { PageHeading } from "../../components/PageHeading";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Badge } from "../../components/Badge";
import { EmptyState } from "../../components/EmptyState";
import { RejectedScans } from "../../components/RejectedScans";
import { SimulatorPanel } from "./SimulatorPanel";
import { ArrowRight, MoveRight, Radio } from "lucide-react";

const FRESH_MS = 20000;

export function LiveFloorPage() {
  const { me, revision } = useApp();
  const zones = useData("zones/summary/", revision),
    readers = useData("readers/", revision),
    feed = useData("zones/recent/", revision),
    settings = useData("settings/", revision);
  const [focus, setFocus] = useState(""),
    [, tick] = useState(0);
  // Re-render every few seconds so "just moved" highlights fade and times stay current.
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 5000);
    return () => clearInterval(t);
  }, []);
  const board = zones.data || [],
    devices = items(readers.data),
    moves = feed.data || [],
    // Highlight only assets that moved recently, so the floor shows where the action is.
    fresh = new Set(
      moves
        .filter((m) => Date.now() - new Date(m.timestamp) < FRESH_MS)
        .map((m) => m.asset),
    ),
    all = board.flatMap((z) => z.assets.map((a) => ({ ...a, zone: z }))),
    tags = all.map((a) => a.tag_id),
    tracked = all.find((a) => a.tag_id === focus);
  const showSim =
    can(me, "infrastructure.manage") && settings.data?.simulator_controls;
  return (
    <>
      <PageHeading
        eyebrow="FACTORY WORKSPACE"
        title="Live floor"
        text="Where every tagged asset is right now. A tag moves when a reader in another zone sees it."
      />
      <ErrorMessage error={zones.error || readers.error || feed.error} />
      {focus && (
        <div className="track-banner" role="status">
          {tracked ? (
            <>
              <strong>{tracked.name}</strong> ({tracked.tag_id}) is in{" "}
              <strong>{tracked.zone.name}</strong> · last seen{" "}
              {timeAgo(tracked.last_seen)}
            </>
          ) : (
            <>No active asset has tag “{focus}”.</>
          )}
        </div>
      )}
      <div className="floor-map">
        {board.map((zone, i) => {
          const reader = devices.find((r) => r.zone === zone.id);
          return (
            <div className="floor-step" key={zone.id}>
              <section className={`floor-zone zone-${i % 3}`}>
                <header>
                  <div>
                    <h2>{zone.name}</h2>
                    <small>
                      <Radio size={13} />
                      {reader
                        ? `${reader.reader_id} · ${reader.online ? "online" : "offline"}`
                        : "No reader"}
                    </small>
                  </div>
                  <strong>{zone.count}</strong>
                </header>
                <div className="floor-tags">
                  {zone.assets.map((a) => (
                    <button
                      key={a.id}
                      className={`floor-tag ${fresh.has(a.id) ? "just-moved" : ""} ${a.tag_id === focus ? "tracked" : ""} ${a.unseen ? "unseen" : ""}`}
                      title={`${a.name} · ${a.tag_id} · ${timeAgo(a.last_seen)}`}
                      onClick={() => setFocus(a.tag_id)}
                    >
                      {a.tag_id.replace(/^TAG-0*/, "#")}
                    </button>
                  ))}
                  {!zone.assets.length && (
                    <EmptyState>No assets here.</EmptyState>
                  )}
                </div>
              </section>
              {i < board.length - 1 && (
                <ArrowRight className="floor-arrow" size={22} aria-hidden />
              )}
            </div>
          );
        })}
      </div>
      <p className="floor-legend">
        <span className="floor-tag just-moved">#1</span> moved in the last 20 s
        <span className="floor-tag unseen">#2</span> not seen recently
        <span className="floor-tag tracked">#3</span> tracked · click any tag to
        follow it
      </p>
      <div className="floor-lower">
        <section className="panel" aria-label="Recent movements">
          <div className="panel-heading">
            <div>
              <h2>Recent movements</h2>
              <p>Each row is a tag seen in a different zone</p>
            </div>
            <MoveRight size={20} />
          </div>
          {moves.map((m) => (
            <div className="move-row" key={m.id}>
              <strong>{m.tag_id}</strong>
              <span>{m.asset_name}</span>
              <span className="move-path">
                {m.from_zone || "Unplaced"} <ArrowRight size={14} />{" "}
                {m.to_zone || "Unplaced"}
              </span>
              <Badge tone={m.source === "rfid" ? "green" : "gray"}>
                {m.source === "rfid" ? "Reader" : "Manual"}
              </Badge>
              <small>{timeAgo(m.timestamp)}</small>
            </div>
          ))}
          {!moves.length && <EmptyState>No movements yet.</EmptyState>}
        </section>
        <div className="floor-side">
          {showSim && (
            <SimulatorPanel
              readers={readers.data}
              zones={zones.data}
              tags={tags}
              focus={focus}
              setFocus={setFocus}
            />
          )}
          {can(me, "infrastructure.manage") && <RejectedScans />}
        </div>
      </div>
    </>
  );
}
