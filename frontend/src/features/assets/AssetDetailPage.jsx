import { Link, useNavigate, useParams } from "react-router-dom";
import { useApp } from "../../context/AppContext";
import { useData, usePageSize } from "../../hooks/index";
import { useState } from "react";
import { api, items } from "../../api/client";
import { ErrorMessage } from "../../components/ErrorMessage";
import { EmptyState } from "../../components/EmptyState";
import { ArrowRight, ChevronLeft, Download, MapPin } from "lucide-react";
import { PageHeading } from "../../components/PageHeading";
import { can, dateTime } from "../../lib/utils";
import { Badge } from "../../components/Badge";
import { Form } from "../../components/Form";
import { Pagination } from "../../components/Pagination";
import { AssetForm } from "./AssetForm";

export function AssetDetailPage() {
  const { id } = useParams(),
    navigate = useNavigate();
  const { me, revision, refresh, toast } = useApp();
  const asset = useData(`assets/${id}/?active=all`, revision),
    [page, setPage] = useState(1),
    [size] = usePageSize(),
    history = useData(
      `assets/${id}/movements/?page=${page}&page_size=${size}&active=all`,
      revision,
    );
  const [edit, setEdit] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const a = asset.data;
  async function perform(action, body) {
    setBusy(true);
    setError("");
    try {
      await api(`assets/${id}/${action}/?active=all`, { method: "POST", body });
      toast("Asset updated");
      refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (!a)
    return (
      <>
        <ErrorMessage error={asset.error} />
        <EmptyState>
          {asset.loading
            ? "Loading asset…"
            : "Asset unavailable or outside your scope."}
        </EmptyState>
      </>
    );
  return (
    <>
      <Link className="back-link" to="/assets">
        <ChevronLeft size={16} />
        Back to assets
      </Link>
      <PageHeading
        eyebrow={a.tag_id}
        title={a.name}
        text={`${a.category} · Assigned to ${a.assigned_to || "no one"}`}
      >
        <button
          className="button"
          onClick={async () => {
            try {
              const r = await fetch(`/api/assets/${id}/label/?active=all`);
              if (!r.ok) throw new Error("Could not create label");
              const url = URL.createObjectURL(await r.blob());
              window.open(url, "_blank");
            } catch (e) {
              setError(e.message);
            }
          }}
        >
          <Download size={16} />
          QR label
        </button>
        {can(me, "asset.edit") && (
          <button className="button" onClick={() => setEdit(true)}>
            Edit asset
          </button>
        )}
        {can(me, "asset.deactivate") && a.active && (
          <button
            className="button danger"
            disabled={busy}
            onClick={() => {
              if (
                confirm(
                  "Deactivate this asset? Its movement history will be kept.",
                )
              )
                perform("deactivate");
            }}
          >
            Deactivate
          </button>
        )}
      </PageHeading>
      <ErrorMessage error={error || asset.error || history.error} />
      <div className="detail-grid">
        <section className="panel">
          <h2>Current location</h2>
          <div className="detail-location">
            <MapPin size={30} />
            <h3>{a.zone_name || "Checked out / unassigned"}</h3>
            <Badge tone={a.unseen ? "amber" : "green"}>
              {a.unseen ? "Unseen" : a.active ? "Tracked" : "Inactive"}
            </Badge>
          </div>
          <p>Last seen: {dateTime(a.last_seen)}</p>
          {can(me, "asset.move") && a.active && (
            <Form
              onSubmit={(e) => {
                e.preventDefault();
                const zone = new FormData(e.currentTarget).get("zone");
                perform("move", { zone: zone ? Number(zone) : null });
              }}
            >
              <label>
                Manual check-in / check-out
                <select name="zone" defaultValue="">
                  <option value="">Check out of factory</option>
                  {me.zones.map((z) => (
                    <option value={z.id} key={z.id}>
                      {z.name}
                    </option>
                  ))}
                </select>
              </label>
              <button className="button primary" disabled={busy}>
                <MapPin size={16} />
                Update location
              </button>
            </Form>
          )}
          {a.unseen && can(me, "alert.acknowledge") && (
            <button
              className="button"
              disabled={busy || !!a.alert_acknowledged_at}
              onClick={() => perform("acknowledge")}
            >
              {a.alert_acknowledged_at
                ? "Alert acknowledged"
                : "Acknowledge alert"}
            </button>
          )}
        </section>
        <section className="panel">
          <h2>Movement timeline</h2>
          <p>RFID detections and manual check-ins in your scope.</p>
          <div className="timeline">
            {items(history.data).map((m) => (
              <div className="timeline-item" key={m.id}>
                <span className="timeline-dot" />
                <div>
                  <strong>
                    {m.from_zone_name || "Unassigned"} <ArrowRight size={14} />{" "}
                    {m.to_zone_name || "Checked out"}
                  </strong>
                  <small>{dateTime(m.timestamp)}</small>
                  <span>
                    {m.source === "rfid"
                      ? "Detected by RFID reader"
                      : `Moved by ${m.actor_name || "user"}`}
                  </span>
                </div>
              </div>
            ))}
          </div>
          {!items(history.data).length && (
            <EmptyState>No visible movements recorded yet.</EmptyState>
          )}
          <Pagination data={history.data} page={page} setPage={setPage} />
        </section>
      </div>
      {edit && <AssetForm asset={a} onClose={() => setEdit(false)} />}
    </>
  );
}
