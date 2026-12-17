import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData, usePageSize } from "../../hooks/index";
import { api, items, timeAgo } from "../../api/client";
import { PageHeading } from "../../components/PageHeading";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Bell } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "../../components/Badge";
import { can } from "../../lib/utils";
import { EmptyState } from "../../components/EmptyState";
import { Pagination } from "../../components/Pagination";

export function AlertsPage() {
  const { me, revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(null),
    [size] = usePageSize();
  const result = useData(
    `assets/?unseen=true&page=${page}&page_size=${size}`,
    revision,
  );
  async function acknowledge(id) {
    setBusy(id);
    try {
      await api(`assets/${id}/acknowledge/`, { method: "POST" });
      refresh();
      toast("Alert acknowledged");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }
  return (
    <>
      <PageHeading
        title="Nothing out of sight."
        text="Assets that haven’t been detected within the configured unseen threshold."
      />
      <ErrorMessage error={result.error || error} />
      <div className="panel">
        {items(result.data).map((a) => (
          <div className="alert-row" key={a.id}>
            <span className="alert-icon">
              <Bell size={20} />
            </span>
            <div>
              <Link to={`/assets/${a.id}`}>
                <strong>{a.name}</strong>
              </Link>
              <small>
                {a.tag_id} · {a.zone_name || "Unassigned"} · Last seen{" "}
                {timeAgo(a.last_seen)}
              </small>
            </div>
            {a.alert_acknowledged_at ? (
              <Badge tone="gray">Acknowledged</Badge>
            ) : can(me, "alert.acknowledge") ? (
              <button
                className="button"
                disabled={busy === a.id}
                onClick={() => acknowledge(a.id)}
              >
                Acknowledge
              </button>
            ) : (
              <Badge tone="amber">Unseen</Badge>
            )}
          </div>
        ))}
        {!items(result.data).length && (
          <EmptyState>
            {result.loading
              ? "Loading alerts…"
              : "All clear. No unseen assets."}
          </EmptyState>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
    </>
  );
}
