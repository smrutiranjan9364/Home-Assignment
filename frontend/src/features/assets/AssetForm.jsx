import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { api } from "../../api/client";
import { Modal } from "../../components/Modal";
import { Form } from "../../components/Form";
import { ErrorMessage } from "../../components/ErrorMessage";

export function AssetForm({ asset, onClose }) {
  const { me, refresh, toast } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    if (!asset)
      body.current_zone = body.current_zone ? Number(body.current_zone) : null;
    setBusy(true);
    try {
      await api(asset ? `assets/${asset.id}/` : "assets/", {
        method: asset ? "PATCH" : "POST",
        body,
      });
      refresh();
      toast(asset ? "Asset updated" : "Asset added");
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={asset ? "Edit asset" : "Add an asset"} onClose={onClose}>
      <Form onSubmit={submit}>
        <div className="form-grid">
          <label>
            <span className="label-text">
              Asset name
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="name"
              required
              maxLength={120}
              defaultValue={asset?.name}
            />
          </label>
          <label>
            <span className="label-text">
              RFID tag ID
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="tag_id"
              required
              maxLength={80}
              defaultValue={asset?.tag_id}
              placeholder="TAG-0051"
            />
          </label>
          <label>
            <span className="label-text">
              Category
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              name="category"
              aria-label="Category"
              list="categories"
              required
              maxLength={80}
              defaultValue={asset?.category}
            />
            <datalist id="categories">
              <option>Tools</option>
              <option>Gauges</option>
              <option>Laptops</option>
            </datalist>
          </label>
          <label>
            Assigned to
            <input
              name="assigned_to"
              maxLength={120}
              defaultValue={asset?.assigned_to}
            />
          </label>
          {!asset && (
            <label>
              <span className="label-text">
                Initial zone
                {me.scope !== "all" && (
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                )}
              </span>
              <select name="current_zone" required={me.scope !== "all"}>
                <option value="">Unassigned</option>
                {me.zones.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <ErrorMessage error={error} />
        <div className="form-actions">
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" disabled={busy}>
            {busy ? "Saving…" : "Save asset"}
          </button>
        </div>
      </Form>
    </Modal>
  );
}
