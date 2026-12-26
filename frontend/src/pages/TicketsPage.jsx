import { useCallback, useEffect, useState } from "react";
import { Check, Plus, RefreshCw, Send, Sparkles } from "lucide-react";
import { api, when } from "../api.js";
import Modal from "../components/Modal.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import Trace from "../components/Trace.jsx";

const STATUS_FILTERS = [
  ["", "All"],
  ["open", "Open"],
  ["waiting_approval", "Waiting approval"],
  ["escalated", "Escalated"],
  ["resolved", "Resolved"],
];

export default function TicketsPage({ user }) {
  const [status, setStatus] = useState("");
  const [tickets, setTickets] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ subject: "", description: "" });

  const [active, setActive] = useState(null);
  const [question, setQuestion] = useState("");
  const [aiResult, setAiResult] = useState(null);
  const [busy, setBusy] = useState(false);

  const [resolveNote, setResolveNote] = useState({});

  const load = useCallback(() => {
    api
      .tickets({ status })
      .then((rows) => setTickets(rows || []))
      .catch((e) => setError(e.message));
  }, [status]);

  useEffect(() => {
    setTickets(null);
    load();
  }, [load]);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api.createTicket(form);
      setForm({ subject: "", description: "" });
      setShowCreate(false);
      setNotice("Ticket created and auto-classified.");
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleClassify = async (t) => {
    setError("");
    try {
      const { classification } = await api.classifyTicket(t.id);
      setNotice(
        `Ticket #${t.id} classified as ${classification.category} (${classification.priority} priority, ${classification.sentiment}).`
      );
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAskAI = async (e) => {
    e.preventDefault();
    setBusy(true);
    setAiResult(null);
    setError("");
    try {
      const data = await api.askTicketAI(active.id, question);
      setAiResult(data);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleResolve = async (t) => {
    setError("");
    try {
      await api.resolveTicket(t.id, resolveNote[t.id] || "Resolved by support team.");
      setNotice(`Ticket #${t.id} marked as resolved.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">CUSTOMER OPERATIONS</p>
          <h1>Support tickets</h1>
          <p className="muted small" style={{ marginTop: 4 }}>
            AI auto-classification, ticket-scoped agent investigation, and escalation tracking.
          </p>
        </div>
        <button className="btn-primary" onClick={() => setShowCreate(true)}>
          <Plus size={15} />
          <span>New ticket</span>
        </button>
      </div>

      <div className="chips">
        {STATUS_FILTERS.map(([val, label]) => (
          <button key={label} className={`chip ${status === val ? "on" : ""}`} onClick={() => setStatus(val)}>
            {label}
          </button>
        ))}
      </div>

      {notice && <div className="notice">{notice}</div>}
      {error && <div className="error">{error}</div>}
      {!tickets && !error && <p className="muted">Loading tickets…</p>}
      {tickets && tickets.length === 0 && <div className="panel empty">No tickets found.</div>}

      <div className="item-list">
        {tickets?.map((t) => (
          <article key={t.id} className="item-card column">
            <div className="between" style={{ width: "100%" }}>
              <div className="item-main">
                <div className="item-title">
                  <h3>#{t.id} · {t.subject}</h3>
                  <StatusBadge value={t.status} label={t.status_label} />
                  <StatusBadge value={t.priority} label={`${t.priority} priority`} />
                  <span className="badge">{t.category}</span>
                  <StatusBadge value={t.sentiment} />
                </div>
                <p>{t.description || "No description provided."}</p>
                <small className="muted">
                  Customer: {t.customer}
                  {t.order_number ? ` · Order #${t.order_number}` : ""}
                  {` · ${when(t.created_at)}`}
                </small>
                {t.resolution_note && (
                  <blockquote>Resolution: {t.resolution_note}</blockquote>
                )}
              </div>

              <div className="actions">
                <button
                  className="btn-secondary"
                  onClick={() => {
                    setActive(t);
                    setQuestion(t.description || t.subject);
                    setAiResult(null);
                  }}
                >
                  <Sparkles size={14} />
                  <span>Ask AI</span>
                </button>
                <button className="icon-btn" onClick={() => handleClassify(t)} title="Re-classify ticket">
                  <RefreshCw size={15} />
                </button>
              </div>
            </div>

            {user.is_staff && t.status !== "resolved" && (
              <div className="decide-bar">
                <input
                  placeholder="Optional resolution note…"
                  value={resolveNote[t.id] || ""}
                  onChange={(e) => setResolveNote((prev) => ({ ...prev, [t.id]: e.target.value }))}
                />
                <button className="btn-primary" onClick={() => handleResolve(t)}>
                  <Check size={14} />
                  <span>Mark resolved</span>
                </button>
              </div>
            )}
          </article>
        ))}
      </div>

      {showCreate && (
        <Modal title="Create support ticket" onClose={() => setShowCreate(false)}>
          <form onSubmit={handleCreate}>
            <label>Subject</label>
            <input
              required
              maxLength={200}
              value={form.subject}
              onChange={(e) => setForm({ ...form, subject: e.target.value })}
              placeholder="e.g., Payment deducted but subscription inactive"
            />
            <label>Describe your issue</label>
            <textarea
              required
              rows={5}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Include order number or transaction details if relevant…"
            />
            <button className="btn-primary full" style={{ marginTop: 16 }}>
              Create & auto-classify
            </button>
          </form>
        </Modal>
      )}

      {active && (
        <Modal title={`AI Assistant · Ticket #${active.id}`} onClose={() => setActive(null)} wide>
          <form onSubmit={handleAskAI}>
            <label>What should Aria investigate?</label>
            <textarea
              required
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
            <button className="btn-primary" disabled={busy} style={{ marginTop: 12 }}>
              <Send size={14} />
              <span>{busy ? "Running agent…" : "Run AI agent"}</span>
            </button>
          </form>

          {aiResult && (
            <div className="ai-result">
              <small className="eyebrow">AGENT RESPONSE · PROVIDER: {aiResult.provider}</small>
              <p className="answer">{aiResult.answer}</p>

              <div className="item-title" style={{ marginBottom: 10 }}>
                <span className="badge info">{aiResult.classification.category}</span>
                <StatusBadge
                  value={aiResult.classification.priority}
                  label={`${aiResult.classification.priority} priority`}
                />
                <StatusBadge value={aiResult.classification.sentiment} />
              </div>

              {aiResult.citations?.length > 0 && (
                <div className="cites" style={{ marginBottom: 10 }}>
                  {aiResult.citations.map((c, i) => (
                    <span key={i} className="cite">
                      {c.source} › {c.heading}
                    </span>
                  ))}
                </div>
              )}

              {aiResult.approval_id && (
                <div className="warning-box">
                  Human escalation approval queued (#{aiResult.approval_id}). No consequential action was taken automatically.
                </div>
              )}

              {aiResult.refund_id && (
                <div className="notice" style={{ marginTop: 10, marginBottom: 0 }}>
                  Refund request #{aiResult.refund_id} submitted and awaiting staff approval.
                </div>
              )}

              <div style={{ marginTop: 10 }}>
                <Trace steps={aiResult.trace} full={user.is_staff} />
              </div>
            </div>
          )}
        </Modal>
      )}
    </div>
  );
}
