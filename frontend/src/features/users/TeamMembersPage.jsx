import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { useData, usePageSize } from "../../hooks/index";
import { api, items } from "../../api/client";
import { PageHeading } from "../../components/PageHeading";
import {
  KeyRound,
  LockKeyhole,
  Pencil,
  Plus,
  Search,
  Unlock,
  UserCheck,
  Users,
} from "lucide-react";
import { ErrorMessage } from "../../components/ErrorMessage";
import { StatCard } from "../../components/StatCard";
import { EmptyState } from "../../components/EmptyState";
import { Pagination } from "../../components/Pagination";
import { Modal } from "../../components/Modal";
import { Form } from "../../components/Form";
import { can } from "../../lib/utils";

export function TeamMembersPage() {
  const { me, revision, refresh, toast } = useApp();
  const [page, setPage] = useState(1),
    [size] = usePageSize(),
    [search, setSearch] = useState(""),
    [roleFilter, setRoleFilter] = useState(""),
    [status, setStatus] = useState(""),
    result = useData(
      `users/?${new URLSearchParams({ page, page_size: size, search, role: roleFilter, status })}`,
      revision,
    ),
    stats = useData("users/summary/", revision),
    roles = useData("roles/", revision),
    [modal, setModal] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget),
      body = Object.fromEntries(form);
    body.role = Number(body.role);
    body.zones = form.getAll("zones").map(Number);
    if (modal.id) body.is_active = form.has("is_active");
    setBusy(true);
    try {
      await api(`users/${modal.id ? modal.id + "/" : ""}`, {
        method: modal.id ? "PATCH" : "POST",
        body,
      });
      setModal(null);
      refresh();
      toast("Team member saved");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function control(id, action) {
    setBusy(true);
    try {
      await api(`users/${id}/controls/`, { method: "POST", body: { action } });
      refresh();
      toast("Account control applied");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="The people behind the moves."
        text="Manage accounts, roles, and zone assignments."
      >
        <button
          className="button primary"
          onClick={() => {
            setError("");
            setModal({});
          }}
        >
          <Plus size={17} />
          Add member
        </button>
      </PageHeading>
      <ErrorMessage error={result.error || roles.error || (!modal && error)} />
      <div className="stats">
        <StatCard
          title="Team members"
          value={stats.data?.total ?? "—"}
          icon={Users}
          note="Accounts in this workspace"
        />
        <StatCard
          title="Active"
          value={stats.data?.active ?? "—"}
          icon={UserCheck}
          note="Able to sign in"
          green
        />
        <StatCard
          title="Locked"
          value={stats.data?.locked ?? "—"}
          icon={LockKeyhole}
          note="After 5 failed sign-ins"
          amber={!!stats.data?.locked}
        />
        <StatCard
          title="Password reset"
          value={stats.data?.reset ?? "—"}
          icon={KeyRound}
          note="Waiting for a new password"
          amber={!!stats.data?.reset}
        />
      </div>
      <div className="panel table-panel">
        <div className="table-toolbar">
          <div className="search-field">
            <Search size={18} />
            <input
              aria-label="Search members"
              placeholder="Search name, username, or email…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <select
            aria-label="Filter role"
            value={roleFilter}
            onChange={(e) => {
              setRoleFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All roles</option>
            {items(roles.data).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
            <option value="locked">Locked</option>
            <option value="reset">Password reset pending</option>
          </select>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Member</th>
                <th>Role</th>
                <th>Zones</th>
                <th>Status</th>
                <th className="th-actions">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items(result.data).map((u) => {
                const zoneNames = u.zones.map(
                    (id) => me.zones.find((z) => z.id === id)?.name || `#${id}`,
                  ),
                  allZones =
                    zoneNames.length > 0 &&
                    zoneNames.length === me.zones.length;
                return (
                  <tr key={u.id}>
                    <td className="cell-title">
                      <div className="member-cell">
                        <span className={`member-avatar tone-${u.id % 6}`}>
                          {(u.first_name || u.username)
                            .slice(0, 2)
                            .toUpperCase()}
                        </span>
                        <span>
                          <strong>
                            {u.first_name || u.username}
                            {u.id === me.id && <em className="you-tag">You</em>}
                          </strong>
                          <small>{u.email || `@${u.username}`}</small>
                        </span>
                      </div>
                    </td>
                    <td data-label="Role">
                      <span className={`role-pill tone-${u.role % 6}`}>
                        {u.role_name}
                      </span>
                    </td>
                    <td data-label="Zones">
                      <div className="chip-row">
                        {allZones ? (
                          <span className="chip all">All zones</span>
                        ) : zoneNames.length ? (
                          zoneNames.map((n) => (
                            <span className="chip" key={n}>
                              {n}
                            </span>
                          ))
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </div>
                    </td>
                    <td data-label="Status">
                      <div className="status-stack">
                        <span
                          className={`status-pill ${
                            u.locked ? "amber" : u.is_active ? "green" : "gray"
                          }`}
                        >
                          <span className="dot" />
                          {u.locked
                            ? "Locked"
                            : u.is_active
                              ? "Active"
                              : "Inactive"}
                        </span>
                        {u.must_reset_password && (
                          <small>Password reset required</small>
                        )}
                      </div>
                    </td>
                    <td className="cell-action">
                      {u.id !== me.id ? (
                        <div className="row-actions icon-actions">
                          <button
                            className="icon-action"
                            title="Edit member"
                            aria-label={`Edit ${u.username}`}
                            onClick={() => {
                              setError("");
                              setModal(u);
                            }}
                          >
                            <Pencil size={16} />
                            <span>Edit</span>
                          </button>
                          {u.locked && (
                            <button
                              className="icon-action"
                              title="Unlock account"
                              aria-label={`Unlock ${u.username}`}
                              disabled={busy}
                              onClick={() => control(u.id, "unlock")}
                            >
                              <Unlock size={16} />
                              <span>Unlock</span>
                            </button>
                          )}
                          <button
                            className="icon-action"
                            title="Force password reset"
                            aria-label={`Force password reset for ${u.username}`}
                            disabled={busy}
                            onClick={() => {
                              if (
                                confirm(
                                  `Require ${u.username} to change their password?`,
                                )
                              )
                                control(u.id, "force_reset");
                            }}
                          >
                            <KeyRound size={16} />
                            <span>Reset</span>
                          </button>
                        </div>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {!items(result.data).length && (
          <EmptyState>
            {result.loading
              ? "Loading members…"
              : "No members match your filters."}
          </EmptyState>
        )}
        <Pagination data={result.data} page={page} setPage={setPage} />
      </div>
      {modal && (
        <Modal
          title={modal.id ? "Edit member" : "Add member"}
          onClose={() => setModal(null)}
        >
          <Form onSubmit={submit}>
            <div className="form-grid">
              {!modal.id && (
                <>
                  <label>
                    <span className="label-text">
                      Username
                      <i className="req" aria-hidden="true">
                        *
                      </i>
                    </span>
                    <input name="username" required maxLength={150} />
                  </label>
                  <label>
                    <span className="label-text">
                      Temporary password
                      <i className="req" aria-hidden="true">
                        *
                      </i>
                    </span>
                    <input
                      name="password"
                      type="password"
                      autoComplete="new-password"
                      minLength={8}
                      required
                    />
                  </label>
                </>
              )}
              <label>
                Name
                <input name="first_name" defaultValue={modal.first_name} />
              </label>
              <label>
                Email
                <input type="email" name="email" defaultValue={modal.email} />
              </label>
              <label>
                <span className="label-text">
                  Role
                  <i className="req" aria-hidden="true">
                    *
                  </i>
                </span>
                <select name="role" defaultValue={modal.role || ""} required>
                  <option value="" disabled>
                    Select role
                  </option>
                  {items(roles.data)
                    .filter(
                      (r) =>
                        can(me, "role.manage") ||
                        (!r.protected &&
                          !r.permissions.includes("role.manage")),
                    )
                    .map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                </select>
              </label>
            </div>
            <fieldset>
              <legend>Assigned zones</legend>
              {me.zones.map((z) => (
                <label className="checkbox" key={z.id}>
                  <input
                    name="zones"
                    type="checkbox"
                    value={z.id}
                    defaultChecked={modal.zones?.includes(z.id)}
                  />
                  {z.name}
                </label>
              ))}
            </fieldset>
            {modal.id && (
              <label className="checkbox">
                <input
                  name="is_active"
                  type="checkbox"
                  defaultChecked={modal.is_active}
                />
                Account active
              </label>
            )}
            <ErrorMessage error={error} />
            <div className="form-actions">
              <button className="button primary" disabled={busy}>
                Save member
              </button>
            </div>
          </Form>
        </Modal>
      )}
    </>
  );
}
