import { useState } from "react";
import { api } from "../../api/client";
import { Brand } from "../../components/Brand";
import { ArrowRight, LockKeyhole, Radio } from "lucide-react";
import { Form } from "../../components/Form";
import { Badge } from "../../components/Badge";
import { ErrorMessage } from "../../components/ErrorMessage";

export function LoginPage({ onLogin }) {
  const [username, setUsername] = useState(""),
    [password, setPassword] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api("login/", {
        method: "POST",
        body: { username, password },
      });
      await onLogin();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <div className="login-story">
        <Brand />
        <div>
          <div className="eyebrow">EVERY ASSET. ONE CLEAR PICTURE.</div>
          <h1>
            Know where.
            <br />
            Know now.
          </h1>
          <p>
            Connect your factory floor to a clearer view of the things that keep
            it moving.
          </p>
          <div className="signal-art">
            <div />
            <div />
            <div />
            <Radio size={56} />
            <span className="signal-label">STORES → SHOP FLOOR → DISPATCH</span>
          </div>
        </div>
        <span className="login-foot">
          TrackPoint /{" "}
          {import.meta.env.DEV
            ? "Local development workspace"
            : "RFID asset tracking"}
        </span>
      </div>
      <div className="login-form">
        <Form onSubmit={submit}>
          <Badge tone="green">
            <span className="dot" /> DEVELOPMENT
          </Badge>
          <h2>Welcome back.</h2>
          <p>Sign in to your asset workspace.</p>
          <label>
            <span className="label-text">
              Username
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Your username"
            />
          </label>
          <label>
            <span className="label-text">
              Password
              <i className="req" aria-hidden="true">
                *
              </i>
            </span>
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <ErrorMessage error={error} />
          <button className="button primary full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in to workspace"}
            <ArrowRight size={18} />
          </button>
          <div className="login-help">
            <LockKeyhole size={17} />
            <span>
              Use a seeded demo account and the password set in your local .env
              file.
            </span>
          </div>
        </Form>
      </div>
    </div>
  );
}
