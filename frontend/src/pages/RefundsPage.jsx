import { useCallback, useEffect, useState } from "react";
import { Check, XCircle } from "lucide-react";
import { api, money, when } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";

const FILTERS = [
  ["PENDING_APPROVAL", "Pending"],
  ["APPROVED", "Approved"],
  ["REJECTED", "Rejected"],
  ["", "All"],
];

export default function RefundsPage({ user }) {
  const [status, setStatus] = useState(user.is_staff ? "PENDING_APPROVAL" : "");
  const [rows, setRows] = useState(null);
  const [notes, setNotes] = useState({});
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    const req = user.is_staff ? api.adminRefunds(status) : api.myRefunds();
    req.then((d) => setRows(d || [])).catch((e) => setError(e.message));
  }, [status, user.is_staff]);

  useEffect(() => {
    setRows(null);
    load();
  }, [load]);

  const decide = async (id, decision) => {
    setBusyId(id);
    setError("");
    setNotice("");
    try {
      await api.decideRefund(id, decision, notes[id] || "");
      setNotice(`Refund #${id} ${decision}d.`);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">HUMAN IN THE LOOP · FINANCIAL SAFETY</p>
          <h1>{user.is_staff ? "Refund approval queue" : "My refund requests"}</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            Amounts are calculated strictly by deterministic Python policy rules — never by the LLM.
          </p>
        </div>
      </div>

      {user.is_staff && (
        <div className="chips">
          {FILTERS.map(([val, label]) => (
            <button key={label} className={`chip ${status === val ? "on" : ""}`} onClick={() => setStatus(val)}>
              {label}
            </button>
          ))}
        </div>
      )}

      {notice && <div className="notice">{notice}</div>}
      {error && <div className="error">{error}</div>}
      {!rows && !error && <p className="muted">Loading refund requests…</p>}
      {rows && rows.length === 0 && <div className="panel empty">No refund requests here.</div>}

      <div className="item-list">
        {rows?.map((r) => {
          const pending = r.status === "PENDING_APPROVAL";
          return (
            <article key={r.id} className="item-card column">
              <div className="between" style={{ width: "100%" }}>
                <div className="item-title">
                  <h3>
                    Refund #{r.id} · Order #{r.order_number}
                    {user.is_staff && r.customer ? ` · ${r.customer}` : ""}
                  </h3>
                  <StatusBadge value={r.status} label={r.status_label} />
                </div>
                <strong style={{ fontSize: 16 }}>{money(r.amount)}</strong>
              </div>

              <p className="small muted" style={{ margin: "6px 0" }}>
                Items: {(r.items || []).join(", ")} · Reason: {r.reason_category.replaceAll("_", " ")} ·{" "}
                {when(r.created_at)}
              </p>

              {r.reason_details && <blockquote>{r.reason_details}</blockquote>}

              {r.citations?.length > 0 && (
                <div className="cites">
                  {r.citations.map((c, idx) => (
                    <span key={idx} className="cite">
                      {c.source} › {c.heading}
                    </span>
                  ))}
                </div>
              )}

              {user.is_staff && pending ? (
                <div className="decide-bar">
                  <input
                    placeholder="Admin note (required to reject)…"
                    value={notes[r.id] || ""}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [r.id]: e.target.value }))}
                  />
                  <button
                    className="btn-primary"
                    disabled={busyId === r.id}
                    onClick={() => decide(r.id, "approve")}
                  >
                    <Check size={14} />
                    <span>Approve</span>
                  </button>
                  <button
                    className="btn-danger"
                    disabled={busyId === r.id}
                    onClick={() => decide(r.id, "reject")}
                  >
                    <XCircle size={14} />
                    <span>Reject</span>
                  </button>
                </div>
              ) : (
                r.decided_at && (
                  <small className="muted" style={{ marginTop: 6 }}>
                    {r.status_label}
                    {r.decided_by_name ? ` by ${r.decided_by_name}` : ""} · {when(r.decided_at)}
                    {r.admin_note ? ` · “${r.admin_note}”` : ""}
                  </small>
                )
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
