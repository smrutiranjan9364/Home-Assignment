import { useApp } from "../../context/AppContext";
import { useData } from "../../hooks/index";
import { useState } from "react";
import { api, items } from "../../api/client";
import { PageHeading } from "../../components/PageHeading";
import { can, dateTime } from "../../lib/utils";
import { Boxes, MapPin, Plus, Wifi, WifiOff } from "lucide-react";
import { ErrorMessage } from "../../components/ErrorMessage";
import { UnseenSetting } from "./UnseenSetting";
import { RejectedScans } from "../../components/RejectedScans";
import { Badge } from "../../components/Badge";
import { Modal } from "../../components/Modal";
import { Form } from "../../components/Form";

export function ReadersPage() {
  const { me, revision, refresh, toast, reloadMe } = useApp();
  const readers = useData("readers/", revision),
    zones = useData("zones/", revision);
  const [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    if (body.zone) body.zone = Number(body.zone);
    setBusy(true);
    try {
      await api(`${modal.kind}/${modal.item ? modal.item.id + "/" : ""}`, {
        method: modal.item ? "PATCH" : "POST",
        body,
      });
      refresh();
      await reloadMe();
      setModal(null);
      toast("Infrastructure saved");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  function open(kind, item) {
    setError("");
    setModal({ kind, item });
  }
  return (
    <>
      <PageHeading
        title="Connected to the floor."
        text="Reader health is based on heartbeats. Readers go offline after 90 seconds of silence."
      >
        {can(me, "infrastructure.manage") && (
          <>
            <button className="button" onClick={() => open("zones")}>
              Add zone
            </button>
            <button className="button primary" onClick={() => open("readers")}>
              <Plus size={17} />
              Add reader
            </button>
          </>
        )}
      </PageHeading>
      <ErrorMessage error={readers.error || zones.error} />
      <UnseenSetting />
      <div className="zone-grid">
        {items(readers.data).map((r) => (
          <section className="panel reader-card" key={r.id}>
            <span className={`reader-icon ${r.online ? "" : "offline"}`}>
              {r.online ? <Wifi size={28} /> : <WifiOff size={28} />}
            </span>
            <Badge tone={r.online ? "green" : "gray"}>
              {r.online ? "Online" : "Offline"}
            </Badge>
            <h2>{r.reader_id}</h2>
            <p>
              <MapPin size={15} />
              {r.zone_name}
            </p>
            <div className="reader-last">
              LAST HEARTBEAT<strong>{dateTime(r.last_heartbeat)}</strong>
            </div>
            {can(me, "infrastructure.manage") && (
              <button
                className="button full"
                onClick={() => open("readers", r)}
              >
                Edit reader
              </button>
            )}
          </section>
        ))}
      </div>
      <div className="section-title">
        <h2>Factory zones</h2>
      </div>
      <div className="panel">
        {items(zones.data).map((z) => (
          <div className="reader-row" key={z.id}>
            <Boxes size={20} />
            <div>
              <strong>{z.name}</strong>
              <small>Zone ID: {z.id}</small>
            </div>
            {can(me, "infrastructure.manage") && (
              <button className="button" onClick={() => open("zones", z)}>
                Edit
              </button>
            )}
          </div>
        ))}
      </div>
      {can(me, "infrastructure.manage") && <RejectedScans />}
      {modal && (
        <Modal
          title={`${modal.item ? "Edit" : "Add"} ${modal.kind === "zones" ? "zone" : "reader"}`}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            {modal.kind === "zones" ? (
              <label>
                <span className="label-text">
                  Zone name
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <input
                  name="name"
                  defaultValue={modal.item?.name}
                  required
                  maxLength={80}
                />
              </label>
            ) : (
              <>
                <label>
                  <span className="label-text">
                    Reader ID
                    <i className="req" aria-hidden="true">
                      *
                    </i>
                  </span>
                  <input
                    name="reader_id"
                    defaultValue={modal.item?.reader_id}
                    required
                    maxLength={80}
                  />
                </label>
                <label>
                  <span className="label-text">
                    Zone
                    <i className="req" aria-hidden="true">
                      *
                    </i>
                  </span>
                  <select name="zone" defaultValue={modal.item?.zone} required>
                    {items(zones.data).map((z) => (
                      <option key={z.id} value={z.id}>
                        {z.name}
                      </option>
                    ))}
                  </select>
                </label>
              </>
            )}
            <ErrorMessage error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
