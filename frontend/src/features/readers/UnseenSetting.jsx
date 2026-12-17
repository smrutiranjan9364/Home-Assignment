import { useApp } from "../../context/AppContext";
import { useData } from "../../hooks/index";
import { useEffect, useState } from "react";
import { can } from "../../lib/utils";
import { api } from "../../api/client";
import { ErrorMessage } from "../../components/ErrorMessage";

export function UnseenSetting() {
  const { me, revision, toast } = useApp();
  const result = useData("settings/", revision);
  const [minutes, setMinutes] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const current = result.data?.unseen_seconds;
  useEffect(() => {
    if (current) setMinutes(String(Math.round((current / 60) * 100) / 100));
  }, [current]);
  const canEdit = can(me, "infrastructure.manage");
  async function save(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("settings/", {
        method: "PUT",
        body: { unseen_seconds: Math.round(Number(minutes) * 60) },
      });
      toast("Unseen threshold saved");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  if (!current) return null;
  return (
    <section className="panel" aria-label="Unseen threshold">
      <h2>Unseen alert threshold</h2>
      <p>
        An asset becomes "unseen" after this many minutes without a scan
        (default {Math.round(result.data.default_unseen_seconds / 60)}).
      </p>
      <ErrorMessage error={error} />
      <form onSubmit={save} className="inline-form" noValidate>
        <label>
          Minutes
          <input
            type="number"
            min="0.5"
            step="0.5"
            value={minutes}
            disabled={!canEdit}
            onChange={(e) => setMinutes(e.target.value)}
          />
        </label>
        {canEdit && (
          <button className="button primary" disabled={busy}>
            Save threshold
          </button>
        )}
      </form>
    </section>
  );
}
