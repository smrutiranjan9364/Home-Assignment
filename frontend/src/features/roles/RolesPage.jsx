import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData } from "../../hooks/index";
import { api, items } from "../../api/client";
import { PageHeading } from "../../components/PageHeading";
import { Plus, ShieldCheck } from "lucide-react";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Badge } from "../../components/Badge";
import { Pagination } from "../../components/Pagination";
import { Modal } from "../../components/Modal";
import { Form } from "../../components/Form";

export function RolesPage() {
  const { revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    result = useData(`roles/?page=${page}`, revision),
    catalog = useData("roles/catalog/", revision),
    [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget),
      body = {
        name: form.get("name"),
        scope: form.get("scope"),
        permissions: form.getAll("permissions"),
      };
    setBusy(true);
    try {
      await api(`roles/${modal.id ? modal.id + "/" : ""}`, {
        method: modal.id ? "PATCH" : "POST",
        body,
      });
      refresh();
      toast("Role permissions saved");
      setModal(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Access, with intention."
        text="Permissions are stored as data. Create a role without changing application code."
      >
        <button
          className="button primary"
          onClick={() => {
            setError("");
            setModal({});
          }}
        >
          <Plus size={17} />
          Create role
        </button>
      </PageHeading>
      <ErrorMessage error={result.error || catalog.error} />
      <div className="role-grid">
        {items(result.data).map((r) => (
          <section className="panel role-card" key={r.id}>
            <ShieldCheck size={25} />
            <h2>{r.name}</h2>
            <Badge>{r.scope === "all" ? "All zones" : "Assigned zones"}</Badge>
            <p>{r.permissions.length} permissions enabled</p>
            <div className="permission-tags">
              {r.permissions.map((p) => (
                <span key={p}>{p}</span>
              ))}
            </div>
            <button
              className="button full"
              disabled={r.protected}
              onClick={() => {
                setError("");
                setModal(r);
              }}
            >
              {r.protected ? "Protected recovery role" : "Edit permissions"}
            </button>
          </section>
        ))}
      </div>
      <Pagination data={result.data} page={page} setPage={setPage} />
      {modal && (
        <Modal
          title={modal.id ? "Edit role" : "Create a custom role"}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            <div className="form-grid">
              <label>
                <span className="label-text">
                  Role name
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <input
                  name="name"
                  required
                  maxLength={80}
                  defaultValue={modal.name}
                />
              </label>
              <label>
                Data scope
                <select name="scope" defaultValue={modal.scope || "zones"}>
                  <option value="zones">Assigned zones only</option>
                  <option value="all">All zones</option>
                </select>
              </label>
            </div>
            <fieldset className="permissions-list">
              <legend>Permissions</legend>
              {items(catalog.data).map((p) => (
                <label className="checkbox" key={p.code}>
                  <input
                    type="checkbox"
                    name="permissions"
                    value={p.code}
                    defaultChecked={modal.permissions?.includes(p.code)}
                  />
                  <span>
                    <strong>{p.description}</strong>
                    <small>{p.code}</small>
                  </span>
                </label>
              ))}
            </fieldset>
            <ErrorMessage error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save role
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
