import { useState } from "react";
import { api } from "../api.js";

export default function Login({ onLogin, notice }) {
  const [mode, setMode] = useState("login");   // login | register
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      if (mode === "register") {
        await api("/api/auth/register", { method: "POST", body: { username, password } });
      }
      const res = await api("/api/auth/login", { method: "POST", body: { username, password } });
      onLogin({ token: res.token, user: res.user });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="card" onSubmit={submit}>
        <h1>MediFlow</h1>
        <p className="muted">Smart care journey: triage, records, risk</p>
        {notice && <div className="alert warn">{notice}</div>}
        <label>Username
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
        </label>
        <label>Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {mode === "register" && <p className="muted small">Username: 3-30 letters, digits or underscores. Password: 6-50 characters.</p>}
        {error && <div className="alert error">{error}</div>}
        <button type="submit" disabled={busy}>{busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create patient account"}</button>
        <button type="button" className="link" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>
          {mode === "login" ? "No account? Register as a patient" : "Have an account? Sign in"}
        </button>
        <p className="muted small">Demo doctor: doctor1 / doctor123</p>
      </form>
    </div>
  );
}
