import { useApp } from "../context";
import { useState } from "react";
import { api } from "../api";
import { Modal } from "./Modal";
import { Form } from "./Form";
import { ErrorBox } from "./ErrorBox";
import { Upload } from "lucide-react";

export function ImportForm({ onClose }) {
  const { refresh, toast } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const result = await api("assets/import/", {
        method: "POST",
        body: new FormData(e.currentTarget),
      });
      refresh();
      toast(`${result.created} assets imported`);
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Import assets" onClose={onClose}>
      <Form onSubmit={submit}>
        <p>
          Upload a UTF-8 CSV with name, tag_id, category, assigned_to, and
          current_zone (zone ID). Required columns: name, tag_id, category.
        </p>
        <p>
          Up to 1,000 rows / 2 MB. The entire import is validated before any
          rows are saved.
        </p>
        <label>
          <span className="label-text">
            CSV file
            <i className="req" aria-hidden="true">
              *
            </i>
          </span>
          <input type="file" name="file" accept=".csv,text/csv" required />
        </label>
        <ErrorBox error={error} />
        <div className="form-actions">
          <button className="button primary" disabled={busy}>
            <Upload size={16} />
            {busy ? "Importing…" : "Import CSV"}
          </button>
        </div>
      </Form>
    </Modal>
  );
}
