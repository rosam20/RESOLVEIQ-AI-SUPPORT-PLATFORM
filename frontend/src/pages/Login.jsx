import { useState } from "react";
import { Bot } from "lucide-react";
import { api } from "../api.js";

const DEMOS = [
  { label: "Asha (Customer)", sub: "6 orders testing every rule", u: "asha", p: "demo1234" },
  { label: "Ravi (Customer 2)", sub: "Proves data isolation", u: "ravi", p: "demo1234" },
  { label: "Priya (Staff)", sub: "KB, tickets & approvals", u: "staff", p: "admin1234" },
  { label: "Admin (Superuser)", sub: "Full ops & telemetry", u: "admin", p: "admin1234" },
];

export default function Login({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data =
        mode === "login"
          ? await api.login(username, password)
          : await api.register({ username, email, first_name: firstName, password });
      onLogin(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const quickLogin = async (u, p) => {
    setBusy(true);
    setError("");
    try {
      const data = await api.login(u, p);
      onLogin(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-wrap">
      <div className="login-card">
        <span className="brand-icon">
          <Bot size={22} />
        </span>
        <h1>ResolveIQ</h1>
        <p className="muted small" style={{ margin: "0 0 18px" }}>
          Unified AI Customer Support & Agentic Resolution Platform
        </p>

        <div className="tabs" style={{ marginBottom: 12 }}>
          <button
            type="button"
            className={`tab ${mode === "login" ? "on" : ""}`}
            onClick={() => {
              setMode("login");
              setError("");
            }}
          >
            Sign in
          </button>
          <button
            type="button"
            className={`tab ${mode === "register" ? "on" : ""}`}
            onClick={() => {
              setMode("register");
              setError("");
            }}
          >
            Create account
          </button>
        </div>

        {error && <div className="error">{error}</div>}

        <form onSubmit={submit}>
          <label>{mode === "login" ? "Username or email" : "Username"}</label>
          <input
            required
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder={mode === "login" ? "asha, staff, or admin" : "Choose a username"}
          />

          {mode === "register" && (
            <>
              <label>First name</label>
              <input
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                placeholder="Your name"
              />
              <label>Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </>
          )}

          <label>Password</label>
          <input
            required
            type="password"
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
          />

          <button className="btn-primary full" disabled={busy} style={{ marginTop: 18 }}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>

        <div style={{ marginTop: 22 }}>
          <small className="eyebrow">QUICK DEMO ACCESS</small>
          <div className="demo-grid">
            {DEMOS.map((d) => (
              <button
                key={d.u}
                type="button"
                className="demo-btn"
                disabled={busy}
                onClick={() => quickLogin(d.u, d.p)}
              >
                <strong>{d.label}</strong>
                <span>{d.sub}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
