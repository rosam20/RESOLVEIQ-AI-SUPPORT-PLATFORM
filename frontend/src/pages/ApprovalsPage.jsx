import { useCallback, useEffect, useState } from "react";
import { Check, XCircle } from "lucide-react";
import { api, when } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";

const FILTERS = [
  ["pending", "Pending"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["", "All"],
];

export default function ApprovalsPage() {
  const [status, setStatus] = useState("pending");
  const [rows, setRows] = useState(null);
  const [notes, setNotes] = useState({});
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api
      .approvals(status)
      .then((d) => setRows(d || []))
      .catch((e) => setError(e.message));
  }, [status]);

  useEffect(() => {
    setRows(null);
    load();
  }, [load]);

  const decide = async (id, decision) => {
    setError("");
    setNotice("");
    try {
      await api.decideApproval(id, decision, notes[id] || "");
      setNotice(`Escalation approval #${id} ${decision}d.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">HUMAN IN THE LOOP · ESCALATIONS</p>
          <h1>Escalation approvals</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            Review high-priority billing, security, or low-evidence escalations requested by the AI agent.
          </p>
        </div>
      </div>

      <div className="chips">
        {FILTERS.map(([val, label]) => (
          <button key={label} className={`chip ${status === val ? "on" : ""}`} onClick={() => setStatus(val)}>
            {label}
          </button>
        ))}
      </div>

      {notice && <div className="notice">{notice}</div>}
      {error && <div className="error">{error}</div>}
      {!rows && !error && <p className="muted">Loading approval requests…</p>}
      {rows && rows.length === 0 && <div className="panel empty">No approval requests in this view.</div>}

      <div className="item-list">
        {rows?.map((a) => (
          <article key={a.id} className="item-card column">
            <div className="between" style={{ width: "100%" }}>
              <div className="item-title">
                <h3>#{a.id} · {a.action}</h3>
                <StatusBadge value={a.status} />
              </div>
              <small className="muted">{when(a.created_at)}</small>
            </div>
            <p>{a.reason}</p>
            <small className="muted">
              Ticket #{a.ticket}: {a.ticket_subject} · Requested by {a.requested_by_name}
            </small>

            {a.status === "pending" ? (
              <div className="decide-bar">
                <input
                  placeholder="Optional reviewer note…"
                  value={notes[a.id] || ""}
                  onChange={(e) => setNotes((prev) => ({ ...prev, [a.id]: e.target.value }))}
                />
                <button className="btn-primary" onClick={() => decide(a.id, "approve")}>
                  <Check size={14} />
                  <span>Approve escalation</span>
                </button>
                <button className="btn-danger" onClick={() => decide(a.id, "reject")}>
                  <XCircle size={14} />
                  <span>Reject</span>
                </button>
              </div>
            ) : (
              <small className="muted" style={{ marginTop: 6 }}>
                Reviewed by {a.reviewed_by_name || "staff"} · {when(a.reviewed_at)}
                {a.decision_note ? ` · “${a.decision_note}”` : ""}
              </small>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
