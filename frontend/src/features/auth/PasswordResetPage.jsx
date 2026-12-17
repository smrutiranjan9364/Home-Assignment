import { useApp } from "../../context/AppContext";
import { useState } from "react";
import { api } from "../../api/client";
import { Brand } from "../../components/Brand";
import { Form } from "../../components/Form";
import { ErrorMessage } from "../../components/ErrorMessage";

export function PasswordResetPage() {
  const { reloadMe } = useApp();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    try {
      await api("me/", { method: "POST", body });
      await reloadMe();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="reset">
      <Brand />
      <Form className="panel" onSubmit={submit}>
        <h1>Choose a new password</h1>
        <p>Your administrator requires a password change before continuing.</p>
        <label>
          <span className="label-text">
            Current password
            <i className="req" aria-hidden="true">
              *
            </i>
          </span>
          <input
            name="current_password"
            type="password"
            autoComplete="current-password"
            required
          />
        </label>
        <label>
          <span className="label-text">
            New password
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
        <ErrorMessage error={error} />
        <button className="button primary" disabled={busy}>
          Update password
        </button>
      </Form>
    </div>
  );
}
