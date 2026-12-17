import { useApp } from "../context";
import { useData } from "../hooks";
import { timeAgo } from "../api";
import { ShieldAlert } from "lucide-react";
import { Badge } from "./Badge";
import { Empty } from "./Empty";
import { ErrorBox } from "./ErrorBox";

/* Messages the pipeline refused. Admin-only: the list is plant-wide, not zone-scoped. */
export function RejectedScans() {
  const { revision } = useApp();
  const rows = useData("rejected-scans/", revision);
  return (
    <section className="panel" aria-label="Rejected scans">
      <div className="panel-heading">
        <div>
          <h2>
            Rejected scans{" "}
            <span className="count">{rows.data?.length || 0}</span>
          </h2>
          <p>Bad or unknown messages are refused and kept here, never applied</p>
        </div>
        <ShieldAlert size={20} />
      </div>
      <ErrorBox error={rows.error} />
      {rows.data?.length ? (
        <div className="rejected-list">
          {rows.data.map((r) => (
            <div className="rejected-row" key={r.id}>
              <div>
                <Badge tone="amber">{r.reason}</Badge>
                <small>
                  {r.reader_id || "no reader"} · {r.tag_id || "no tag"} ·{" "}
                  {timeAgo(r.received_at)}
                </small>
              </div>
              <code title={r.payload}>{r.payload || "(empty)"}</code>
            </div>
          ))}
        </div>
      ) : (
        !rows.loading && <Empty>No rejected scans.</Empty>
      )}
    </section>
  );
}
